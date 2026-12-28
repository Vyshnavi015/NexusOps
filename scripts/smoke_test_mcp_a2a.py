"""Reusable end-to-end smoke-test runner for Phase 4 (MCP) and Phase 5 (A2A).

Starts controlled local subprocesses for the FastAPI backend (temp SQLite DB,
real Alibaba 2021 processed dataset), Platform A2A Agent (port 8001), and
Intelligence A2A Agent (port 8002), runs real MCP ClientSession discovery/calls
for all 11 tools, runs all 3 Supervisor A2A workflows, tests unavailable-agent
handling, and cleanly terminates only the subprocesses it spawned.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from a2a.client import A2ACardResolver

from agents.common import MCP_DIR, call_mcp_tool, list_mcp_tools, send_a2a_task
from agents.supervisor.supervisor import SupervisorAgent

BACKEND_URL = "http://127.0.0.1:8010"
PLATFORM_URL = "http://127.0.0.1:8001"
INTELLIGENCE_URL = "http://127.0.0.1:8002"

EXPECTED_MCP_TOOLS = {
    "github_mcp": (
        MCP_DIR / "github_mcp" / "server.py",
        ["list_services", "get_service_details", "get_repository_metadata"],
    ),
    "telemetry_mcp": (
        MCP_DIR / "telemetry_mcp" / "server.py",
        ["get_platform_health", "get_monitoring_summary", "get_request_statistics"],
    ),
    "analytics_mcp": (
        MCP_DIR / "analytics_mcp" / "server.py",
        [
            "get_dataset_information",
            "get_resource_summary",
            "list_microservices",
            "get_microservice_details",
            "get_operational_findings",
        ],
    ),
}


async def _wait_for_http(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    async with httpx.AsyncClient(timeout=2.0) as client:
        while time.monotonic() < deadline:
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    return
            except httpx.RequestError:
                pass
            await asyncio.sleep(0.25)
    raise RuntimeError(f"Service did not become ready at {url} within {timeout}s")


def _spawn(args: list[str], env: dict[str, str]) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        args,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


async def _main() -> None:
    procs: list[subprocess.Popen[bytes]] = []
    report: dict[str, Any] = {"mcp": {}, "a2a_cards": {}, "workflows": {}, "error_handling": {}}

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "smoke_mcp_a2a.db"
        base_env = dict(os.environ)
        base_env["PYTHONPATH"] = str(REPO_ROOT)
        base_env["SQLITE_DB_PATH"] = str(db_path)
        base_env["NEXUSOPS_BACKEND_URL"] = BACKEND_URL
        base_env["PLATFORM_AGENT_URL"] = PLATFORM_URL
        base_env["INTELLIGENCE_AGENT_URL"] = INTELLIGENCE_URL

        try:
            # 1. Start controlled FastAPI backend on :8010
            procs.append(
                _spawn(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "app.main:app",
                        "--app-dir",
                        "backend",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "8010",
                    ],
                    base_env,
                )
            )
            await _wait_for_http(f"{BACKEND_URL}/health")

            # Seed one real GitHub service if network is available
            async with httpx.AsyncClient(timeout=20.0) as client:
                reg = await client.post(
                    f"{BACKEND_URL}/api/v1/services",
                    json={
                        "name": "NexusOps",
                        "github_repo_url": "https://github.com/Vyshnavi015/NexusOps",
                    },
                )
                service_id = reg.json()["data"]["id"]
                report["seeded_service"] = {
                    "id": service_id,
                    "status_code": reg.status_code,
                    "metadata_status": reg.json()["data"]["metadata_status"],
                    "provenance": reg.json()["provenance"],
                }

            # 2. Verify all 3 MCP servers and all 11 tools via real ClientSession
            mcp_env = {"NEXUSOPS_BACKEND_URL": BACKEND_URL}
            first_msname: str | None = None
            for name, (script, expected_tools) in EXPECTED_MCP_TOOLS.items():
                discovered = await list_mcp_tools(script, extra_env=mcp_env)
                missing = [t for t in expected_tools if t not in discovered]
                call_results: dict[str, Any] = {}
                for tool in expected_tools:
                    args: dict[str, Any] = {}
                    if tool in {"get_service_details", "get_repository_metadata"}:
                        args = {"service_id": service_id}
                    elif tool == "list_microservices":
                        args = {"page": 1, "page_size": 3, "sort_by": "cpu_p95", "order": "desc"}
                    elif tool == "get_microservice_details":
                        args = {"service_id": first_msname or "unknown"}
                    elif tool == "get_operational_findings":
                        args = {"limit": 5}

                    t0 = time.perf_counter()
                    res = await call_mcp_tool(script, tool, args, extra_env=mcp_env)
                    dt_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    if tool == "list_microservices":
                        items = ((res.get("data") or {}).get("services")) or []
                        if items:
                            first_msname = items[0]["service_id"]
                    call_results[tool] = {
                        "ok": "error" not in res and res.get("availability") != "unavailable",
                        "provenance": res.get("provenance"),
                        "duration_ms": dt_ms,
                    }
                report["mcp"][name] = {
                    "discovered_tools": discovered,
                    "missing_tools": missing,
                    "calls": call_results,
                }

            # 3. Start independent A2A servers on :8001 and :8002
            procs.append(_spawn([sys.executable, "agents/platform/server.py"], base_env))
            procs.append(_spawn([sys.executable, "agents/intelligence/server.py"], base_env))
            await _wait_for_http(f"{PLATFORM_URL}/.well-known/agent-card.json")
            await _wait_for_http(f"{INTELLIGENCE_URL}/.well-known/agent-card.json")

            async with httpx.AsyncClient(timeout=10.0) as client:
                for label, url in [("platform", PLATFORM_URL), ("intelligence", INTELLIGENCE_URL)]:
                    card = await A2ACardResolver(httpx_client=client, base_url=url).get_agent_card()
                    report["a2a_cards"][label] = {
                        "name": card.name,
                        "version": card.version,
                        "skills": [s.id for s in card.skills],
                    }

            # 4. Run all 3 predefined Supervisor workflows via real A2A
            supervisor = SupervisorAgent(
                platform_agent_url=PLATFORM_URL,
                intelligence_agent_url=INTELLIGENCE_URL,
                timeout_seconds=45.0,
            )
            for wf in (
                "platform_health_report",
                "historical_resource_analysis",
                "combined_operational_assessment",
            ):
                res = await supervisor.run_workflow(wf)  # type: ignore[arg-type]
                report["workflows"][wf] = {
                    "status": res["status"],
                    "duration_ms": res["duration_ms"],
                    "provenances": res["provenances"],
                    "tasks": {
                        k: {
                            "ok": v["ok"],
                            "task_id": v.get("task_id"),
                            "state": v.get("task_state"),
                            "error": v.get("error"),
                        }
                        for k, v in res["delegations"].items()
                    },
                }

            # 5. Verify unavailable agent handling (bounded timeout)
            unavail = await send_a2a_task("http://127.0.0.1:8099", "ping", timeout_seconds=2.0)
            report["error_handling"]["unavailable_a2a_agent"] = {
                "ok": unavail["ok"],
                "task_state": unavail["task_state"],
            }

        finally:
            for p in reversed(procs):
                p.terminate()
            for p in reversed(procs):
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
