"""Database connectivity checks for the Cloud Platform control plane."""
import os
from typing import Any

import psycopg
from psycopg.rows import dict_row


def check_database() -> dict[str, Any]:
    dsn = os.getenv("DATABASE_URL") or os.getenv("CLOUD_DATABASE_URL")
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
        # Do not expose exception text; it may contain host or credential data.
        return {"configured": True, "reachable": False, "state": "connection_failed",
                "message": "PostgreSQL is configured but the connection check failed."}
