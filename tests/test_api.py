from fastapi.testclient import TestClient
from app import app
from auth import verify_bearer_token

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_root_serves_dashboard():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "CLOUD CONTROL CENTER" in response.text
    assert 'id="cp"' in response.text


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


def test_operations_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/v1/organizations/{organization_id}/provisioning-jobs" in paths
    assert "/v1/organizations/{organization_id}/audit-events" in paths
    assert "/v1/projects/{project_id}/resources" in paths


def test_operations_routes_require_authentication(monkeypatch):
    monkeypatch.delenv("NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("NEON_AUTH_BASE_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_BASE_URL", raising=False)
    organization_id = "00000000-0000-0000-0000-000000000001"
    response = client.get(f"/v1/organizations/{organization_id}/audit-events")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "AUTH_NOT_CONFIGURED"


def test_auth_config_exposes_only_public_browser_url(monkeypatch):
    monkeypatch.delenv("VITE_NEON_AUTH_URL", raising=False)
    monkeypatch.setenv("CLOUD_VITE_NEON_AUTH_URL", "https://auth.example.invalid/neondb")
    response = client.get("/v1/auth/config")
    assert response.status_code == 200
    assert response.json() == {
        "configured": True,
        "auth_url": "https://auth.example.invalid/neondb",
    }
    assert "secret" not in response.text


def test_provider_and_usage_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/v1/organizations/{organization_id}/providers" in paths
    assert "/v1/organizations/{organization_id}/usage" in paths


def test_provider_and_usage_routes_require_authentication(monkeypatch):
    monkeypatch.delenv("NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("NEON_AUTH_BASE_URL", raising=False)
    monkeypatch.delenv("CLOUD_NEON_AUTH_BASE_URL", raising=False)
    organization_id = "00000000-0000-0000-0000-000000000001"
    for path in (
        f"/v1/organizations/{organization_id}/providers",
        f"/v1/organizations/{organization_id}/usage",
    ):
        response = client.get(path)
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "AUTH_NOT_CONFIGURED"


def test_dashboard_uses_supported_neon_jwt_api():
    response = client.get("/")
    assert "authClient.getJWTToken()" in response.text
    assert "authClient.token()" not in response.text
