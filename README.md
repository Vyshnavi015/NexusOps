# NexusOps

**Agentic AI-Native Internal Developer Platform (IDP)** for developer self-service, live application monitoring, and intelligent operational analysis.

> **Current Status:** Phases 0–8 (local platform, MCP, A2A, LangGraph, golden-path templates, CI workflow, and portal) **Complete**. Cloud deployment (AWS EC2) is explicitly deferred.

## Unified Local Startup (Windows PowerShell)

```powershell
# Start backend (:8000), Platform A2A (:8001), Intelligence A2A (:8002), and Vite UI (:5173)
.\scripts\start_nexusops.ps1

# Stop only the processes launched by start_nexusops.ps1
.\scripts\stop_nexusops.ps1
```

---

## Capabilities (Target Scope)

1. **Application Service Catalog** — SQLite-backed catalog enriched with real repository metadata from the GitHub REST API.
2. **Self-Service Deployment** — Parameterized, reusable deployment templates with validation and deployment audit tracking.
3. **Live Monitoring & Health** — FastAPI `/health` and `/metrics` endpoints, Prometheus scraping, and local/Docker telemetry.
4. **Multi-Agent Collaboration (A2A)** — **Supervisor**, **Platform**, and **Intelligence** agents orchestrated with **LangGraph** and communicating via the **A2A Python SDK**.
5. **Tool & Data Integration (MCP)** — Dedicated **MCP Python SDK** servers wrapping GitHub REST API, Prometheus/local telemetry, and historical workload analytics.
6. **Historical Production Workload Analysis** — Real production trace processing with **Pandas** and **NumPy** using [Alibaba Cluster Trace Microservices v2021](https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2021).

---

## Technology Stack

- **Frontend:** React, Vite
- **Backend:** Python, FastAPI
- **Database:** SQLite
- **Data Processing:** Pandas, NumPy
- **Agent Orchestration:** LangGraph
- **Agent Communication:** A2A Python SDK
- **Tool Integration:** MCP Python SDK
- **LLM:** Gemini or Groq (free tier)
- **Monitoring:** Prometheus
- **Packaging & CI:** Docker Compose, GitHub Actions (optional final deployment on AWS EC2)

---

## Repository Structure

```text
NexusOps/
├── frontend/                  # React + Vite dashboard
├── backend/                   # FastAPI REST API, SQLite models, services, tests
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   └── services/
│   └── tests/
├── agents/                    # LangGraph orchestration & A2A agents
│   ├── supervisor/
│   ├── platform/
│   └── intelligence/
├── mcp_servers/               # MCP Python SDK servers
│   ├── github_mcp/
│   ├── telemetry_mcp/
│   └── analytics_mcp/
├── templates/                 # Reusable self-service deployment templates
├── monitoring/                # Prometheus configuration
├── data/
│   ├── alibaba_2021/          # Raw Alibaba 2021 trace subset (gitignored)
│   ├── fixtures/              # Tracked test fixtures only
│   └── processed/             # Derived aggregates (gitignored)
├── infra/docker/              # Dockerfiles & Docker Compose
├── .github/workflows/         # GitHub Actions CI
├── ARCHITECTURE.md            # Component, data flow, A2A & MCP design
├── PROGRESS.md                # Phase-by-phase tracker & env verification
├── REQUIREMENTS.md            # Finalized scope, constraints & requirements
└── .gitignore
```

---

## Data Provenance Policy

NexusOps **never fabricates operational data**. Every output explicitly distinguishes:

- `live_api` — Live responses from external REST APIs (e.g., GitHub REST API; cached responses marked `cache_status: "hit"`).
- `live_telemetry` — App `/health` & `/metrics`, SQLite catalog state, Prometheus, local/Docker metrics.
- `historical_production` — Alibaba Microservices 2021 production trace dataset.
- `test_fixture` — Static payloads used solely for automated tests.

---

## Phase 1 Quickstart (Backend)

### 1. Create virtual environment and install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

Optional: copy `.env.example` to `.env` and add a `GITHUB_TOKEN` for higher GitHub REST API rate limits (unauthenticated public repository access works without a token).

### 2. Start the FastAPI backend

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### 3. Run automated tests

```powershell
.\.venv\Scripts\pytest.exe backend/tests -v
```

### 4. Example API calls

```powershell
# Health check
curl.exe http://127.0.0.1:8000/health

# Register a public GitHub repository
curl.exe -X POST http://127.0.0.1:8000/api/v1/services `
  -H "Content-Type: application/json" `
  -d '{"name":"NexusOps","github_repo_url":"https://github.com/Vyshnavi015/NexusOps"}'

# List services
curl.exe http://127.0.0.1:8000/api/v1/services

# Sync repository metadata (uses 300s TTL cache; append ?force=true to bypass)
curl.exe -X POST http://127.0.0.1:8000/api/v1/services/<SERVICE_ID>/sync
```

---

## Phase 2 Quickstart (Alibaba 2021 Dataset & Analytics)

### 1. Acquire the bounded real production subset (35,000 rows, ~4.5 MiB downloaded)

```powershell
.\.venv\Scripts\python.exe backend\app\analytics\acquire_alibaba_2021.py --records 35000
```

See [DATASET.md](DATASET.md) for official source URL, license context, actual CSV schema, SHA-256 checksum, sampling limitations, and documented transformations. Raw and processed trace files remain gitignored.

### 2. Analytics API endpoints (`provenance: "historical_production"`)

```powershell
curl.exe http://127.0.0.1:8000/api/v1/analytics/dataset
curl.exe http://127.0.0.1:8000/api/v1/analytics/summary
curl.exe "http://127.0.0.1:8000/api/v1/analytics/services?page=1&page_size=20&sort_by=cpu_p95&order=desc"
curl.exe http://127.0.0.1:8000/api/v1/analytics/services/<MSNAME_SERVICE_ID>
curl.exe "http://127.0.0.1:8000/api/v1/analytics/findings?high_cpu_p95=0.70&high_memory_p95=0.85&limit=20"
```

---

## Phase 3 Quickstart (Developer Portal & Live Monitoring)

### 1. Start the FastAPI backend

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

### 2. Install frontend packages and start Vite dev server

```powershell
cd frontend
npm install
npm run dev
```

- Developer Portal: `http://localhost:5173`
- Pages: Overview (`/`), Service Catalog (`/services`), Resource Intelligence (`/analytics`), Live Monitoring (`/monitoring`)
- Live Monitoring API: `GET http://127.0.0.1:8000/api/v1/monitoring/summary` (`provenance: "live_telemetry"`)
- Prometheus exposition: `GET http://127.0.0.1:8000/metrics`

### 3. Typecheck and build the frontend

```powershell
cd frontend
npm run build
```

---

## Documentation

- [REQUIREMENTS.md](REQUIREMENTS.md) — Finalized scope, functional/non-functional requirements, constraints, and verified environment.
- [ARCHITECTURE.md](ARCHITECTURE.md) — Component responsibilities, data flows, A2A and MCP integration design.
- [PROGRESS.md](PROGRESS.md) — Phase-by-phase tracker, blockers, and Phase 1 readiness checklist.

---

## Verified Local Environment (Phase 0)

- **OS:** Windows (`10.0.26300.0`)
- **Python:** `3.13.4` (`pip 26.2.1`)
- **Node.js / npm:** `v20.19.2` / `10.8.2`
- **Git:** `2.45.2.windows.1`
- **Docker / Docker Compose:** Not installed or not on `PATH` (see [PROGRESS.md](PROGRESS.md) blocker `B-1`)
