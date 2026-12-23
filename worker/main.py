"""Long-running worker process for durable provisioning jobs.

Run with: python -m worker.main

The process is intentionally safe-by-default: with no registered real
provider handlers it polls nothing and cannot consume queued customer jobs.
"""
import logging
import os
import signal
import threading
import time
from typing import Any

from worker.handlers import HANDLERS
from worker.queue import (
    JobLeaseLost,
    claim_next_job,
    complete_job,
    fail_job,
    heartbeat_job,
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("cloud-platform.worker")
STOP = threading.Event()


def _positive_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise RuntimeError(f"{name} must be between {minimum} and {maximum}")
    return value


def _heartbeat_loop(
    job_id: Any,
    worker_id: str,
    lease_seconds: int,
    lost: threading.Event,
    job_done: threading.Event,
) -> None:
    interval = max(5, lease_seconds // 3)
    while not STOP.is_set() and not job_done.wait(interval):
        try:
            heartbeat_job(job_id, worker_id, lease_seconds)
        except JobLeaseLost:
            lost.set()
            logger.warning("Job lease lost; handler result will not be committed")
            return
        except Exception:
            lost.set()
            logger.exception("Heartbeat failed; stopping this job attempt")
            return


def run_once(worker_id: str, lease_seconds: int) -> bool:
    operations = sorted(HANDLERS.keys())
    if not operations:
        return False

    job = claim_next_job(worker_id, lease_seconds, operations=operations)
    if not job:
        return False

    job_id = job["id"]
    operation = job["operation"]
    handler = HANDLERS.get(operation)
    if handler is None:
        # Defensive guard: only allowlisted operations should ever be claimed.
        try:
            fail_job(job_id, worker_id, "HANDLER_NOT_REGISTERED", "No handler is registered for this operation")
        except JobLeaseLost:
            pass
        return True

    lease_lost = threading.Event()
    job_done = threading.Event()
    heartbeat = threading.Thread(
        target=_heartbeat_loop,
        args=(job_id, worker_id, lease_seconds, lease_lost, job_done),
        daemon=True,
    )
    heartbeat.start()
    try:
        result = handler(job)
        if not isinstance(result, dict):
            raise TypeError("Job handlers must return a dictionary result")
        if not lease_lost.is_set() and not STOP.is_set():
            complete_job(job_id, worker_id, result)
    except JobLeaseLost:
        logger.warning("Skipped completion because the worker no longer owns the job")
    except Exception as exc:
        logger.error("Provider operation failed for operation=%s (%s)", operation, type(exc).__name__)
        if not lease_lost.is_set():
            try:
                fail_job(job_id, worker_id, "PROVIDER_OPERATION_FAILED", "Provider operation failed; inspect redacted worker diagnostics")
            except JobLeaseLost:
                logger.warning("Skipped failure update because the worker lease was lost")
    finally:
        job_done.set()
        heartbeat.join(timeout=2)
    return True


def main() -> None:
    if not (os.getenv("DATABASE_URL") or os.getenv("CLOUD_DATABASE_URL")):
        raise RuntimeError("DATABASE_URL or CLOUD_DATABASE_URL must be configured")
    worker_id = os.getenv("WORKER_ID", f"cloud-worker-{os.getpid()}")
    lease_seconds = _positive_int("WORKER_LEASE_SECONDS", 90, 15, 3600)
    poll_seconds = _positive_int("WORKER_POLL_SECONDS", 5, 1, 60)

    def request_stop(signum: int, frame: Any) -> None:
        logger.info("Received shutdown signal")
        STOP.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    logger.info("Worker started; registered operation handlers: %s", len(HANDLERS))
    if not HANDLERS:
        logger.warning("No real provider handlers are registered; worker will remain idle and claim no jobs")

    while not STOP.is_set():
        try:
            did_work = run_once(worker_id, lease_seconds)
        except Exception:
            logger.exception("Worker loop iteration failed")
            did_work = False
        if not did_work:
            STOP.wait(poll_seconds)

    logger.info("Worker stopped cleanly")


if __name__ == "__main__":
    main()
