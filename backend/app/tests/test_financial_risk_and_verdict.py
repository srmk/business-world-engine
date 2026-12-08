"""Tests for Financial Risk Calculation Engine (Part A) & Verdict Engine (Part B)."""

import ast
import inspect
import uuid
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

import backend.app.domains.risk.service as risk_service_mod
import backend.app.domains.verdict.service as verdict_service_mod
from backend.app.core.config import Settings
from backend.app.database.init_db import init_database
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.database.session import DatabaseManager
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.retailers.lookup import resolve_retailer
from backend.app.domains.risk.models import RiskAssessment
from backend.app.domains.risk.service import ExposureAssumptionsConfig, RiskAssessmentService
from backend.app.domains.safety.models import BusinessInvariant, Finding
from backend.app.domains.safety.service import InvariantEvaluationResult
from backend.app.domains.simulation.models import Simulation
from backend.app.domains.verdict.service import ReadinessVerdictService
from backend.app.main import create_app


def _make_check(
    *,
    inv_id: uuid.UUID,
    check_code: str,
    inv_code: str,
    status: str,
    severity: str,
    affected_entities: list[dict[str, object]] | None = None,
    metrics: dict[str, object] | None = None,
) -> InvariantEvaluationResult:
    return InvariantEvaluationResult(
        invariant_id=inv_id,
        check_code=check_code,
        invariant_code=inv_code,
        name=check_code,
        category="safety",
        status=status,  # type: ignore[arg-type]
        severity=severity,  # type: ignore[arg-type]
        expected_behavior="expected",
        actual_behavior="actual",
        affected_entities=affected_entities or [],
        metrics=metrics or {},
    )


def test_risk_and_verdict_engines_have_zero_gemini_dependency() -> None:
    for mod in (risk_service_mod, verdict_service_mod):
        tree = ast.parse(inspect.getsource(mod))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        assert not any(
            "ai" in name.split(".") or "gemini" in name.lower() or "google" in name.lower()
            for name in imported
        )


