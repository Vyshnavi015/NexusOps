"""Read-only FastMCP server for Alibaba 2021 historical workload analytics (stdio)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp.server.mcpserver import MCPServer

from mcp_servers.common import backend_get

mcp = MCPServer("nexusops-analytics-mcp")


@mcp.tool()
async def get_dataset_information() -> dict[str, Any]:
    """Get Alibaba Microservices 2021 dataset manifest, checksum, and license info."""
    return await backend_get("/api/v1/analytics/dataset")


@mcp.tool()
async def get_resource_summary() -> dict[str, Any]:
    """Get deterministic fleet-level CPU/memory summary over the historical dataset."""
    return await backend_get("/api/v1/analytics/summary")


@mcp.tool()
async def list_microservices(
    page: int = 1,
    page_size: int = 10,
    sort_by: str = "cpu_p95",
    order: str = "desc",
) -> dict[str, Any]:
    """List paginated microservice resource summaries (keyed by msname)."""
    bounded_page = max(1, int(page))
    bounded_size = min(100, max(1, int(page_size)))
    allowed_sort = {"service_id", "sample_count", "cpu_mean", "cpu_p95", "memory_mean", "memory_p95"}
    safe_sort = sort_by if sort_by in allowed_sort else "cpu_p95"
    safe_order = "asc" if str(order).lower() == "asc" else "desc"
    return await backend_get(
        "/api/v1/analytics/services",
        params={
            "page": bounded_page,
            "page_size": bounded_size,
            "sort_by": safe_sort,
            "order": safe_order,
        },
    )


@mcp.tool()
async def get_microservice_details(service_id: str) -> dict[str, Any]:
    """Get utilization statistics, relative-time trend, and findings for one msname."""
    cleaned = service_id.strip()
    if not cleaned:
        return {
            "source": "nexusops_mcp_client",
            "provenance": "historical_production",
            "availability": "unavailable",
            "error": {"code": "invalid_service_id", "message": "service_id must be non-empty."},
            "data": None,
        }
    return await backend_get(f"/api/v1/analytics/services/{quote(cleaned, safe='')}")


@mcp.tool()
async def get_operational_findings(
    high_cpu_p95: float = 0.70,
    high_memory_p95: float = 0.85,
    limit: int = 20,
) -> dict[str, Any]:
    """Get ranked heuristic findings grounded in measured Alibaba 2021 statistics."""
    bounded_limit = min(100, max(1, int(limit)))
    return await backend_get(
        "/api/v1/analytics/findings",
        params={
            "high_cpu_p95": float(high_cpu_p95),
            "high_memory_p95": float(high_memory_p95),
            "limit": bounded_limit,
        },
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
