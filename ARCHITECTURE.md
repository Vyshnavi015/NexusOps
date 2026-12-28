# NexusOps — Architecture Design

## 1. Architectural Principles

- **Protocol-first agent interoperability**: Agent-to-agent delegation uses the **A2A Python SDK** (real Agent Cards and A2A task/message protocol), and tool/data access uses the **MCP Python SDK** (typed tools, structured responses).
- **Thin, modular boundaries**: Frontend, FastAPI backend, agents, MCP servers, templates, and monitoring each live in dedicated directories with explicit contracts.
- **Zero fabricated data**: Every response envelope carries `source` and `provenance` (`live_api`, `live_telemetry`, `historical_production`, or `test_fixture`).
- **Low operational footprint**: Single-node local execution with SQLite, Prometheus, and Docker Compose — no Kubernetes, Terraform, or Kafka.
- **Token-budget aware**: LangGraph workflows fetch structured data via MCP first and invoke Gemini/Groq only for planning/routing where needed and concise synthesis.

---

## 2. High-Level Component Diagram

```mermaid
flowchart TB
    subgraph UI["Frontend (React + Vite)"]
        Dash["Catalog | Deploy | Monitor | Workload | Agents"]
    end

    subgraph API["Backend (FastAPI + SQLite)"]
        REST["REST API (/api/*)"]
        DB[("SQLite DB")]
        TMPL["Template Renderer"]
        Health["/health & /metrics"]
    end

    subgraph Agents["Multi-Agent Layer (LangGraph + A2A Python SDK)"]
        Sup["Supervisor Agent\n(LangGraph Orchestrator)"]
        Plat["Platform Agent\n(A2A Server)"]
        Intel["Intelligence Agent\n(A2A Server)"]
    end

    subgraph MCP["Tool & Data Layer (MCP Python SDK)"]
        GHMCP["github_mcp"]
        TelMCP["telemetry_mcp"]
        AnaMCP["analytics_mcp"]
    end

    subgraph Sources["Real Data & Infrastructure"]
        GH["GitHub REST API"]
        Prom["Prometheus"]
        Docker["Local / Docker Metrics"]
        Ali["Alibaba Microservices 2021\n(Pandas + NumPy)"]
        TDir["templates/"]
    end

    Dash --> REST
    REST --> DB
    REST --> TMPL
    TMPL --> TDir
    REST --> Sup

    Sup -- "A2A Protocol\n(Agent Card / Task)" --> Plat
    Sup -- "A2A Protocol\n(Agent Card / Task)" --> Intel

    Plat -- "MCP Protocol" --> GHMCP
    Plat -- "MCP Protocol" --> TelMCP
    Intel -- "MCP Protocol" --> TelMCP
    Intel -- "MCP Protocol" --> AnaMCP

    GHMCP --> GH
    TelMCP --> Prom
    TelMCP --> Docker
    TelMCP --> Health
    AnaMCP --> Ali

    Prom -- "scrape" --> Health
```

---

## 3. Component Responsibilities

