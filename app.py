from datetime import datetime, timezone
from typing import Any, Literal, Optional
from uuid import UUID
import re

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, status as http_status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from psycopg.types.json import Json

from auth import current_principal
from db import check_database, get_connection

APP_VERSION = "0.3.0"
SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
WRITABLE_ROLES = {"owner", "admin", "developer"}


app = FastAPI(
    title="Cloud Platform API",
    description="Independent multi-cloud control plane with authenticated tenant and project management.",
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)


class Capability(BaseModel):
    name: str
    status: Literal["available", "not_configured"]
    detail: str


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    environment: Literal["production", "staging", "development"] = "production"


def _database_unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail={"code": "DATABASE_UNAVAILABLE", "message": "The control-plane database is unavailable."})


def _principal_subject(principal: dict[str, Any]) -> str:
    subject = principal.get("sub")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "The access token has no valid subject."})
    return subject


def _require_membership(cursor, organization_id: UUID, subject: str, write: bool = False) -> str:
    cursor.execute(
        """SELECT role FROM organization_memberships
           WHERE organization_id = %s AND auth_subject = %s AND status = 'active'""",
        (organization_id, subject),
    )
    membership = cursor.fetchone()
    if not membership:
        raise HTTPException(status_code=404, detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Organization not found."})
    role = membership["role"]
    if write and role not in WRITABLE_ROLES:
        raise HTTPException(status_code=403, detail={"code": "INSUFFICIENT_ROLE", "message": "Your organization role cannot perform this action."})
    return role


@app.get("/", tags=["system"])
def root():
    return {"service": "Cloud Platform", "version": APP_VERSION, "status": "operational",
            "docs": "/docs", "health": "/health"}


@app.get("/health", tags=["system"])
def health():
    return {"status": "healthy", "service": "cloud-platform-api",
            "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/v1/status", tags=["system"])
def status():
    database = check_database()
    return {"control_plane": "operational", "database": database["state"],
            "authentication": "configured" if _auth_configuration_present() else "not_configured",
            "compute_provisioning": "not_configured", "provider_adapter_configured": False,
            "message": "No real infrastructure provider has been connected and validated. No virtual machines can be created yet."}


def _auth_configuration_present() -> bool:
    import os
    return bool(
        (os.getenv("NEON_AUTH_JWKS_URL") or os.getenv("CLOUD_NEON_AUTH_JWKS_URL"))
        and (os.getenv("NEON_AUTH_BASE_URL") or os.getenv("CLOUD_NEON_AUTH_BASE_URL"))
    )


@app.get("/v1/auth/me", tags=["authentication"])
def auth_me(principal: dict[str, Any] = Depends(current_principal)):
    return {
        "authenticated": True,
        "subject": _principal_subject(principal),
        "email": principal.get("email"),
        "email_verified": principal.get("email_verified"),
        "issuer": principal.get("iss"),
        "expires_at": principal.get("exp"),
    }


@app.get("/v1/database/status", tags=["database"])
def database_status():
    return check_database()


@app.get("/v1/capabilities", response_model=list[Capability], tags=["system"])
def capabilities():
    database = check_database()
    return [
        Capability(name="control_plane_api", status="available", detail="FastAPI control-plane endpoints"),
        Capability(name="postgresql_metadata", status="available" if database["reachable"] else "not_configured",
                   detail="PostgreSQL metadata store connectivity" if database["reachable"] else "Requires a reachable PostgreSQL DATABASE_URL"),
        Capability(name="managed_authentication", status="available" if _auth_configuration_present() else "not_configured",
                   detail="Neon Managed Auth JWT verification" if _auth_configuration_present() else "Requires Neon Auth issuer and JWKS configuration"),
        Capability(name="tenant_management", status="available" if database["reachable"] and _auth_configuration_present() else "not_configured",
                   detail="Authenticated organization and project management"),
        Capability(name="compute_provisioning", status="not_configured", detail="Requires a contracted infrastructure provider and validated adapter"),
        Capability(name="billing", status="not_configured", detail="No payment collection or customer billing is enabled"),
    ]


@app.get("/v1/organizations", tags=["organizations"])
def list_organizations(principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT o.id, o.name, o.slug, o.status, m.role, o.created_at
                       FROM organizations o
                       JOIN organization_memberships m ON m.organization_id = o.id
                       WHERE m.auth_subject = %s AND m.status = 'active'
                       ORDER BY o.created_at DESC""",
                    (subject,),
                )
                return {"items": cursor.fetchall()}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.post("/v1/organizations", status_code=http_status.HTTP_201_CREATED, tags=["organizations"])
def create_organization(payload: OrganizationCreate, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO organizations (name, slug)
                       VALUES (%s, %s)
                       RETURNING id, name, slug, status, created_at""",
                    (payload.name.strip(), payload.slug),
                )
                organization = cursor.fetchone()
                cursor.execute(
                    """INSERT INTO organization_memberships (organization_id, auth_subject, role, status)
                       VALUES (%s, %s, 'owner', 'active')""",
                    (organization["id"], subject),
                )
                cursor.execute(
                    """INSERT INTO audit_events (organization_id, actor_subject, action, target_type, target_id, metadata)
                       VALUES (%s, %s, 'organization.created', 'organization', %s, %s)""",
                    (organization["id"], subject, organization["id"], Json({"slug": payload.slug})),
                )
        return {**organization, "role": "owner"}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail={"code": "SLUG_ALREADY_EXISTS", "message": "An organization with this slug already exists."})
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/projects", tags=["projects"])
def list_projects(organization_id: UUID, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                cursor.execute(
                    """SELECT id, organization_id, name, slug, environment, status, created_at
                       FROM projects WHERE organization_id = %s
                       ORDER BY created_at DESC""",
                    (organization_id,),
                )
                return {"items": cursor.fetchall()}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.post("/v1/organizations/{organization_id}/projects", status_code=http_status.HTTP_201_CREATED, tags=["projects"])
def create_project(organization_id: UUID, payload: ProjectCreate, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject, write=True)
                cursor.execute(
                    """INSERT INTO projects (organization_id, name, slug, environment)
                       VALUES (%s, %s, %s, %s)
                       RETURNING id, organization_id, name, slug, environment, status, created_at""",
                    (organization_id, payload.name.strip(), payload.slug, payload.environment),
                )
                project = cursor.fetchone()
                cursor.execute(
                    """INSERT INTO audit_events (organization_id, actor_subject, action, target_type, target_id, metadata)
                       VALUES (%s, %s, 'project.created', 'project', %s, %s)""",
                    (organization_id, subject, project["id"], psycopg.types.json.Json({"slug": payload.slug, "environment": payload.environment})),
                )
        return project
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail={"code": "PROJECT_SLUG_ALREADY_EXISTS", "message": "A project with this slug already exists in this organization."})
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/provisioning-jobs", tags=["operations"])
def list_provisioning_jobs(
    organization_id: UUID,
    job_status: Optional[Literal["queued", "running", "succeeded", "failed", "cancelled", "retrying"]] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: dict[str, Any] = Depends(current_principal),
):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                filters = ["organization_id = %s"]
                params: list[Any] = [organization_id]
                if job_status:
                    filters.append("status = %s")
                    params.append(job_status)
                params.extend([limit, offset])
                query = (
                    "SELECT id, project_id, resource_id, operation, status, attempts, "
                    "max_attempts, available_at, started_at, finished_at, error_code, created_at "
                    "FROM provisioning_jobs WHERE " + " AND ".join(filters) +
                    " ORDER BY created_at DESC LIMIT %s OFFSET %s"
                )
                cursor.execute(query, tuple(params))
                return {"items": cursor.fetchall(), "limit": limit, "offset": offset}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/audit-events", tags=["operations"])
