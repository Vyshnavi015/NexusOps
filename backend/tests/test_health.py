"""Tests for the backend /health endpoint."""

from fastapi.testclient import TestClient


def test_health_endpoint_returns_live_telemetry_envelope(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200

    body = response.json()
    assert body["source"] == "nexusops_backend"
    assert body["provenance"] == "live_telemetry"
    assert body["cache_status"] == "live"
    assert body["availability"] == "available"
    assert body["source_reference"] == "/health"
    assert body["warnings"] == []

    data = body["data"]
    assert data["status"] == "ok"
    assert data["database_status"] == "healthy"
    assert data["environment"] == "test"
    assert data["github_token_configured"] is False
