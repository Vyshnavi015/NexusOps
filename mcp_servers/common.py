"""Shared read-only HTTP client for NexusOps FastMCP servers."""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx

DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_SECONDS = 15.0


def get_backend_url() -> str:
    return os.environ.get("NEXUSOPS_BACKEND_URL", DEFAULT_BACKEND_URL).rstrip("/")


def get_timeout_seconds() -> float:
    raw = os.environ.get("NEXUSOPS_MCP_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
    try:
        value = float(raw)
        return value if 0 < value <= 60 else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


async def backend_get(
    path: str,
    params: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Perform a bounded read-only GET against the configured NexusOps backend.

    Never fetches arbitrary external URLs; only relative API paths are allowed.
    """
    if not path.startswith("/"):
        return {
            "source": "nexusops_mcp_client",
            "provenance": "live_telemetry",
            "availability": "unavailable",
            "error": {"code": "invalid_path", "message": "Only relative backend paths are allowed."},
            "data": None,
        }

    url = f"{get_backend_url()}{path}"
    timeout = get_timeout_seconds()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url, params=params)
    except httpx.TimeoutException:
        return {
            "source": "nexusops_mcp_client",
            "provenance": "live_telemetry",
            "availability": "unavailable",
            "source_reference": path,
            "error": {
                "code": "backend_timeout",
                "message": f"Timed out contacting NexusOps backend after {timeout}s.",
            },
            "data": None,
        }
    except httpx.RequestError as exc:
        return {
            "source": "nexusops_mcp_client",
            "provenance": "live_telemetry",
            "availability": "unavailable",
            "source_reference": path,
            "error": {
                "code": "backend_unavailable",
                "message": f"Unable to reach NexusOps backend ({type(exc).__name__}).",
            },
            "data": None,
        }

    if response.status_code >= 400:
        detail: Any = f"HTTP {response.status_code}"
        code = "http_error"
        try:
            body = response.json()
            if isinstance(body, dict) and isinstance(body.get("error"), dict):
                code = str(body["error"].get("code", code))
                detail = body["error"].get("message", detail)
        except ValueError:
            pass
        return {
            "source": "nexusops_mcp_client",
            "provenance": "live_telemetry",
            "availability": "unavailable",
            "source_reference": path,
            "error": {"code": code, "message": str(detail), "status_code": response.status_code},
            "data": None,
        }

    try:
        payload = response.json()
    except ValueError:
        return {
            "source": "nexusops_mcp_client",
            "provenance": "live_telemetry",
            "availability": "unavailable",
            "source_reference": path,
            "error": {"code": "invalid_json", "message": "Backend returned non-JSON response."},
            "data": None,
        }

    return payload if isinstance(payload, dict) else {"data": payload}
