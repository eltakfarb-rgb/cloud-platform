from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from datetime import datetime, timezone
from typing import Literal

APP_VERSION = "0.1.1"

app = FastAPI(
    title="Cloud Platform API",
    description="Independent multi-cloud control plane. Compute provisioning is unavailable until a real provider is configured.",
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
    return {
        "service": "Cloud Platform",
        "version": APP_VERSION,
        "status": "operational",
        "docs": "/docs",
        "health": "/health",
    }

@app.get("/health", tags=["system"])
def health():
    return {
        "status": "healthy",
        "service": "cloud-platform-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

@app.get("/v1/status", tags=["system"])
def status():
    return {
        "control_plane": "operational",
        "compute_provisioning": "not_configured",
        "provider_adapter_configured": False,
        "message": "No real infrastructure provider has been connected and validated. No virtual machines can be created yet.",
    }

@app.get("/v1/capabilities", response_model=list[Capability], tags=["system"])
def capabilities():
    return [
        Capability(name="control_plane_api", status="available", detail="FastAPI control-plane endpoints"),
        Capability(name="health_checks", status="available", detail="Service health endpoint"),
        Capability(name="compute_provisioning", status="not_configured", detail="Requires a contracted infrastructure provider and validated adapter"),
        Capability(name="billing", status="not_configured", detail="No payment collection or customer billing is enabled"),
    ]

@app.get("/v1/providers", tags=["providers"])
def providers():
    return {
        "items": [],
        "status": "no_provider_connected",
        "note": "Only verified provider integrations will appear here.",
    }

@app.get("/v1/compute/availability", tags=["compute"])
def compute_availability():
    return JSONResponse(
        status_code=503,
        content={
            "available": False,
            "code": "PROVIDER_NOT_CONFIGURED",
            "message": "Connect and validate a real infrastructure provider before offering compute resources.",
        },
    )
