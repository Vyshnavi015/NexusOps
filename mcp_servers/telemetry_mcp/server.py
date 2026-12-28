"""Read-only FastMCP server for live NexusOps backend telemetry (stdio)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp.server.mcpserver import MCPServer

from mcp_servers.common import backend_get

mcp = MCPServer("nexusops-telemetry-mcp")


@mcp.tool()
async def get_platform_health() -> dict[str, Any]:
    """Get live NexusOps backend and SQLite health status."""
    return await backend_get("/health")


@mcp.tool()
async def get_monitoring_summary() -> dict[str, Any]:
    """Get live backend telemetry including uptime, traffic, latency, and process metrics."""
    return await backend_get("/api/v1/monitoring/summary")


@mcp.tool()
async def get_request_statistics() -> dict[str, Any]:
    """Get HTTP request counts, error counts, latency summary, and bounded route metrics."""
    env = await backend_get("/api/v1/monitoring/summary")
    if env.get("error"):
        return env
    data = env.get("data") or {}
    return {
        "source": env.get("source", "nexusops_backend_metrics"),
        "provenance": env.get("provenance", "live_telemetry"),
        "collected_at": env.get("collected_at"),
        "cache_status": env.get("cache_status"),
        "source_reference": env.get("source_reference"),
        "availability": env.get("availability"),
        "warnings": env.get("warnings", []),
        "data": {
            "uptime_seconds": data.get("uptime_seconds"),
            "business_traffic": data.get("business_traffic"),
            "monitoring_traffic": data.get("monitoring_traffic"),
            "route_counts": data.get("route_counts", []),
            "metric_semantics": data.get("metric_semantics", {}),
        },
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
