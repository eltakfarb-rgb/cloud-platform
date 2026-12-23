"""Database connectivity and connection helpers for the control plane."""
import os
from typing import Any

import psycopg
from psycopg.rows import dict_row


def _database_dsn() -> str | None:
    return os.getenv("DATABASE_URL") or os.getenv("CLOUD_DATABASE_URL")


def get_connection():
    dsn = _database_dsn()
    if not dsn:
        raise RuntimeError("Database is not configured")
    return psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row)


def check_database() -> dict[str, Any]:
    dsn = _database_dsn()
    if not dsn:
        return {"configured": False, "reachable": False, "state": "not_configured",
                "message": "A PostgreSQL connection has not been attached to this deployment."}
    try:
        with psycopg.connect(dsn, connect_timeout=3, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database() AS database_name, now() AS checked_at")
                row = cursor.fetchone()
        return {"configured": True, "reachable": True, "state": "connected",
                "database_name": row["database_name"], "checked_at": row["checked_at"].isoformat()}
    except Exception:
        return {"configured": True, "reachable": False, "state": "connection_failed",
                "message": "PostgreSQL is configured but the connection check failed."}
