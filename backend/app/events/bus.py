"""In-process AsyncIO pub/sub event bus for WebSocket and SSE simulation streaming."""

import asyncio
from collections import defaultdict, deque
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StreamEvent(BaseModel):
    """Typed event pushed from simulation runtime to connected UI clients."""

    model_config = ConfigDict(extra="forbid")

    topic: str
    event_type: str
    sequence_num: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AsyncEventBus:
    """Lightweight asyncio.Queue pub/sub hub with bounded replay history per topic."""

    def __init__(self, max_queue_size: int = 256, history_limit: int = 500) -> None:
        self._max_queue_size = max_queue_size
        self._history_limit = history_limit
        self._subscribers: dict[str, set[asyncio.Queue[StreamEvent]]] = defaultdict(set)
        self._history: dict[str, deque[StreamEvent]] = {}
        self._sequences: dict[str, int] = defaultdict(int)

    def subscribe(self, topic: str) -> asyncio.Queue[StreamEvent]:
        """Register a subscriber queue for a topic (e.g., simulation run ID)."""
        queue: asyncio.Queue[StreamEvent] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers[topic].add(queue)
        return queue

    def unsubscribe(self, topic: str, queue: asyncio.Queue[StreamEvent]) -> None:
        """Remove a subscriber queue cleanly when a WebSocket/SSE disconnects."""
        subs = self._subscribers.get(topic)
        if not subs:
            return
        subs.discard(queue)
        if not subs:
            self._subscribers.pop(topic, None)

    async def publish(self, event: StreamEvent) -> int:
        """Publish an event to all topic subscribers and retain bounded replay history."""
        seq = self._sequences[event.topic] + 1
        self._sequences[event.topic] = seq
        stamped = (
            event
            if event.sequence_num is not None
            else event.model_copy(update={"sequence_num": seq})
        )

        hist = self._history.get(stamped.topic)
        if hist is None:
            hist = deque(maxlen=self._history_limit)
            self._history[stamped.topic] = hist
        hist.append(stamped)

        subs = list(self._subscribers.get(stamped.topic, ()))
        delivered = 0
        for queue in subs:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(stamped)
                delivered += 1
            except asyncio.QueueFull:
                continue
        return delivered

    def get_history(self, topic: str, *, since_sequence: int = 0) -> list[StreamEvent]:
        """Return buffered recent events after since_sequence for dashboard reconnect replay."""
        hist = self._history.get(topic)
        if not hist:
            return []
        return [ev for ev in hist if (ev.sequence_num or 0) > since_sequence]

    def subscriber_count(self, topic: str) -> int:
        """Return active subscriber count for diagnostics and tests."""
        return len(self._subscribers.get(topic, ()))
