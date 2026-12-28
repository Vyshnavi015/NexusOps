# NexusOps — MCP Servers (Phase 4)

Three read-only **FastMCP** (`mcp==2.4.1`, `MCPServer`) servers using **stdio** transport and one shared HTTP client (`mcp_servers/common.py`):

| Server | File | Tools | Provenance |
|---|---|---|---|
| `github_mcp` | `mcp_servers/github_mcp/server.py` | `list_services`, `get_service_details`, `get_repository_metadata` | `live_telemetry` / `live_api` |
| `telemetry_mcp` | `mcp_servers/telemetry_mcp/server.py` | `get_platform_health`, `get_monitoring_summary`, `get_request_statistics` | `live_telemetry` |
| `analytics_mcp` | `mcp_servers/analytics_mcp/server.py` | `get_dataset_information`, `get_resource_summary`, `list_microservices`, `get_microservice_details`, `get_operational_findings` | `historical_production` |

## Security & Guardrails
- Read-only only; no arbitrary external URL fetching, shell execution, or mutations.
- All requests are bounded by `NEXUSOPS_MCP_TIMEOUT_SECONDS` (default `15.0`) and target relative paths on `NEXUSOPS_BACKEND_URL` (default `http://127.0.0.1:8000`).

## Run standalone (stdio)
```powershell
.\.venv\Scripts\python.exe mcp_servers\github_mcp\server.py
.\.venv\Scripts\python.exe mcp_servers\telemetry_mcp\server.py
.\.venv\Scripts\python.exe mcp_servers\analytics_mcp\server.py
```

## Smoke test (MCP + A2A)
```powershell
.\.venv\Scripts\python.exe scripts\smoke_test_mcp_a2a.py
```