| Directory | Component | Responsibility |
|---|---|---|
| `frontend/` | React + Vite Dashboard | Displays service catalog, template deployment forms, Prometheus live metrics, Alibaba 2021 workload visualizations, and agent execution traces with provenance badges. |
| `backend/app/api/` | FastAPI Routers | HTTP API layer for catalog, deployments, monitoring proxies, analytics queries, and agent chat/analysis requests. |
| `backend/app/core/` | Core Infrastructure | Environment config, SQLite connection/session management, logging, Prometheus instrumentation, and provenance envelope helpers. |
| `backend/app/models/` | Data Models | SQLite schema models for services, template definitions, deployment records, cached repo snapshots, and agent audit logs. |
| `backend/app/services/` | Domain Services | GitHub API client & cache, reusable template validation/rendering, deployment lifecycle tracking, Prometheus query client. |
| `backend/app/analytics/` | Pure Analytics Layer | FastAPI-independent Alibaba Microservices 2021 HTTP range acquisition, chunked preprocessing, and deterministic Pandas/NumPy analytics (ready for MCP reuse). |
| `agents/supervisor/` | Supervisor Agent | LangGraph state machine that classifies intent, discovers specialist Agent Cards, delegates subtasks over A2A, aggregates evidence, and returns a cited final answer. |
| `agents/platform/` | Platform Agent | A2A-compliant server specializing in service catalog lookups, GitHub repo health/metadata, reusable templates, and validated self-service deployment requests via MCP. |
| `agents/intelligence/` | Intelligence Agent | A2A-compliant server specializing in live Prometheus/local telemetry analysis and Alibaba 2021 historical production workload analysis via MCP. |
| `mcp_servers/github_mcp/` | GitHub MCP Server | Exposes read-only MCP tools wrapping the GitHub REST API (repo metadata, branches, recent commits, issues). |
| `mcp_servers/telemetry_mcp/` | Telemetry MCP Server | Exposes MCP tools querying Prometheus HTTP API, backend `/health`/`/metrics`, and local/Docker runtime stats. |
| `mcp_servers/analytics_mcp/` | Analytics MCP Server | Exposes MCP tools backed by Pandas/NumPy over the Alibaba Microservices 2021 dataset and cached aggregates. |
| `templates/` | Deployment Templates | Reusable, parameterized service templates (e.g., Compose fragments, env examples, healthcheck metadata). |
| `monitoring/` | Prometheus Config | `prometheus.yml` scrape configuration and optional alert/recording rules. |
| `data/` | Data Storage | `alibaba_2021/` (gitignored raw traces), `processed/` (gitignored derived aggregates), `fixtures/` (tracked test fixtures only). |
| `infra/docker/` | Container Definitions | Dockerfiles and Docker Compose configuration for local parity and optional AWS EC2 deployment. |
| `.github/workflows/` | CI/CD | GitHub Actions workflows for backend checks, frontend build verification, and optional container build checks. |

---

## 4. A2A Protocol Integration

NexusOps uses the **A2A Python SDK** for actual cross-agent communication rather than in-process function calls pretending to be multi-agent.

### Agent Topology
- **Supervisor Agent** acts as the **A2A Client** (and optionally exposes an A2A endpoint) driven by a **LangGraph** workflow (`classify → discover → delegate → synthesize`).
- **Platform Agent** runs as an **A2A Server** publishing an **Agent Card** (`/.well-known/agent-card.json` / SDK standard discovery path) declaring skills such as:
  - `catalog.inspect_service`
  - `github.get_repo_status`
  - `deployment.preview_template`
  - `deployment.create_request`
- **Intelligence Agent** runs as an **A2A Server** publishing an **Agent Card** declaring skills such as:
  - `monitoring.query_live_metrics`
  - `monitoring.check_service_health`
  - `workload.analyze_alibaba_service`
  - `workload.compare_live_vs_historical`

### A2A Request Lifecycle
```mermaid
sequenceDiagram
    participant U as User / Frontend
    participant B as FastAPI Backend
    participant S as Supervisor (LangGraph)
    participant P as Platform Agent (A2A)
    participant I as Intelligence Agent (A2A)
    participant M as MCP Servers

    U->>B: POST /api/agents/query
    B->>S: Invoke LangGraph workflow
    S->>S: Route intent & build plan
    par Delegation via A2A SDK
        S->>P: Send A2A Task (service / repo / template)
        P->>M: Call MCP tools (github_mcp / telemetry_mcp)
        M-->>P: Typed data + provenance tag
        P-->>S: A2A Task Result (artifacts + status)
    and
        S->>I: Send A2A Task (metrics / Alibaba 2021)
        I->>M: Call MCP tools (telemetry_mcp / analytics_mcp)
        M-->>I: Typed data + provenance tag
        I-->>S: A2A Task Result (artifacts + status)
    end
    S->>S: Synthesize concise answer with citations
    S-->>B: Structured response + agent trace + provenance
    B-->>U: JSON response
```

