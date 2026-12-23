"""PostgreSQL-backed durable job queue primitives.

This module only manages job leases and state transitions. It deliberately does
not execute provider operations; a provider adapter must be explicitly wired
into a separate worker process before infrastructure can be provisioned.
"""
from typing import Any
from uuid import UUID

from psycopg.types.json import Json

from db import get_connection


class JobLeaseLost(RuntimeError):
    """Raised when a worker no longer owns a running job."""


def _validate_worker(worker_id: str, lease_seconds: int | None = None) -> None:
    if not isinstance(worker_id, str) or not 3 <= len(worker_id.strip()) <= 128:
        raise ValueError("worker_id must contain between 3 and 128 characters")
    if lease_seconds is not None and not 15 <= lease_seconds <= 3600:
        raise ValueError("lease_seconds must be between 15 and 3600")


def _retry_delay_seconds(attempts: int) -> int:
    """Exponential retry delay, capped at one hour."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    return min(3600, 5 * (2 ** min(attempts - 1, 10)))


def claim_next_job(
    worker_id: str,
    lease_seconds: int = 90,
    operations: list[str] | None = None,
) -> dict[str, Any] | None:
    """Atomically claim one supported job, skipping rows locked by other workers.

    An empty operation allowlist intentionally claims nothing. This prevents a
    worker without a real provider handler from consuming customer jobs.
    """
    _validate_worker(worker_id, lease_seconds)
    if not operations:
        return None
    if any(not isinstance(op, str) or not op or len(op) > 100 for op in operations):
        raise ValueError("operations must contain non-empty operation names up to 100 characters")
    with get_connection() as connection:
        with connection.cursor() as cursor:
            # Exhausted jobs whose final lease expired must become terminal.
            cursor.execute(
                """
                UPDATE provisioning_jobs
                   SET status = 'failed',
                       finished_at = now(),
                       claimed_by = NULL,
                       lease_expires_at = NULL,
                       worker_heartbeat_at = NULL,
                       error_code = COALESCE(error_code, 'MAX_ATTEMPTS_EXCEEDED'),
                       error_message = COALESCE(error_message, 'Worker lease expired after the final attempt')
                 WHERE status = 'running'
                   AND lease_expires_at <= now()
                   AND attempts >= max_attempts
                   AND operation = ANY(%s)
                """,
                (operations,),
            )
            cursor.execute(
                """
                WITH candidate AS (
                    SELECT id
                      FROM provisioning_jobs
                     WHERE (
                         (status IN ('queued', 'retrying') AND available_at <= now())
                         OR (status = 'running' AND lease_expires_at <= now())
                     )
                       AND attempts < max_attempts
                       AND operation = ANY(%s)
                     ORDER BY available_at ASC, created_at ASC
                     FOR UPDATE SKIP LOCKED
                     LIMIT 1
                )
                UPDATE provisioning_jobs AS job
                   SET status = 'running',
                       attempts = job.attempts + 1,
                       claimed_by = %s,
                       lease_expires_at = now() + make_interval(secs => %s),
                       worker_heartbeat_at = now(),
                       last_attempt_at = now(),
                       started_at = COALESCE(job.started_at, now()),
                       error_code = NULL,
                       error_message = NULL
                 WHERE job.id = (SELECT id FROM candidate)
                RETURNING job.id, job.organization_id, job.project_id, job.resource_id,
                          job.operation, job.request_payload, job.attempts,
                          job.max_attempts, job.claimed_by, job.lease_expires_at
                """,
                (operations, worker_id.strip(), lease_seconds),
            )
            return cursor.fetchone()


def heartbeat_job(job_id: UUID, worker_id: str, lease_seconds: int = 90) -> dict[str, Any]:
    """Extend a live lease only when this worker still owns the job."""
    _validate_worker(worker_id, lease_seconds)
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE provisioning_jobs
                   SET lease_expires_at = now() + make_interval(secs => %s),
                       worker_heartbeat_at = now()
                 WHERE id = %s
                   AND status = 'running'
                   AND claimed_by = %s
                   AND lease_expires_at > now()
                RETURNING id, lease_expires_at, worker_heartbeat_at
                """,
                (lease_seconds, job_id, worker_id.strip()),
            )
            row = cursor.fetchone()
            if not row:
                raise JobLeaseLost("The job lease is no longer owned by this worker")
            return row


def complete_job(job_id: UUID, worker_id: str, result_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Mark a job successful if the caller still owns its unexpired lease."""
    _validate_worker(worker_id)
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE provisioning_jobs
                   SET status = 'succeeded',
                       result_payload = %s,
                       finished_at = now(),
                       claimed_by = NULL,
                       lease_expires_at = NULL,
                       worker_heartbeat_at = NULL
                 WHERE id = %s
                   AND status = 'running'
                   AND claimed_by = %s
                   AND lease_expires_at > now()
                RETURNING id, status, attempts, finished_at
                """,
                (Json(result_payload or {}), job_id, worker_id.strip()),
            )
            row = cursor.fetchone()
            if not row:
                raise JobLeaseLost("The job lease is no longer owned by this worker")
            return row


def fail_job(
    job_id: UUID,
    worker_id: str,
    error_code: str,
    error_message: str,
) -> dict[str, Any]:
    """Fail permanently at max attempts; otherwise schedule an exponential retry."""
    _validate_worker(worker_id)
    if not error_code or len(error_code) > 120:
        raise ValueError("error_code must contain between 1 and 120 characters")
    if not error_message or len(error_message) > 2000:
        raise ValueError("error_message must contain between 1 and 2000 characters")
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE provisioning_jobs
                   SET status = CASE WHEN attempts >= max_attempts THEN 'failed' ELSE 'retrying' END,
                       available_at = CASE
                           WHEN attempts >= max_attempts THEN available_at
                           ELSE now() + make_interval(secs => LEAST(3600, (5 * power(2, LEAST(GREATEST(attempts - 1, 0), 10)))::integer))
                       END,
                       finished_at = CASE WHEN attempts >= max_attempts THEN now() ELSE NULL END,
                       error_code = %s,
                       error_message = %s,
                       claimed_by = NULL,
                       lease_expires_at = NULL,
                       worker_heartbeat_at = NULL
                 WHERE id = %s
                   AND status = 'running'
                   AND claimed_by = %s
                   AND lease_expires_at > now()
                RETURNING id, status, attempts, max_attempts, available_at, finished_at
                """,
                (error_code, error_message, job_id, worker_id.strip()),
            )
            row = cursor.fetchone()
            if not row:
                raise JobLeaseLost("The job lease is no longer owned by this worker")
            return row
