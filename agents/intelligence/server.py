"""NexusOps Intelligence Agent — independent A2A server on localhost:8002.

Uses real stdio MCP sessions to analytics_mcp and telemetry_mcp only.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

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

ANALYTICS_MCP = MCP_DIR / "analytics_mcp" / "server.py"
TELEMETRY_MCP = MCP_DIR / "telemetry_mcp" / "server.py"


def create_intelligence_agent_card(url: str = "http://127.0.0.1:8002") -> AgentCard:
    return AgentCard(
        name="NexusOps Intelligence Agent",
        description="Analyzes Alibaba 2021 historical production workloads and live telemetry via MCP.",
        version="0.5.0",
        supported_interfaces=[
            AgentInterface(url=url, protocol_binding="JSONRPC", protocol_version="1.0")
        ],
        capabilities=AgentCapabilities(streaming=False, push_notifications=False),
        default_input_modes=["text/plain"],
        default_output_modes=["application/json", "text/plain"],
        skills=[
            AgentSkill(
                id="intelligence.resource_analysis",
                name="Historical Resource Analysis",
                description="Retrieves Alibaba 2021 dataset info, resource summary, top microservices, operational findings, and live backend health via MCP.",
                tags=["analytics", "alibaba_2021", "historical_production", "telemetry"],
                examples=["historical_resource_analysis"],
            )
        ],
    )


class IntelligenceAgentExecutor(AgentExecutor):
    """A2A executor delegating all data access to analytics_mcp and telemetry_mcp."""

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
            dataset = await call_mcp_tool(ANALYTICS_MCP, "get_dataset_information", extra_env=env)
            summary = await call_mcp_tool(ANALYTICS_MCP, "get_resource_summary", extra_env=env)
            microservices = await call_mcp_tool(
                ANALYTICS_MCP,
                "list_microservices",
                {"page": 1, "page_size": 5, "sort_by": "cpu_p95", "order": "desc"},
                extra_env=env,
            )
            findings = await call_mcp_tool(
                ANALYTICS_MCP,
                "get_operational_findings",
                {"limit": 10},
                extra_env=env,
            )
            health = await call_mcp_tool(TELEMETRY_MCP, "get_platform_health", extra_env=env)

            provenances: set[str] = set()
            for block in (dataset, summary, microservices, findings, health):
                prov = block.get("provenance")
                if isinstance(prov, str):
                    provenances.add(prov)

            result = {
                "agent": "intelligence_agent",
                "workflow_prompt": prompt,
                "mcp_servers_used": ["analytics_mcp", "telemetry_mcp"],
                "provenances": sorted(provenances),
                "dataset_information": dataset,
                "resource_summary": summary,
                "top_microservices": microservices,
                "operational_findings": findings,
                "live_platform_health": health,
            }
            await updater.add_artifact(
                parts=[Part(text=json.dumps(result))],
                name="historical_resource_analysis",
            )
            await updater.complete()
        except Exception as exc:
            await updater.failed(
                message=make_agent_text_message(
                    f"Intelligence Agent failed: {type(exc).__name__}: {exc}"
                )
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.cancel()


def create_app(url: str = "http://127.0.0.1:8002", backend_url: str | None = None):
    return build_a2a_app(
        agent_card=create_intelligence_agent_card(url=url),
        executor=IntelligenceAgentExecutor(backend_url=backend_url),
    )


app = create_app(
    url=os.environ.get("INTELLIGENCE_AGENT_URL", "http://127.0.0.1:8002"),
    backend_url=os.environ.get("NEXUSOPS_BACKEND_URL"),
)


if __name__ == "__main__":
    port = int(os.environ.get("INTELLIGENCE_AGENT_PORT", "8002"))
    uvicorn.run(app, host="127.0.0.1", port=port)
