"""Finding deduplication fingerprint, novelty classification, and history helpers."""

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.findings.exposure import estimate_finding_exposure
from simulation.digital_twin.models import TwinOrder, TwinPrice
from simulation.invariants.models import FindingHistoryRecord, SimulationFindingRecord


def compute_finding_fingerprint(finding: SimulationFindingRecord) -> str:
    """Compute stable tenant-scoped deduplication fingerprint for a finding family."""
    skus = sorted(
        {str(ent["sku"]) for ent in finding.affected_entities if ent.get("sku")}
    )
    channels = sorted(
        {
            str(ent["channel_code"]).upper()
            for ent in finding.affected_entities
            if ent.get("channel_code")
        }
    )
    raw = json.dumps(
        {
            "invariant_id": finding.invariant_id,
            "category": finding.category,
            "skus": skus,
            "channels": channels,
        },
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def enrich_findings_for_audit(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    twin_id: uuid.UUID,
    findings: list[SimulationFindingRecord],
    simulation_run_id: uuid.UUID | None = None,
    campaign_version_id: uuid.UUID | None = None,
    currency: str = "USD",
) -> None:
    """Attach fingerprint, tenant novelty label, financial exposure, and initial history."""
    if not findings:
        return

    orders = list(
        db.scalars(
            select(TwinOrder).where(TwinOrder.twin_id == twin_id, TwinOrder.tenant_id == tenant_id)
        ).all()
    )
    prices = list(
        db.scalars(
            select(TwinPrice).where(TwinPrice.twin_id == twin_id, TwinPrice.tenant_id == tenant_id)
        ).all()
    )

    for finding in findings:
        fp = compute_finding_fingerprint(finding)
        prior = list(
            db.scalars(
                select(SimulationFindingRecord).where(
                    SimulationFindingRecord.tenant_id == tenant_id,
                    SimulationFindingRecord.fingerprint == fp,
                    SimulationFindingRecord.id != finding.id,
                )
            ).all()
        )
        if not prior:
            novelty = "NEW_FOR_TENANT"
        elif all(p.finding_status == "resolved" for p in prior):
            novelty = "REGRESSION"
        else:
            novelty = "KNOWN"

        finding.simulation_run_id = simulation_run_id
        finding.campaign_version_id = campaign_version_id
        finding.fingerprint = fp
        finding.novelty_label = novelty
        finding.financial_exposure = estimate_finding_exposure(
            finding, orders=orders, prices=prices, currency=currency
        )

        db.add(
            FindingHistoryRecord(
                tenant_id=tenant_id,
                finding_id=finding.id,
                simulation_run_id=simulation_run_id,
                audit_run_id=finding.audit_run_id,
                event_type="detected",
                previous_status=None,
                new_status=finding.finding_status,
                note=f"Detected ({novelty}) by deterministic invariant {finding.invariant_id}.",
                details={"fingerprint": fp, "severity": finding.severity},
            )
        )
    db.flush()
