"""Tests for Prometheus /metrics and /api/v1/monitoring/summary endpoints."""

import builtins
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.metrics import MetricsCollector


def test_monitoring_summary_and_provenance(client: TestClient) -> None:
    resp = client.get("/api/v1/monitoring/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "nexusops_backend_metrics"
    assert body["provenance"] == "live_telemetry"
    assert body["cache_status"] == "live"
    assert body["source_reference"] == "/api/v1/monitoring/summary"

    data = body["data"]
    assert data["database_status"] == "healthy"
    assert data["uptime_seconds"] >= 0.0
    assert data["prometheus_endpoint"] == "/metrics"
    assert "request_counts" in data["metric_semantics"]
    assert data["process_metrics"]["available"] is True
    assert data["process_metrics"]["memory_rss_bytes"] > 0


def test_request_error_and_duration_counters_increment(client: TestClient) -> None:
    # Business traffic: 1x 200 OK (/health) + 1x 404 Not Found
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/services/nonexistent-id").status_code == 404

    # Monitoring polling request should NOT increment business traffic
    summary_resp = client.get("/api/v1/monitoring/summary")
    assert summary_resp.status_code == 200
    business = summary_resp.json()["data"]["business_traffic"]
    assert business["total_requests"] == 2
    assert business["error_requests_4xx"] == 1
    assert business["error_requests_5xx"] == 0
    assert business["status_class_counts"]["2xx"] == 1
    assert business["status_class_counts"]["4xx"] == 1
    assert business["latency"]["observation_count"] == 2
    assert business["latency"]["total_duration_seconds"] >= 0.0
    assert business["latency"]["mean_duration_ms"] is not None

    # Another monitoring summary call sees the prior monitoring call separated
    summary_resp_2 = client.get("/api/v1/monitoring/summary")
    data_2 = summary_resp_2.json()["data"]
    assert data_2["business_traffic"]["total_requests"] == 2
    assert data_2["monitoring_traffic"]["total_requests"] >= 1


def test_prometheus_metrics_exposition_uses_bounded_labels(client: TestClient) -> None:
    client.get("/api/v1/services/secret-user-id-12345")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    text = resp.text
    assert "nexusops_http_requests_total" in text
    assert "nexusops_http_request_duration_seconds" in text
    assert "nexusops_backend_uptime_seconds" in text
    assert "nexusops_database_healthy" in text
    # Raw path parameter must NOT appear in Prometheus labels
    assert "secret-user-id-12345" not in text
    assert "/services/{service_id}" in text


def test_unsupported_process_metrics_handled_gracefully() -> None:
    collector = MetricsCollector()
    real_import = builtins.__import__

    def blocked_psutil(name, *args, **kwargs):
        if name == "psutil":
            raise ImportError("psutil simulated unavailable")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=blocked_psutil):
        pm = collector.collect_process_metrics()

    assert pm.available is False
    assert pm.status == "unavailable"
    assert pm.cpu_percent is None
    assert pm.memory_rss_bytes is None
    assert "unavailable" in (pm.reason or "").lower()
