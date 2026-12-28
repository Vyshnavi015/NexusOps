# NexusOps — A2A Multi-Agent Layer (Phase 5)

Built with the official **A2A Python SDK** (`a2a-sdk==1.4.1`). No LLM, LangGraph, or API keys are used in Phase 5.

| Agent | File | Endpoint / Port | Role |
|---|---|---|---|
| **Platform Agent** | `agents/platform/server.py` | `http://127.0.0.1:8001` | A2A Server exposing `platform.health_report`; calls `github_mcp` & `telemetry_mcp` via stdio MCP |
| **Intelligence Agent** | `agents/intelligence/server.py` | `http://127.0.0.1:8002` | A2A Server exposing `intelligence.resource_analysis`; calls `analytics_mcp` & `telemetry_mcp` via stdio MCP |
| **Supervisor Agent** | `agents/supervisor/supervisor.py` | CLI / Python client | Deterministic A2A client delegating tasks, aggregating artifacts, and preserving provenance |

Agent Card discovery: `GET /.well-known/agent-card.json` on each specialist server.

## Predefined Supervisor Workflows
1. `platform_health_report`
2. `historical_resource_analysis`
3. `combined_operational_assessment`

## Startup Commands
```powershell
# Terminal 1: FastAPI backend (:8000)
.\.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2: Platform A2A Agent (:8001)
.\.venv\Scripts\python.exe agents\platform\server.py

# Terminal 3: Intelligence A2A Agent (:8002)
.\.venv\Scripts\python.exe agents\intelligence\server.py

# Terminal 4: Run Supervisor workflow
.\.venv\Scripts\python.exe agents\supervisor\supervisor.py combined_operational_assessment
```

## Verified End-to-End Smoke Test Results
- `platform_health_report`: `completed` (`21,329.39 ms`), provenances `["live_api", "live_telemetry"]`, `TASK_STATE_COMPLETED`
- `historical_resource_analysis`: `completed` (`27,907.72 ms`), provenances `["historical_production", "live_telemetry"]`, `TASK_STATE_COMPLETED`
- `combined_operational_assessment`: `completed` (`36,352.45 ms`), provenances `["historical_production", "live_api", "live_telemetry"]`, both tasks `TASK_STATE_COMPLETED`

## End-to-end Smoke Test
```powershell
.\.venv\Scripts\python.exe scripts\smoke_test_mcp_a2a.py
```