### Design Guardrails for A2A
- Keep delegation explicit and bounded (max 1 round of parallel specialist calls by default) to avoid runaway agent loops and protect free-tier AI credits.
- Capture A2A task IDs, selected agent skills, and latency in the response trace so the UI can show real multi-agent collaboration.
- Every A2A artifact preserves the underlying MCP `provenance` tag verbatim.

---

## 5. MCP Protocol Integration

NexusOps uses the **MCP Python SDK** to decouple agents from raw APIs, filesystems, and database queries.

### Server Design & Transport
- **Local development**: `stdio` transport or local HTTP (`streamable-http`) managed cleanly per server. Using `streamable-http` in Docker Compose allows agents and servers to run as independent processes/containers; `stdio` works cleanly for zero-port local development. The exact transport mode will be selected and locked in Phase 5 based on the installed `mcp` SDK version.
- Each server is intentionally small, typed, and stateless where possible.

### Tool Envelope Contract
Every MCP tool returns a consistent JSON structure:
```json
{
  "source": "github_rest_api | prometheus | local_docker | alibaba_2021 | unit_fixture",
  "provenance": "live_api | live_telemetry | historical_production | test_fixture",
  "collected_at": "ISO-8601 UTC timestamp",
  "cache_status": "live | hit | miss | bypass | none",
  "source_reference": "URL or endpoint path",
  "availability": "available | partial | unavailable",
  "warnings": [],
  "data": {}
}
```
If an external dependency is unreachable (e.g., Docker not running, GitHub rate limit hit, Alibaba trace subset not yet downloaded), the tool **returns an explicit error/warning** rather than fabricating values.

---

## 6. Primary Data Flows

### 6.1 Service Catalog & GitHub Sync
1. Developer registers a service in the UI (or calls `POST /api/services`).
2. Backend validates input and persists metadata to SQLite.
3. Backend sync service queries GitHub REST API (with TTL cache in SQLite) and stores snapshot tagged `live_telemetry`.
4. Frontend renders the service card with live repo metadata and last-synced timestamp.

### 6.2 Self-Service Deployment from Template
1. Developer selects a template from `templates/` and supplies parameters.
2. Backend validates parameters against the template schema and renders preview artifacts (read-only dry run).
3. Upon confirmation, backend saves the rendered config and deployment record in SQLite (`pending` → `rendered` / `deployed` / `failed`, depending on runtime environment).
4. If Docker Compose execution is unavailable (e.g., host has no Docker), NexusOps records the artifact as `rendered` and clearly reports why container execution was skipped — never faking a running deployment.

### 6.3 Live Monitoring
1. FastAPI exports real request/latency/error/deployment metrics at `/metrics`.
2. Prometheus scrapes `/metrics` on a configured interval.
3. Backend monitoring endpoints and `telemetry_mcp` query Prometheus HTTP API (`live_telemetry`) and optionally local/Docker stats when available.

### 6.4 Historical Production Workload Analysis
1. Operator/script downloads a scoped subset of Alibaba Microservices 2021 CSV traces into `data/alibaba_2021/`.
2. Pandas/NumPy ingestion pipeline cleans, validates schemas, and computes summary tables stored in `data/processed/` (and optionally indexed in SQLite).
3. Backend analytics endpoints and `analytics_mcp` query those real aggregates and tag all outputs `historical_production`.

---

## 7. Deployment Topologies

| Mode | Services | Notes |
|---|---|---|
| **Local Dev** | FastAPI (`uvicorn`), Vite dev server, local MCP servers, local A2A agent processes, optional local Prometheus binary | Works on Windows without Docker during Phases 1–2 and 4–7. |
| **Docker Compose** | `frontend`, `backend`, `prometheus`, A2A agent services, MCP servers (shared SQLite & data volumes) | Primary reproducible runtime; requires Docker Desktop / Engine installation. |
| **Optional AWS EC2** | Same Docker Compose stack on a single EC2 instance behind security groups | Zero architectural changes; no K8s/Terraform required. |