@pytest.mark.asyncio
async def test_financial_risk_primary_target_420k_configurable_and_no_double_counting(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "risk_part_a.db"
    manager = DatabaseManager(
        Settings(app_env="test", database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
    )
    await init_database(manager)
    try:
        async with manager.session() as session:
            await seed_urbanstyle_data(session)
            retailer = await resolve_retailer(session)
            campaign = await session.scalar(
                select(Campaign).where(Campaign.code == "FESTIVE-EOSS-2026")
            )
            invs = {
                i.code: i
                for i in (
                    await session.scalars(
                        select(BusinessInvariant).where(
                            BusinessInvariant.retailer_id == retailer.id
                        )
                    )
                ).all()
            }
            assert campaign is not None

            # 1. Primary demonstration calibration: Checks 1, 2, 4 FAIL -> ₹4,20,000.00
            sim_demo = Simulation(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                name="Primary Demo Exposure",
                status="ANALYZING",
                simulation_mode="VULNERABLE",
                seed=1,
            )
            session.add(sim_demo)
            await session.flush()

            res_1 = _make_check(
                inv_id=invs["INV_MARGIN_FLOOR"].id,
                check_code="CHECK_1_MINIMUM_PROFIT_MARGIN",
                inv_code="INV_MARGIN_FLOOR",
                status="FAIL",
                severity="CRITICAL",
                affected_entities=[{"order_id": "ord-1", "loss_amount_inr": "120.00"}],
                metrics={"below_cost_loss_inr": "120.00"},
            )
            res_2 = _make_check(
                inv_id=invs["INV_SINGLE_UNIT_NO_OVERSELL"].id,
                check_code="CHECK_2_INVENTORY_CONSISTENCY",
                inv_code="INV_SINGLE_UNIT_NO_OVERSELL",
                status="FAIL",
                severity="CRITICAL",
                affected_entities=[{"order_id": "ord-2", "oversold_units": 1}],
                metrics={"oversold_units": 1, "oversold_value_inr": "9999.00"},
            )
            res_3_pass = _make_check(
                inv_id=invs["INV_PRICE_FLOOR"].id,
                check_code="CHECK_3_PRICE_RANGE_VALIDATION",
                inv_code="INV_PRICE_FLOOR",
                status="PASS",
                severity="INFO",
            )
            res_4 = _make_check(
                inv_id=invs["INV_LOYALTY_REVERSAL_CONSISTENT"].id,
                check_code="CHECK_4_LOYALTY_POINTS_REVERSAL",
                inv_code="INV_LOYALTY_REVERSAL_CONSISTENT",
                status="FAIL",
                severity="HIGH",
                affected_entities=[{"order_id": "ord-3", "unreversed_points": 200}],
                metrics={"unreversed_points": 200},
            )
            findings = [
                Finding(
                    retailer_id=retailer.id,
                    simulation_id=sim_demo.id,
                    invariant_id=r.invariant_id,
                    severity=r.severity,
                    status="open",
                    title=r.check_code,
                    expected_behavior="ok",
                    actual_behavior="fail",
                )
                for r in (res_1, res_2, res_4)
            ]
            session.add_all(findings)
            await session.flush()

            summary = await RiskAssessmentService(session).assess_simulation_risk(
                retailer_id=retailer.id,
                simulation_id=sim_demo.id,
                currency="INR",
                invariant_results=[res_1, res_2, res_3_pass, res_4],
                findings=findings,
                cohort_total_orders=20,
            )
            assert summary.is_estimate is True
            assert summary.total_estimated_exposure_inr == Decimal("420000.00")
            by_code = {b["check_code"]: b for b in summary.calculation_breakdown}
            assert by_code["CHECK_1_MINIMUM_PROFIT_MARGIN"]["net_estimated_exposure_inr"] == (
                "200000.00"
            )
            assert by_code["CHECK_2_INVENTORY_CONSISTENCY"]["net_estimated_exposure_inr"] == (
                "150000.00"
            )
            assert by_code["CHECK_4_LOYALTY_POINTS_REVERSAL"]["net_estimated_exposure_inr"] == (
                "70000.00"
            )
            assert "not real measured retailer losses" in " ".join(summary.risk_assumptions).lower()

            # 2. Prevent double-counting: Check 3 fails on the SAME order_id 'ord-1' as Check 1
            sim_overlap = Simulation(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                name="Overlap Deduplication",
                status="ANALYZING",
                simulation_mode="VULNERABLE",
                seed=2,
            )
            session.add(sim_overlap)
            await session.flush()

            res_3_overlap = _make_check(
                inv_id=invs["INV_PRICE_FLOOR"].id,
                check_code="CHECK_3_PRICE_RANGE_VALIDATION",
                inv_code="INV_PRICE_FLOOR",
                status="FAIL",
                severity="CRITICAL",
                affected_entities=[{"order_id": "ord-1", "price_gap_inr": "1499.99"}],
                metrics={"price_floor_shortfall_inr": "1499.99"},
            )
            overlap_sum = await RiskAssessmentService(session).assess_simulation_risk(
                retailer_id=retailer.id,
                simulation_id=sim_overlap.id,
                currency="INR",
                invariant_results=[res_1, res_3_overlap],
                findings=[],
                cohort_total_orders=10,
                assumptions=ExposureAssumptionsConfig(
                    model_mode="observed_direct",
                    prevent_double_counting=True,
                ),
            )
            assert overlap_sum.total_overlap_deduction_inr == Decimal("1499.99")
            assert overlap_sum.total_estimated_exposure_inr == Decimal("120.00")

            # 3. Configurable observed_scaled mode with custom campaign volume
            sim_custom = Simulation(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                name="Custom Scaled Exposure",
                status="ANALYZING",
                simulation_mode="VULNERABLE",
                seed=3,
            )
            session.add(sim_custom)
            await session.flush()

            custom_sum = await RiskAssessmentService(session).assess_simulation_risk(
                retailer_id=retailer.id,
                simulation_id=sim_custom.id,
                currency="INR",
                invariant_results=[res_1],
                findings=[],
                cohort_total_orders=10,
                assumptions=ExposureAssumptionsConfig(
                    model_mode="observed_scaled",
                    estimated_campaign_volume=500,
                ),
            )
            # 1 tx out of 10 cohort -> scaled to 500 = 50 tx * 120.00 = 6000.00
            assert custom_sum.total_estimated_exposure_inr == Decimal("6000.00")

            await session.commit()
            persisted = list(
                (
                    await session.scalars(
                        select(RiskAssessment).where(RiskAssessment.simulation_id == sim_demo.id)
                    )
                ).all()
            )
            assert len(persisted) == 4  # 3 findings + 1 simulation aggregate
            assert all(row.calculation_breakdown for row in persisted)
            assert all(row.assumptions_config for row in persisted)
    finally:
        await manager.dispose()


def test_verdict_engine_covers_every_verdict_rule() -> None:
    svc = ReadinessVerdictService()
    sim_id = uuid.uuid4()
    inv_id = uuid.uuid4()

    def _pass_all() -> list[InvariantEvaluationResult]:
        return [
            _make_check(
                inv_id=inv_id,
                check_code="CHECK_1_MINIMUM_PROFIT_MARGIN",
                inv_code="INV_MARGIN_FLOOR",
                status="PASS",
                severity="INFO",
            ),
            _make_check(
                inv_id=inv_id,
                check_code="CHECK_2_INVENTORY_CONSISTENCY",
                inv_code="INV_SINGLE_UNIT_NO_OVERSELL",
                status="PASS",
                severity="INFO",
            ),
            _make_check(
                inv_id=inv_id,
                check_code="CHECK_3_PRICE_RANGE_VALIDATION",
                inv_code="INV_PRICE_FLOOR",
                status="PASS",
                severity="INFO",
            ),
            _make_check(
                inv_id=inv_id,
                check_code="CHECK_4_LOYALTY_POINTS_REVERSAL",
                inv_code="INV_LOYALTY_REVERSAL_CONSISTENT",
                status="PASS",
                severity="INFO",
            ),
        ]

    # 1. READY: All 4 mandatory invariants pass, omnichannel covered, zero findings
    ready_dec = svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=15,
        channels_covered=["ecommerce", "physical_store"],
        invariant_results=_pass_all(),
        findings=[],
        estimated_financial_exposure=Decimal("0.00"),
        risk_assumptions=["No findings triggered."],
    )
    assert ready_dec.final_verdict == "READY"
    assert len(ready_dec.passed_checks) == 4
    assert ready_dec.failed_checks == []
    assert ready_dec.critical_findings == 0

    # 2. LAUNCH BLOCKED: At least one mandatory CRITICAL invariant fails
    crit_checks = _pass_all()
    crit_checks[0] = _make_check(
        inv_id=inv_id,
        check_code="CHECK_1_MINIMUM_PROFIT_MARGIN",
        inv_code="INV_MARGIN_FLOOR",
        status="FAIL",
        severity="CRITICAL",
    )
    blocked_dec = svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=15,
        channels_covered=["ecommerce", "physical_store"],
        invariant_results=crit_checks,
        findings=[],
        estimated_financial_exposure=Decimal("200000.00"),
        risk_assumptions=["Demonstration assumption."],
    )
    assert blocked_dec.final_verdict == "LAUNCH BLOCKED"
    assert blocked_dec.failed_checks == ["CHECK_1_MINIMUM_PROFIT_MARGIN"]

    # 3. REQUIRES REVIEW (a): Unresolved WARNING
    warn_checks = _pass_all()
    warn_checks[0] = _make_check(
        inv_id=inv_id,
        check_code="CHECK_1_MINIMUM_PROFIT_MARGIN",
        inv_code="INV_MARGIN_FLOOR",
        status="WARNING",
        severity="HIGH",
    )
    warn_dec = svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=15,
        channels_covered=["ecommerce", "physical_store"],
        invariant_results=warn_checks,
        findings=[],
    )
    assert warn_dec.final_verdict == "REQUIRES REVIEW"

    # 4. REQUIRES REVIEW (b): Incomplete check (NOT_EVALUATED)
    incomplete_checks = _pass_all()
    incomplete_checks[3] = _make_check(
        inv_id=inv_id,
        check_code="CHECK_4_LOYALTY_POINTS_REVERSAL",
        inv_code="INV_LOYALTY_REVERSAL_CONSISTENT",
        status="NOT_EVALUATED",
        severity="INFO",
    )
    incomp_dec = svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=15,
        channels_covered=["ecommerce", "physical_store"],
        invariant_results=incomplete_checks,
        findings=[],
    )
    assert incomp_dec.final_verdict == "REQUIRES REVIEW"

    # 5. REQUIRES REVIEW (c): Non-critical failure (FAIL with HIGH severity, 0 CRITICAL)
    high_fail_checks = _pass_all()
    high_fail_checks[3] = _make_check(
        inv_id=inv_id,
        check_code="CHECK_4_LOYALTY_POINTS_REVERSAL",
        inv_code="INV_LOYALTY_REVERSAL_CONSISTENT",
        status="FAIL",
        severity="HIGH",
    )
    high_dec = svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=15,
        channels_covered=["ecommerce", "physical_store"],
        invariant_results=high_fail_checks,
        findings=[],
    )
    assert high_dec.final_verdict == "REQUIRES REVIEW"
    assert high_dec.failed_checks == ["CHECK_4_LOYALTY_POINTS_REVERSAL"]


