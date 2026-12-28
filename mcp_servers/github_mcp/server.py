"""Read-only FastMCP server for the NexusOps GitHub Service Catalog (stdio)."""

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

mcp = MCPServer("nexusops-github-mcp")


@mcp.tool()
async def list_services() -> dict[str, Any]:
    """List registered services from the NexusOps SQLite catalog (read-only)."""
    return await backend_get("/api/v1/services")


@mcp.tool()
async def get_service_details(service_id: str) -> dict[str, Any]:
    """Get details for a single registered service by its catalog service_id."""
    cleaned = service_id.strip()
    if not cleaned:
        return {
            "source": "nexusops_mcp_client",
            "provenance": "live_telemetry",
            "availability": "unavailable",
            "error": {"code": "invalid_service_id", "message": "service_id must be non-empty."},
            "data": None,
        }
    return await backend_get(f"/api/v1/services/{quote(cleaned, safe='')}")


@mcp.tool()
async def get_repository_metadata(service_id: str) -> dict[str, Any]:
    """Get cached/live GitHub repository metadata for a registered service."""
    env = await get_service_details(service_id)
    if env.get("error"):
        return env
    data = env.get("data") or {}
    return {
        "source": env.get("source", "github_rest_api"),
        "provenance": env.get("provenance", "live_api"),
        "collected_at": env.get("collected_at"),
        "cache_status": env.get("cache_status"),
        "source_reference": env.get("source_reference"),
        "availability": env.get("availability"),
        "warnings": env.get("warnings", []),
        "data": {
            "service_id": data.get("id"),
            "service_name": data.get("name"),
            "github_repo_url": data.get("github_repo_url"),
            "repo_owner": data.get("repo_owner"),
            "repo_name": data.get("repo_name"),
            "metadata_status": data.get("metadata_status"),
            "metadata_error": data.get("metadata_error"),
            "last_synced_at": data.get("last_synced_at"),
            "repository_metadata": data.get("repository_metadata"),
        },
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
