"""Configurable financial risk engine (Decimal math, overlap guards, explicit estimates)."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

import structlog
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.domains.loyalty.service import INR_VALUE_PER_POINT
from backend.app.domains.risk.models import RiskAssessment
from backend.app.domains.safety.models import Finding
from backend.app.domains.safety.service import InvariantEvaluationResult
from backend.app.domains.simulation.modes import quantize_money

logger = structlog.get_logger(__name__)

ExposureModelMode = Literal["demonstration_campaign", "observed_scaled", "observed_direct"]


class ExposureAssumptionsConfig(BaseModel):
    """Configurable financial exposure parameters & volume scaling assumptions."""

    model_config = ConfigDict(extra="forbid")

    model_mode: ExposureModelMode = "demonstration_campaign"
    estimated_campaign_volume: int = Field(default=1000, ge=1, le=10_000_000)
    below_cost_stacking_affected_share: Decimal = Field(
        default=Decimal("0.25"), ge=Decimal("0.00"), le=Decimal("1.00")
    )
    below_cost_stacking_per_tx_impact_inr: Decimal = Field(
        default=Decimal("800.00"), ge=Decimal("0.00")
    )
    inventory_oversell_projected_tx_count: int = Field(default=50, ge=0, le=1_000_000)
    inventory_oversell_per_tx_impact_inr: Decimal = Field(
        default=Decimal("3000.00"), ge=Decimal("0.00")
    )
    loyalty_refund_affected_share: Decimal = Field(
        default=Decimal("0.35"), ge=Decimal("0.00"), le=Decimal("1.00")
    )
    loyalty_refund_per_tx_impact_inr: Decimal = Field(
        default=Decimal("200.00"), ge=Decimal("0.00")
    )
    price_anomaly_projected_tx_count: int = Field(default=25, ge=0, le=1_000_000)
    price_anomaly_per_tx_impact_inr: Decimal = Field(
        default=Decimal("1500.00"), ge=Decimal("0.00")
    )
    avg_units_per_transaction: Decimal = Field(
        default=Decimal("1.00"), gt=Decimal("0.00"), le=Decimal("1000.00")
    )
    include_warning_exposure: bool = True
    prevent_double_counting: bool = True


@dataclass(frozen=True)
class FinancialRiskSummary:
    """Aggregate deterministic financial exposure output & stored assumptions."""

    simulation_id: uuid.UUID
    currency: str
    total_estimated_exposure_inr: Decimal
    total_overlap_deduction_inr: Decimal
    is_estimate: bool
    verdict_recommendation: str
    assumptions_config: ExposureAssumptionsConfig
    risk_assumptions: list[str]
    calculation_breakdown: list[dict[str, Any]]
    assessments: list[RiskAssessment]


_PRIORITY_ORDER: dict[str, int] = {
    "CHECK_1_MINIMUM_PROFIT_MARGIN": 1,
    "CHECK_3_PRICE_RANGE_VALIDATION": 2,
    "CHECK_2_INVENTORY_CONSISTENCY": 3,
    "CHECK_4_LOYALTY_POINTS_REVERSAL": 4,
}


class RiskAssessmentService:
    """Computes deduplicated financial exposure estimates from actual simulation findings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def assess_simulation_risk(
        self,
        *,
        retailer_id: uuid.UUID,
        simulation_id: uuid.UUID,
        currency: str,
        invariant_results: list[InvariantEvaluationResult],
        findings: list[Finding],
        cohort_total_orders: int = 20,
        assumptions: ExposureAssumptionsConfig | None = None,
    ) -> FinancialRiskSummary:
        """Estimate financial exposure from actual simulation findings without double-counting."""
        cfg = assumptions or ExposureAssumptionsConfig()
        finding_by_invariant = {f.invariant_id: f for f in findings}
        actionable_statuses = {"FAIL", "WARNING"} if cfg.include_warning_exposure else {"FAIL"}
        target_results = sorted(
            [r for r in invariant_results if r.status in actionable_statuses],
            key=lambda r: _PRIORITY_ORDER.get(r.check_code, 99),
        )

        created: list[RiskAssessment] = []
        breakdown_items: list[dict[str, Any]] = []
        total_exposure = Decimal("0.00")
        total_overlap_deduction = Decimal("0.00")
        counted_pricing_tx_ids: set[str] = set()

        for res in target_results:
            finding = finding_by_invariant.get(res.invariant_id)
            item = self._calculate_finding_exposure(
                res=res,
                cfg=cfg,
                cohort_total_orders=max(1, cohort_total_orders),
                counted_pricing_tx_ids=counted_pricing_tx_ids,
            )
            net_amt = Decimal(str(item["net_estimated_exposure_inr"]))
            overlap_amt = Decimal(str(item["overlap_deduction_inr"]))
            total_exposure = quantize_money(total_exposure + net_amt)
            total_overlap_deduction = quantize_money(total_overlap_deduction + overlap_amt)
            breakdown_items.append(item)

            has_crit_fail = res.status == "FAIL" and res.severity.upper() == "CRITICAL"
            rec = "LAUNCH BLOCKED" if has_crit_fail else "REQUIRES REVIEW"

            row = RiskAssessment(
                retailer_id=retailer_id,
                simulation_id=simulation_id,
                finding_id=finding.id if finding is not None else None,
                currency=currency,
                estimated_exposure_amount=net_amt,
                is_estimate=True,
                formula=str(item["formula"]),
                assumptions=list(item["assumptions"]),
                uncertainty_level=str(item["uncertainty_level"]),
                verdict_recommendation=rec,
                affected_transaction_count=int(item["affected_transaction_count"]),
                estimated_affected_quantity=int(item["estimated_affected_quantity"]),
                per_transaction_impact_inr=Decimal(str(item["per_transaction_impact_inr"])),
                estimated_campaign_volume=cfg.estimated_campaign_volume,
                overlap_deduction_inr=overlap_amt,
                calculation_breakdown=item,
                assumptions_config=cfg.model_dump(mode="json"),
            )
            self.session.add(row)
            created.append(row)

        # Determine aggregate recommendation deterministically matching verdict rules
        has_critical = any(
            r.status == "FAIL" and r.severity.upper() == "CRITICAL" for r in invariant_results
        )
        has_review = any(
            r.status in {"WARNING", "NOT_EVALUATED"}
            or (r.status == "FAIL" and r.severity.upper() != "CRITICAL")
            for r in invariant_results
        )
        summary_verdict = (
            "LAUNCH BLOCKED" if has_critical else ("REQUIRES REVIEW" if has_review else "READY")
        )

        aggregate_assumptions = [
            (
                "These are synthetic simulation & demonstration assumptions, "
                "not real measured retailer losses."
            ),
            (
                f"Exposure model mode: {cfg.model_mode}; estimated campaign volume: "
                f"{cfg.estimated_campaign_volume} orders."
            ),
            (
                "Overlapping pricing/margin findings across the same transaction are "
                "deduplicated to prevent double-counting."
            ),
        ]
        summary_breakdown: dict[str, Any] = {
            "model_mode": cfg.model_mode,
            "estimated_campaign_volume": cfg.estimated_campaign_volume,
            "total_estimated_exposure_inr": str(total_exposure),
            "total_overlap_deduction_inr": str(total_overlap_deduction),
            "components": breakdown_items,
        }
        summary_row = RiskAssessment(
            retailer_id=retailer_id,
            simulation_id=simulation_id,
            finding_id=None,
            currency=currency,
            estimated_exposure_amount=total_exposure,
            is_estimate=True,
            formula="sum(deduplicated per-finding estimated exposures across triggered checks)",
            assumptions=aggregate_assumptions,
            uncertainty_level="medium" if target_results else "low",
            verdict_recommendation=summary_verdict,
            affected_transaction_count=sum(
                int(i["affected_transaction_count"]) for i in breakdown_items
            ),
            estimated_affected_quantity=sum(
                int(i["estimated_affected_quantity"]) for i in breakdown_items
            ),
            per_transaction_impact_inr=Decimal("0.00"),
            estimated_campaign_volume=cfg.estimated_campaign_volume,
            overlap_deduction_inr=total_overlap_deduction,
            calculation_breakdown=summary_breakdown,
            assumptions_config=cfg.model_dump(mode="json"),
        )
        self.session.add(summary_row)
        created.append(summary_row)
        await self.session.flush()

        logger.info(
            "risk.assessment_completed",
            simulation_id=str(simulation_id),
            model_mode=cfg.model_mode,
            total_estimated_exposure_inr=str(total_exposure),
            total_overlap_deduction_inr=str(total_overlap_deduction),
            is_estimate=True,
            verdict_recommendation=summary_verdict,
        )
        return FinancialRiskSummary(
            simulation_id=simulation_id,
            currency=currency,
            total_estimated_exposure_inr=total_exposure,
            total_overlap_deduction_inr=total_overlap_deduction,
            is_estimate=True,
            verdict_recommendation=summary_verdict,
            assumptions_config=cfg,
            risk_assumptions=aggregate_assumptions,
            calculation_breakdown=breakdown_items,
            assessments=created,
        )

    def _calculate_finding_exposure(
        self,
        *,
        res: InvariantEvaluationResult,
        cfg: ExposureAssumptionsConfig,
        cohort_total_orders: int,
        counted_pricing_tx_ids: set[str],
    ) -> dict[str, Any]:
        check_code = res.check_code
        entities = res.affected_entities
        observed_tx_keys = self._extract_tx_keys(entities)
        observed_tx_count = max(1, len(entities))
        observed_qty = max(
            observed_tx_count,
            sum(int(e.get("oversold_units", e.get("quantity", 1)) or 1) for e in entities),
        )
        raw_observed_impact = self._extract_observed_impact(res)

        # Overlap detection between pricing/margin checks sharing identical order_ids
        overlap_keys: list[str] = []
        is_pricing_dim = check_code in {
            "CHECK_1_MINIMUM_PROFIT_MARGIN",
            "CHECK_3_PRICE_RANGE_VALIDATION",
        }
        if is_pricing_dim and cfg.prevent_double_counting:
            for key in observed_tx_keys:
                if key in counted_pricing_tx_ids:
                    overlap_keys.append(key)
            for key in observed_tx_keys:
                counted_pricing_tx_ids.add(key)

        total_keys = max(1, len(observed_tx_keys)) if observed_tx_keys else observed_tx_count
        overlap_ratio = Decimal(len(overlap_keys)) / Decimal(total_keys)

        # Determine model projection counts & per-transaction impact
        vol_ratio = Decimal(cfg.estimated_campaign_volume) / Decimal("1000")
        if cfg.model_mode == "demonstration_campaign":
            if check_code == "CHECK_1_MINIMUM_PROFIT_MARGIN":
                projected_tx = int(
                    (
                        Decimal(cfg.estimated_campaign_volume)
                        * cfg.below_cost_stacking_affected_share
                    ).to_integral_value()
                )
                per_tx = cfg.below_cost_stacking_per_tx_impact_inr
                qty = int(
                    (Decimal(projected_tx) * cfg.avg_units_per_transaction).to_integral_value()
                )
                gross = quantize_money(Decimal(projected_tx) * per_tx)
                category_label = "Below-cost promotion stacking"
                uncertainty = "medium"
                assumptions = [
                    "Demonstration assumption model: not real measured retailer loss.",
                    (
                        f"Volume={cfg.estimated_campaign_volume}, "
                        f"share={cfg.below_cost_stacking_affected_share}, "
                        f"per-tx impact=INR {per_tx}."
                    ),
                ]
            elif check_code == "CHECK_2_INVENTORY_CONSISTENCY":
                projected_tx = int(
                    (
                        Decimal(cfg.inventory_oversell_projected_tx_count) * vol_ratio
                    ).to_integral_value()
                )
                per_tx = cfg.inventory_oversell_per_tx_impact_inr
                qty = int(
                    (Decimal(projected_tx) * cfg.avg_units_per_transaction).to_integral_value()
                )
                gross = quantize_money(Decimal(projected_tx) * per_tx)
                category_label = "Inventory overselling"
                uncertainty = "medium"
                assumptions = [
                    "Demonstration assumption model: not real measured retailer loss.",
                    (
                        f"Volume={cfg.estimated_campaign_volume}, "
                        f"oversell incidents={projected_tx}, per-tx impact=INR {per_tx}."
                    ),
                ]
            elif check_code == "CHECK_4_LOYALTY_POINTS_REVERSAL":
                projected_tx = int(
                    (
                        Decimal(cfg.estimated_campaign_volume)
                        * cfg.loyalty_refund_affected_share
                    ).to_integral_value()
                )
                per_tx = cfg.loyalty_refund_per_tx_impact_inr
                qty = projected_tx
                gross = quantize_money(Decimal(projected_tx) * per_tx)
                category_label = "Loyalty refund inconsistency"
                uncertainty = "medium"
                assumptions = [
                    "Demonstration assumption model: not real measured retailer loss.",
                    (
                        f"Volume={cfg.estimated_campaign_volume}, "
                        f"refund gap share={cfg.loyalty_refund_affected_share}, "
                        f"per-tx impact=INR {per_tx}."
                    ),
                ]
            else:
                projected_tx = int(
                    (
                        Decimal(cfg.price_anomaly_projected_tx_count) * vol_ratio
                    ).to_integral_value()
                )
                per_tx = cfg.price_anomaly_per_tx_impact_inr
                qty = projected_tx
                gross = quantize_money(Decimal(projected_tx) * per_tx)
                category_label = "Unauthorized price anomaly"
                uncertainty = "medium"
                assumptions = [
                    "Demonstration assumption model: not real measured retailer loss.",
                    (
                        f"Volume={cfg.estimated_campaign_volume}, "
                        f"anomaly orders={projected_tx}, per-tx impact=INR {per_tx}."
                    ),
                ]
            formula = (
                "affected_transaction_count * avg_units_per_tx * per_transaction_impact_inr "
                "- overlap_deduction_inr"
            )
        elif cfg.model_mode == "observed_scaled":
            scale = Decimal(cfg.estimated_campaign_volume) / Decimal(max(1, cohort_total_orders))
            projected_tx = max(
                observed_tx_count,
                int((Decimal(observed_tx_count) * scale).to_integral_value()),
            )
            qty = max(observed_qty, int((Decimal(observed_qty) * scale).to_integral_value()))
            per_tx = quantize_money(raw_observed_impact / Decimal(observed_tx_count))
            gross = quantize_money(Decimal(projected_tx) * per_tx)
            category_label = res.name
            uncertainty = "medium"
            formula = (
                "observed_affected_tx * (campaign_volume / cohort_orders) * "
                "observed_per_tx_impact"
            )
            assumptions = [
                (
                    "Scaled synthetic estimate from observed simulation cohort impacts "
                    "(not actual loss)."
                ),
                (
                    f"Cohort orders={cohort_total_orders}, "
                    f"target campaign volume={cfg.estimated_campaign_volume}."
                ),
            ]
        else:  # observed_direct
            projected_tx = observed_tx_count
            qty = observed_qty
            per_tx = quantize_money(raw_observed_impact / Decimal(observed_tx_count))
            gross = quantize_money(raw_observed_impact)
            category_label = res.name
            uncertainty = "low"
            formula = "sum(observed_per_transaction_impact_inr) across unique affected transactions"
            assumptions = [
                "Direct unscaled observed simulation impact (synthetic test estimate only).",
            ]

        overlap_deduction = (
            quantize_money(gross * overlap_ratio) if overlap_keys else Decimal("0.00")
        )
        net_exposure = quantize_money(max(Decimal("0.00"), gross - overlap_deduction))

        return {
            "check_code": check_code,
            "invariant_code": res.invariant_code,
            "category_label": category_label,
            "model_mode": cfg.model_mode,
            "affected_transaction_count": projected_tx,
            "observed_transaction_count": observed_tx_count,
            "estimated_affected_quantity": qty,
            "per_transaction_impact_inr": str(per_tx),
            "estimated_campaign_volume": cfg.estimated_campaign_volume,
            "gross_exposure_inr": str(gross),
            "overlap_deduction_inr": str(overlap_deduction),
            "overlapping_transaction_keys": overlap_keys,
            "net_estimated_exposure_inr": str(net_exposure),
            "is_estimate": True,
            "formula": formula,
            "assumptions": assumptions,
            "uncertainty_level": uncertainty,
        }

    def _extract_tx_keys(self, entities: list[dict[str, Any]]) -> list[str]:
        keys: list[str] = []
        for ent in entities:
            if ent.get("order_id"):
                keys.append(f"order:{ent['order_id']}")
            elif ent.get("order_number"):
                keys.append(f"order_num:{ent['order_number']}")
            elif ent.get("event_id"):
                keys.append(f"event:{ent['event_id']}")
            elif ent.get("sku"):
                keys.append(f"sku:{ent['sku']}")
        return list(dict.fromkeys(keys))

    def _extract_observed_impact(self, res: InvariantEvaluationResult) -> Decimal:
        m = res.metrics
        if res.check_code == "CHECK_1_MINIMUM_PROFIT_MARGIN":
            return quantize_money(
                Decimal(str(m.get("below_cost_loss_inr", m.get("margin_shortfall_inr", "0.00"))))
            )
        if res.check_code == "CHECK_2_INVENTORY_CONSISTENCY":
            amt = quantize_money(Decimal(str(m.get("oversold_value_inr", "0.00"))))
            if amt == Decimal("0.00"):
                units = int(m.get("oversold_units", 1) or 1)
                amt = quantize_money(Decimal("1999.00") * Decimal(units))
            return amt
        if res.check_code == "CHECK_3_PRICE_RANGE_VALIDATION":
            return quantize_money(Decimal(str(m.get("price_floor_shortfall_inr", "0.00"))))
        if res.check_code == "CHECK_4_LOYALTY_POINTS_REVERSAL":
            pts = int(m.get("unreversed_points", 0) or 0)
            return quantize_money(Decimal(pts) * INR_VALUE_PER_POINT)
        return Decimal("0.00")
