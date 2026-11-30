"""Typed Pydantic contracts for Digital Twin commands and trace results."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ai.schemas.scenario import AllowlistedCommand

ChannelType = Literal["online", "pos", "marketplace"]
TraceStatus = Literal["success", "rejected", "idempotent_replay", "error"]

DEFAULT_CHANNEL_BY_TYPE: dict[ChannelType, str] = {
    "online": "ONLINE",
    "pos": "POS",
    "marketplace": "MARKETPLACE",
}

DEFAULT_LOCATION_BY_TYPE: dict[ChannelType, str] = {
    "online": "ONLINE-WEB",
    "pos": "STORE-01",
    "marketplace": "MKT-01",
}


class CommandRequest(BaseModel):
    """Validated input for a single Digital Twin command execution."""

    model_config = ConfigDict(extra="forbid")

    command_name: AllowlistedCommand
    actor_key: str = Field(min_length=1, max_length=120)
    channel_type: ChannelType = "online"
    channel_code: str | None = Field(default=None, max_length=64)
    location_code: str | None = Field(default=None, max_length=64)
    parameters: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=120)
    run_id: uuid.UUID | None = None
    scenario_id: uuid.UUID | None = None
    correlation_id: str = Field(default_factory=lambda: str(uuid.uuid4()), max_length=120)
    causation_id: str | None = Field(default=None, max_length=120)

    @field_validator("channel_code")
    @classmethod
    def normalize_channel_code(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else None

    @field_validator("location_code")
    @classmethod
    def normalize_location_code(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else None

    def resolved_channel_code(self) -> str:
        return self.channel_code or DEFAULT_CHANNEL_BY_TYPE[self.channel_type]

    def resolved_location_code(self) -> str:
        return self.location_code or DEFAULT_LOCATION_BY_TYPE[self.channel_type]


class CommandExecutionResult(BaseModel):
    """Deterministic result returned by the Digital Twin transaction engine."""

    trace_id: uuid.UUID
    command_name: str
    actor_key: str
    channel_code: str
    location_code: str
    result_status: TraceStatus
    error_code: str | None = None
    error_message: str | None = None
    state_before: dict[str, Any] = Field(default_factory=dict)
    state_after: dict[str, Any] = Field(default_factory=dict)
    entity_refs: dict[str, Any] = Field(default_factory=dict)
    data: dict[str, Any] = Field(default_factory=dict)
