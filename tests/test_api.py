from fastapi.testclient import TestClient
from app import app
from auth import verify_bearer_token

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "Cloud Platform"


def test_compute_is_not_falsely_advertised_as_available():
    response = client.get("/v1/compute/availability")
    assert response.status_code == 503
    assert response.json()["code"] == "PROVIDER_NOT_CONFIGURED"


def test_database_reports_not_configured_without_connection_string(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("CLOUD_DATABASE_URL", raising=False)
    response = client.get("/v1/database/status")
    assert response.status_code == 200
    assert response.json()["state"] == "not_configured"
    assert response.json()["configured"] is False


def test_database_status_never_returns_connection_string(monkeypatch):
    monkeypatch.delenv("CLOUD_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@example.invalid/db")
    response = client.get("/v1/database/status")
    assert "secret" not in response.text
    assert "postgresql://" not in response.text


def test_database_accepts_neon_integration_variable(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("CLOUD_DATABASE_URL", "postgresql://user:secret@example.invalid/db")
    response = client.get("/v1/database/status")
    assert response.status_code == 200
    assert response.json()["configured"] is True
    assert response.json()["state"] == "connection_failed"
    assert "secret" not in response.text
    assert "postgresql://" not in response.text


def test_organization_routes_do_not_accept_anonymous_requests(monkeypatch):
    monkeypatch.delenv("NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("NEON_AUTH_BASE_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_BASE_URL", raising=False)
    response = client.get("/v1/organizations")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "AUTH_NOT_CONFIGURED"


def test_auth_rejects_missing_token_when_configured(monkeypatch):
    monkeypatch.setenv("NEON_AUTH_JWKS_URL", "https://auth.example.invalid/jwks")
    monkeypatch.setenv("NEON_AUTH_BASE_URL", "https://auth.example.invalid")
    response = client.get("/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "AUTH_REQUIRED"


def test_auth_not_configured_is_explicit(monkeypatch):
    monkeypatch.delenv("NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("NEON_AUTH_BASE_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_BASE_URL", raising=False)
    response = client.get("/v1/auth/me")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "AUTH_NOT_CONFIGURED"
