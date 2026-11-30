"""Standalone Redis-backed simulation worker process entrypoint."""

import signal
import time

import structlog

from backend.app.core.config import get_settings
from backend.app.core.logging import configure_logging
from backend.app.infrastructure.db.session import DatabaseManager
from backend.app.infrastructure.redis.client import RedisManager
from backend.app.workers.queue import RedisSimulationQueue
from backend.app.workers.simulation_worker import SimulationWorker

logger = structlog.get_logger(__name__)


def run_worker() -> None:  # pragma: no cover - process entrypoint
    """Run the Redis simulation worker loop until SIGINT/SIGTERM."""
    settings = get_settings()
    configure_logging(log_level=settings.log_level, log_json=settings.log_json)
    db_manager = DatabaseManager(settings)
    redis_manager = RedisManager(settings)
    queue = RedisSimulationQueue(redis_manager.client)
    worker = SimulationWorker(session_factory=db_manager.session, job_queue=queue)
    running = True

    def _stop(_signum: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    logger.info("simulation.worker.started", worker_id=worker.worker_id)
    try:
        while running:
            processed = worker.process_next_job(timeout_seconds=1.0)
            if not processed:
                time.sleep(0.1)
    finally:
        redis_manager.close()
        db_manager.dispose()
        logger.info("simulation.worker.stopped", worker_id=worker.worker_id)


if __name__ == "__main__":  # pragma: no cover
    run_worker()