def list_audit_events(
    organization_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: dict[str, Any] = Depends(current_principal),
):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                cursor.execute(
                    """SELECT id, actor_subject, action, target_type, target_id,
                              request_id, metadata, created_at
                       FROM audit_events
                       WHERE organization_id = %s
                       ORDER BY created_at DESC
                       LIMIT %s OFFSET %s""",
                    (organization_id, limit, offset),
                )
                return {"items": cursor.fetchall(), "limit": limit, "offset": offset}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/projects/{project_id}/resources", tags=["resources"])
def list_project_resources(project_id: UUID, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT organization_id FROM projects WHERE id = %s", (project_id,))
                project = cursor.fetchone()
                if not project:
                    raise HTTPException(status_code=404, detail={"code": "PROJECT_NOT_FOUND", "message": "Project not found."})
                _require_membership(cursor, project["organization_id"], subject)
                cursor.execute(
                    """SELECT id, project_id, provider_connection_id, provider_resource_id,
                              resource_type, name, region, plan_code, lifecycle_state,
                              configuration, created_at, updated_at
                       FROM cloud_resources
                       WHERE project_id = %s
                       ORDER BY created_at DESC""",
                    (project_id,),
                )
                return {"items": cursor.fetchall()}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/providers", tags=["providers"])
def providers():
    return {"items": [], "status": "no_provider_connected",
            "note": "Only verified provider integrations will appear here."}


@app.get("/v1/compute/availability", tags=["compute"])
def compute_availability():
    return JSONResponse(status_code=503, content={
        "available": False, "code": "PROVIDER_NOT_CONFIGURED",
        "message": "Connect and validate a real infrastructure provider before offering compute resources.",
    })
