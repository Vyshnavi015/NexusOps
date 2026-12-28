"""NexusOps Platform Agent — independent A2A server on localhost:8001.

Uses real stdio MCP sessions to github_mcp and telemetry_mcp only.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    Part,
    Task,
    TaskState,
    TaskStatus,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.common import (
    MCP_DIR,
    build_a2a_app,
    call_mcp_tool,
    extract_user_text,
    make_agent_text_message,
)

GITHUB_MCP = MCP_DIR / "github_mcp" / "server.py"
TELEMETRY_MCP = MCP_DIR / "telemetry_mcp" / "server.py"


def create_platform_agent_card(url: str = "http://127.0.0.1:8001") -> AgentCard:
    return AgentCard(
        name="NexusOps Platform Agent",
        description="Retrieves live backend health, telemetry, and GitHub service catalog data via MCP.",
        version="0.5.0",
        supported_interfaces=[
            AgentInterface(url=url, protocol_binding="JSONRPC", protocol_version="1.0")
        ],
        capabilities=AgentCapabilities(streaming=False, push_notifications=False),
        default_input_modes=["text/plain"],
        default_output_modes=["application/json", "text/plain"],
        skills=[
            AgentSkill(
                id="platform.health_report",
                name="Platform Health Report",
                description="Collects live backend health, monitoring summary, request statistics, and registered GitHub services via MCP.",
                tags=["platform", "health", "github", "telemetry"],
                examples=["platform_health_report"],
            )
        ],
    )


class PlatformAgentExecutor(AgentExecutor):
    """A2A executor delegating all data access to github_mcp and telemetry_mcp."""

    def __init__(self, backend_url: str | None = None) -> None:
        self.backend_url = backend_url

    def _env(self) -> dict[str, str] | None:
        if not self.backend_url:
            return None
        return {"NEXUSOPS_BACKEND_URL": self.backend_url}

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task
        if task is None:
            task = Task(
                id=context.task_id,
                context_id=context.context_id,
                status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
            )
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)
        await updater.start_work()

        prompt = extract_user_text(context.message)
        env = self._env()

        try:
            health = await call_mcp_tool(TELEMETRY_MCP, "get_platform_health", extra_env=env)
            monitoring = await call_mcp_tool(TELEMETRY_MCP, "get_monitoring_summary", extra_env=env)
            request_stats = await call_mcp_tool(TELEMETRY_MCP, "get_request_statistics", extra_env=env)
            services = await call_mcp_tool(GITHUB_MCP, "list_services", extra_env=env)

            provenances: set[str] = set()
            for block in (health, monitoring, request_stats, services):
                prov = block.get("provenance")
                if isinstance(prov, str):
                    provenances.add(prov)

            service_items = ((services.get("data") or {}).get("services")) or []
            for svc in service_items:
                if isinstance(svc, dict) and isinstance(svc.get("metadata_provenance"), str):
                    provenances.add(svc["metadata_provenance"])

            repo_details: list[dict[str, Any]] = []
            for svc in service_items[:5]:
                sid = svc.get("id") if isinstance(svc, dict) else None
                if sid:
                    meta = await call_mcp_tool(
                        GITHUB_MCP,
                        "get_repository_metadata",
                        {"service_id": sid},
                        extra_env=env,
                    )
                    if isinstance(meta.get("provenance"), str):
                        provenances.add(meta["provenance"])
                    repo_details.append(meta)

            result = {
                "agent": "platform_agent",
                "workflow_prompt": prompt,
                "mcp_servers_used": ["telemetry_mcp", "github_mcp"],
                "provenances": sorted(provenances),
                "platform_health": health,
                "monitoring_summary": monitoring,
                "request_statistics": request_stats,
                "service_catalog": services,
                "repository_metadata": repo_details,
            }
            await updater.add_artifact(
                parts=[Part(text=json.dumps(result))],
                name="platform_health_report",
            )
            await updater.complete()
        except Exception as exc:
            await updater.failed(
                message=make_agent_text_message(f"Platform Agent failed: {type(exc).__name__}: {exc}")
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.cancel()


def create_app(url: str = "http://127.0.0.1:8001", backend_url: str | None = None):
    return build_a2a_app(
        agent_card=create_platform_agent_card(url=url),
        executor=PlatformAgentExecutor(backend_url=backend_url),
    )


app = create_app(
    url=os.environ.get("PLATFORM_AGENT_URL", "http://127.0.0.1:8001"),
    backend_url=os.environ.get("NEXUSOPS_BACKEND_URL"),
)


if __name__ == "__main__":
    port = int(os.environ.get("PLATFORM_AGENT_PORT", "8001"))
    uvicorn.run(app, host="127.0.0.1", port=port)