@pytest.mark.asyncio
async def test_api_verdict_and_risk_endpoints_end_to_end_420k_vs_ready(tmp_path: Path) -> None:
    db_file = tmp_path / "risk_verdict_api.db"
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # Run 20 shoppers in VULNERABLE mode
            vuln_start = await client.post(
                "/api/simulations/start",
                json={
                    "simulation_mode": "VULNERABLE",
                    "concurrency_level": 20,
                    "max_tool_calls_per_shopper": 8,
                    "seed": 2026,
                    "shopper_count": 20,
                    "reset_sandbox_state": True,
                },
            )
            assert vuln_start.status_code == 201
            vuln_id = vuln_start.json()["data"]["id"]

            verdict_res = await client.get(f"/api/simulations/{vuln_id}/verdict")
            assert verdict_res.status_code == 200
            verdict_data = verdict_res.json()["data"]
            assert verdict_data["simulation_id"] == vuln_id
            assert verdict_data["final_verdict"] == "LAUNCH BLOCKED"
            assert verdict_data["total_findings"] == 3
            assert verdict_data["critical_findings"] == 2
            assert verdict_data["passed_checks"] == ["CHECK_3_PRICE_RANGE_VALIDATION"]
            assert set(verdict_data["failed_checks"]) == {
                "CHECK_1_MINIMUM_PROFIT_MARGIN",
                "CHECK_2_INVENTORY_CONSISTENCY",
                "CHECK_4_LOYALTY_POINTS_REVERSAL",
            }
            assert Decimal(verdict_data["estimated_financial_exposure"]) == Decimal("420000.00")
            assert verdict_data["is_estimate"] is True
            assert verdict_data["risk_assumptions"]

            risk_res = await client.get(f"/api/simulations/{vuln_id}/risk")
            assert risk_res.status_code == 200
            risk_data = risk_res.json()["data"]
            assert Decimal(risk_data["total_estimated_exposure_inr"]) == Decimal("420000.00")
            assert len(risk_data["calculation_breakdown"]) == 3

            # Re-run SAME campaign in FIXED mode -> READY & ₹0.00 exposure
            fixed_start = await client.post(
                "/api/simulations/start",
                json={
                    "simulation_mode": "FIXED",
                    "concurrency_level": 5,
                    "max_tool_calls_per_shopper": 8,
                    "seed": 2026,
                    "shopper_count": 20,
                    "reset_sandbox_state": True,
                },
            )
            assert fixed_start.status_code == 201
            fixed_id = fixed_start.json()["data"]["id"]

            fixed_verdict = (await client.get(f"/api/simulations/{fixed_id}/verdict")).json()[
                "data"
            ]
            assert fixed_verdict["final_verdict"] == "READY"
            assert fixed_verdict["total_findings"] == 0
            assert fixed_verdict["critical_findings"] == 0
            assert len(fixed_verdict["passed_checks"]) == 4
            assert fixed_verdict["failed_checks"] == []
            assert Decimal(fixed_verdict["estimated_financial_exposure"]) == Decimal("0.00")
