"""Focused Phase 4 (MCP) and Phase 5 (A2A) protocol tests."""

import asyncio
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.common import MCP_DIR, list_mcp_tools, send_a2a_task
from agents.intelligence.server import create_app as create_intelligence_app
from agents.platform.server import create_app as create_platform_app
from agents.supervisor.supervisor import SupervisorAgent
from mcp_servers.common import backend_get


def test_mcp_servers_expose_all_11_tools_via_stdio() -> None:
    expected = {
        "github_mcp": {"list_services", "get_service_details", "get_repository_metadata"},
        "telemetry_mcp": {"get_platform_health", "get_monitoring_summary", "get_request_statistics"},
        "analytics_mcp": {
            "get_dataset_information",
            "get_resource_summary",
            "list_microservices",
            "get_microservice_details",
            "get_operational_findings",
        },
    }
    for name, expected_tools in expected.items():
        script = MCP_DIR / name / "server.py"
        discovered = set(asyncio.run(list_mcp_tools(script)))
        assert discovered == expected_tools


def test_mcp_client_rejects_absolute_urls() -> None:
    res = asyncio.run(backend_get("https://evil.example.com/secret"))
    assert res["availability"] == "unavailable"
    assert res["error"]["code"] == "invalid_path"


def test_a2a_agent_cards_served_on_well_known_endpoint() -> None:
    for factory, expected_skill in [
        (create_platform_app, "platform.health_report"),
        (create_intelligence_app, "intelligence.resource_analysis"),
    ]:
        with TestClient(factory()) as client:
            resp = client.get("/.well-known/agent-card.json")
            assert resp.status_code == 200
            card = resp.json()
            assert "name" in card
            skill_ids = [s["id"] for s in card.get("skills", [])]
            assert expected_skill in skill_ids


def test_supervisor_handles_unavailable_a2a_agents() -> None:
    sup = SupervisorAgent(
        platform_agent_url="http://127.0.0.1:8098",
        intelligence_agent_url="http://127.0.0.1:8099",
        timeout_seconds=1.5,
    )
    result = asyncio.run(sup.run_workflow("combined_operational_assessment"))
    assert result["status"] == "unavailable"
    assert result["delegations"]["platform"]["ok"] is False
    assert result["delegations"]["intelligence"]["ok"] is False


def test_send_a2a_task_reports_unavailable_state() -> None:
    res = asyncio.run(send_a2a_task("http://127.0.0.1:8097", "ping", timeout_seconds=1.5))
    assert res["ok"] is False
    assert res["task_state"] in {"UNAVAILABLE", "TIMEOUT"}
