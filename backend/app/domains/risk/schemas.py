"""API contracts for reviewed deterministic remediations."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class FixDecisionRequest(BaseModel):
    """Approve or reject one allowlisted deterministic remediation."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]


class FixHistoryResponse(BaseModel):
    """Persisted approval and retest outcome for a finding remediation."""

    id: uuid.UUID
    simulation_id: uuid.UUID
    finding_id: uuid.UUID
    finding_title: str
    check_code: str
    retest_simulation_id: uuid.UUID | None
    fix_type: str
    description: str
    patch_payload: dict[str, Any]
    applied_by: str
    verification_status: str
    applied_at: datetime

