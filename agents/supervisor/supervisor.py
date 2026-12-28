"""NexusOps Supervisor Agent — deterministic A2A client and orchestrator.

Supports three predefined workflows without LLM calls:
1. platform_health_report
2. historical_resource_analysis
3. combined_operational_assessment
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Literal

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.common import DEFAULT_A2A_TIMEOUT, send_a2a_task

WorkflowName = Literal[
    "platform_health_report",
    "historical_resource_analysis",
    "combined_operational_assessment",
]

DEFAULT_PLATFORM_URL = "http://127.0.0.1:8001"
DEFAULT_INTELLIGENCE_URL = "http://127.0.0.1:8002"


class SupervisorAgent:
    """Routes bounded workflows to Platform and Intelligence A2A servers."""

    def __init__(
        self,
        platform_agent_url: str | None = None,
        intelligence_agent_url: str | None = None,
        timeout_seconds: float = DEFAULT_A2A_TIMEOUT,
    ) -> None:
        self.platform_agent_url = (
            platform_agent_url
            or os.environ.get("PLATFORM_AGENT_URL", DEFAULT_PLATFORM_URL)
        ).rstrip("/")
        self.intelligence_agent_url = (
            intelligence_agent_url
            or os.environ.get("INTELLIGENCE_AGENT_URL", DEFAULT_INTELLIGENCE_URL)
        ).rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def run_workflow(self, workflow: WorkflowName) -> dict[str, Any]:
        started = time.perf_counter()
        delegations: dict[str, dict[str, Any]] = {}

        if workflow == "platform_health_report":
            delegations["platform"] = await send_a2a_task(
                self.platform_agent_url,
                "platform_health_report",
                timeout_seconds=self.timeout_seconds,
            )
        elif workflow == "historical_resource_analysis":
            delegations["intelligence"] = await send_a2a_task(
                self.intelligence_agent_url,
                "historical_resource_analysis",
                timeout_seconds=self.timeout_seconds,
            )
        elif workflow == "combined_operational_assessment":
            plat_res, intel_res = await asyncio.gather(
                send_a2a_task(
                    self.platform_agent_url,
                    "platform_health_report",
                    timeout_seconds=self.timeout_seconds,
                ),
                send_a2a_task(
                    self.intelligence_agent_url,
                    "historical_resource_analysis",
                    timeout_seconds=self.timeout_seconds,
                ),
            )
            delegations["platform"] = plat_res
            delegations["intelligence"] = intel_res
        else:
            raise ValueError(f"Unsupported workflow: {workflow}")

        provenances: set[str] = set()
        for res in delegations.values():
            payload = res.get("payload")
            if isinstance(payload, dict):
                for p in payload.get("provenances", []):
                    if isinstance(p, str):
                        provenances.add(p)

        all_ok = all(res.get("ok") for res in delegations.values())
        any_ok = any(res.get("ok") for res in delegations.values())
        status = "completed" if all_ok else ("partial" if any_ok else "unavailable")

        return {
            "workflow": workflow,
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 2),
            "provenances": sorted(provenances),
            "delegations": delegations,
        }


async def _main() -> None:
    workflow = sys.argv[1] if len(sys.argv) > 1 else "combined_operational_assessment"
    supervisor = SupervisorAgent()
    result = await supervisor.run_workflow(workflow)  # type: ignore[arg-type]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
