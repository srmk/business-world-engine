"""Controlled retail simulation modes and deterministic decimal rounding utilities."""

from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from backend.app.core.exceptions import ValidationAppError

TWO_PLACES = Decimal("0.01")


class SimulationMode(StrEnum):
    """Execution posture controlling vulnerability reproduction vs deterministic safeguards."""

    VULNERABLE = "VULNERABLE"
    FIXED = "FIXED"


class SimulationLifecycleStatus(StrEnum):
    """Authoritative central simulation state machine transitions."""

    CREATED = "CREATED"
    INITIALIZING = "INITIALIZING"
    RUNNING = "RUNNING"
    ANALYZING = "ANALYZING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


def parse_simulation_mode(raw_mode: str | SimulationMode | None) -> SimulationMode:
    """Normalize a simulation mode string or enum, defaulting safely to FIXED."""
    if raw_mode is None:
        return SimulationMode.FIXED
    if isinstance(raw_mode, SimulationMode):
        return raw_mode
    normalized = raw_mode.strip().upper()
    try:
        return SimulationMode(normalized)
    except ValueError as exc:
        raise ValidationAppError(
            message=f"Unsupported simulation mode '{raw_mode}'. Expected 'VULNERABLE' or 'FIXED'.",
            code="INVALID_SIMULATION_MODE",
        ) from exc


def quantize_money(value: Decimal) -> Decimal:
    """Round monetary decimals using deterministic half-up two-decimal currency precision."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
