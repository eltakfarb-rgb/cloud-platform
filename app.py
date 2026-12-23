from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from datetime import datetime, timezone
from typing import Literal

from db import check_database

APP_VERSION = "0.2.0"

app = FastAPI(
    title="Cloud Platform API",
    description="Independent multi-cloud control plane. Infrastructure provisioning remains disabled until real providers are connected and validated.",
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

class Capability(BaseModel):
    name: str
    status: Literal["available", "not_configured"]
    detail: str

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
            "compute_provisioning": "not_configured", "provider_adapter_configured": False,
            "message": "No real infrastructure provider has been connected and validated. No virtual machines can be created yet."}

@app.get("/v1/database/status", tags=["database"])
def database_status():
    """Check PostgreSQL configuration and reachability without exposing credentials."""
    return check_database()

@app.get("/v1/capabilities", response_model=list[Capability], tags=["system"])
def capabilities():
    database = check_database()
    return [
        Capability(name="control_plane_api", status="available", detail="FastAPI control-plane endpoints"),
        Capability(name="postgresql_metadata", status="available" if database["reachable"] else "not_configured",
                   detail="PostgreSQL metadata store connectivity" if database["reachable"] else "Requires a reachable PostgreSQL DATABASE_URL"),
        Capability(name="health_checks", status="available", detail="Service health endpoint"),
        Capability(name="compute_provisioning", status="not_configured", detail="Requires a contracted infrastructure provider and validated adapter"),
        Capability(name="billing", status="not_configured", detail="No payment collection or customer billing is enabled"),
    ]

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
