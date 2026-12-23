from fastapi.testclient import TestClient
from app import app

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
