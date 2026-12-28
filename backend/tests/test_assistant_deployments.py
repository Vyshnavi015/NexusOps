"""Focused tests for Phase 6 (LangGraph Assistant) and Phase 7 (Deployments)."""

import asyncio
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.supervisor.langgraph_orchestrator import (
    _deterministic_classify,
    run_assistant_query,
)
from agents.supervisor.supervisor import SupervisorAgent


def test_deterministic_intent_classification() -> None:
    assert _deterministic_classify("Check platform health and GitHub catalog") == "platform_health_report"
    assert _deterministic_classify("Analyze Alibaba CPU p95 workload findings") == "historical_resource_analysis"
    assert _deterministic_classify("Combined health and historical CPU assessment") == "combined_operational_assessment"


def test_langgraph_assistant_without_api_key_reports_fallback() -> None:
    sup = SupervisorAgent(
        platform_agent_url="http://127.0.0.1:8098",
        intelligence_agent_url="http://127.0.0.1:8099",
        timeout_seconds=1.0,
    )
    res = asyncio.run(run_assistant_query("Check platform health", supervisor=sup, gemini_api_key=""))
    assert res["selected_workflow"] == "platform_health_report"
    assert res["llm_calls_made"] == 0
    assert res["llm_mode"] == "deterministic_no_api_key"
    assert len(res["execution_trace"]) == 5
    assert any("GEMINI_API_KEY" in lim for lim in res["limitations"])


def test_deployment_templates_preview_create_and_approve(client: TestClient) -> None:
    tpls = client.get("/api/v1/templates")
    assert tpls.status_code == 200
    assert {t["id"] for t in tpls.json()["data"]} == {"python-fastapi", "nodejs-app", "react-static"}

    payload = {
        "template_id": "python-fastapi",
        "service_name": "demo-api",
        "environment": "staging",
        "port": 8080,
        "health_path": "/health",
        "replicas": 2,
    }
    preview = client.post("/api/v1/deployments/preview", json=payload)
    assert preview.status_code == 200
    assert "FROM python:3.13-slim" in preview.json()["data"]["artifacts"]["dockerfile"]
    assert "demo-api" in preview.json()["data"]["artifacts"]["docker_compose"]

    created = client.post("/api/v1/deployments", json=payload)
    assert created.status_code == 201
    dep_id = created.json()["data"]["id"]
    assert created.json()["data"]["status"] == "awaiting_approval"
    assert created.json()["data"]["approved"] is False

    approved = client.post(f"/api/v1/deployments/{dep_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["data"]["status"] == "artifacts_ready"
    assert approved.json()["data"]["approved"] is True

    listing = client.get("/api/v1/deployments")
    assert listing.status_code == 200
    assert len(listing.json()["data"]) == 1


def test_deployment_rejects_invalid_service_name(client: TestClient) -> None:
    bad = client.post(
        "/api/v1/deployments/preview",
        json={
            "template_id": "nodejs-app",
            "service_name": "../etc/passwd",
            "port": 3000,
        },
    )
    assert bad.status_code == 422
