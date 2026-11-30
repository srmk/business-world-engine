"""Redis-backed simulation job queue with in-memory fallback for isolated tests."""

import json
import queue
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol, cast

import redis
import structlog

logger = structlog.get_logger(__name__)

SIMULATION_JOB_QUEUE_KEY = "bwe:simulation:jobs"


@dataclass(frozen=True)
class SimulationJob:
    """Serialized background job descriptor for a simulation run."""

    tenant_id: uuid.UUID
    run_id: uuid.UUID
    correlation_id: str
    enqueued_at: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "tenant_id": str(self.tenant_id),
                "run_id": str(self.run_id),
                "correlation_id": self.correlation_id,
                "enqueued_at": self.enqueued_at,
            }
        )

    @classmethod
    def from_json(cls, raw: str) -> "SimulationJob":
        data = json.loads(raw)
        return cls(
            tenant_id=uuid.UUID(str(data["tenant_id"])),
            run_id=uuid.UUID(str(data["run_id"])),
            correlation_id=str(data.get("correlation_id") or uuid.uuid4()),
            enqueued_at=str(data.get("enqueued_at") or datetime.now(UTC).isoformat()),
        )


class SimulationJobQueue(Protocol):
    """Queue interface separating orchestration service from queue transport."""

    def enqueue(self, job: SimulationJob) -> None: ...

    def dequeue(self, timeout_seconds: float = 1.0) -> SimulationJob | None: ...

    def queue_length(self) -> int: ...


class RedisSimulationQueue:
    """Redis list-backed simulation job queue (LPUSH / BRPOP)."""

    def __init__(
        self,
        client: redis.Redis,
        queue_key: str = SIMULATION_JOB_QUEUE_KEY,
    ) -> None:
        self._client = client
        self._queue_key = queue_key

    def enqueue(self, job: SimulationJob) -> None:
        self._client.lpush(self._queue_key, job.to_json())
        logger.info(
            "simulation.queue.enqueued",
            run_id=str(job.run_id),
            tenant_id=str(job.tenant_id),
            correlation_id=job.correlation_id,
        )

    def dequeue(self, timeout_seconds: float = 1.0) -> SimulationJob | None:
        item = cast(
            tuple[str, str] | None,
            self._client.brpop([self._queue_key], timeout=max(1, int(timeout_seconds))),
        )
        if not item:
            return None
        _, raw_payload = item
        return SimulationJob.from_json(str(raw_payload))

    def queue_length(self) -> int:
        return int(cast(int, self._client.llen(self._queue_key)))


class InMemorySimulationQueue:
    """Thread-safe in-memory queue for unit/API test harnesses without live Redis."""

    def __init__(self) -> None:
        self._queue: queue.Queue[str] = queue.Queue()

    def enqueue(self, job: SimulationJob) -> None:
        self._queue.put(job.to_json())

    def dequeue(self, timeout_seconds: float = 1.0) -> SimulationJob | None:
        try:
            raw = self._queue.get(timeout=max(0.05, timeout_seconds))
        except queue.Empty:
            return None
        return SimulationJob.from_json(raw)

    def queue_length(self) -> int:
        return self._queue.qsize()
