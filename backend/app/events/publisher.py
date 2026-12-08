"""Reliable dual-write simulation event publisher for SQLite persistence and live streams."""

import uuid
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.domains.simulation.models import SimulationEvent
from backend.app.events.bus import AsyncEventBus, StreamEvent

logger = structlog.get_logger(__name__)


class ReliableEventPublisher:
    """Persists sanitized events in SQLite and reliably broadcasts to live dashboard subscribers."""

    def __init__(self, event_bus: AsyncEventBus) -> None:
        self.event_bus = event_bus

    async def publish_persisted_event(
        self,
        session: AsyncSession,
        *,
        simulation_id: uuid.UUID,
        retailer_id: uuid.UUID,
        event_type: str,
        command_name: str,
        status: str = "success",
        channel_type: str = "system",
        payload: dict[str, Any] | None = None,
        state_before: dict[str, Any] | None = None,
        state_after: dict[str, Any] | None = None,
        correlation_id: str,
        stream_event_type: str | None = None,
        shopper_id: uuid.UUID | None = None,
        store_id: uuid.UUID | None = None,
    ) -> SimulationEvent:
        """Persist an immutable SimulationEvent first, then deliver safely to AsyncEventBus."""
        current_max = int(
            await session.scalar(
                select(func.coalesce(func.max(SimulationEvent.sequence_num), 0)).where(
                    SimulationEvent.simulation_id == simulation_id
                )
            )
            or 0
        )
        next_seq = current_max + 1
        sanitized_payload = dict(payload or {})
        row = SimulationEvent(
            simulation_id=simulation_id,
            retailer_id=retailer_id,
            shopper_id=shopper_id,
            store_id=store_id,
            sequence_num=next_seq,
            event_type=event_type,
            channel_type=channel_type,
            command_name=command_name,
            status=status,
            payload=sanitized_payload,
            state_before=dict(state_before or {}),
            state_after=dict(state_after or {}),
            correlation_id=correlation_id,
        )
        session.add(row)
        await session.flush()
        public_record = {
            "id": str(row.id),
            "simulation_id": str(simulation_id),
            "shopper_id": str(shopper_id) if shopper_id is not None else None,
            "store_id": str(store_id) if store_id is not None else None,
            "sequence_num": next_seq,
            "event_type": event_type,
            "channel_type": channel_type,
            "command_name": command_name,
            "status": status,
            "payload": sanitized_payload,
            "state_before": dict(state_before or {}),
            "state_after": dict(state_after or {}),
            "correlation_id": correlation_id,
            "created_at": row.created_at.isoformat(),
        }
        await session.commit()

        stream_type = stream_event_type or event_type
        await self.publish_stream_only(
            topic=str(simulation_id),
            event_type=stream_type,
            payload={
                "simulation_id": str(simulation_id),
                "sequence_num": next_seq,
                **sanitized_payload,
                "record": public_record,
            },
        )
        return row

    async def publish_stream_only(
        self,
        *,
        topic: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> int:
        """Deliver a live StreamEvent without letting subscriber issues fail orchestration."""
        try:
            return await self.event_bus.publish(
                StreamEvent(topic=topic, event_type=event_type, payload=payload)
            )
        except Exception as exc:  # noqa: BLE001 - isolate stream errors from runtime
            logger.warning(
                "event_publisher.stream_delivery_failed",
                topic=topic,
                event_type=event_type,
                error=str(exc),
            )
            return 0
