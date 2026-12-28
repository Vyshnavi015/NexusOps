# NexusOps — Requirements Specification

## 1. Project Overview

**NexusOps** is an Agentic AI-Native Internal Developer Platform (IDP) for developer self-service, live application monitoring, and intelligent operational analysis.

It is designed for a single developer operating with limited free AI credits while demonstrating production-grade patterns across:
- **Platform Engineering**: service catalog, reusable deployment templates, Prometheus observability, Docker Compose packaging, and GitHub Actions CI.
- **Forward Deployed Engineering**: real integrations (GitHub REST API, local/Docker telemetry, Prometheus, Alibaba Microservices 2021 traces) with strict data provenance.
- **Agentic AI Engineering**: multi-agent collaboration using the **A2A protocol** (A2A Python SDK), tool/data integration using the **MCP protocol** (MCP Python SDK), and stateful orchestration with **LangGraph**.

---

## 2. Finalized Project Scope

1. **Application Service Catalog** — Register and inspect services backed by real GitHub repository metadata (via GitHub REST API) and local metadata stored in SQLite.
2. **Self-Service Deployment Using Reusable Templates** — Render and manage standardized service configurations/deployments from reusable templates (Docker Compose / app manifests) with tracked deployment history in SQLite.
3. **Live Application Health & Operational Monitoring** — Expose real application metrics and health checks, scrape them with Prometheus, and collect local/Docker runtime telemetry where Docker is available.
4. **Multi-Agent Collaboration (A2A Protocol)** — Three specialized agents (**Supervisor**, **Platform**, **Intelligence**) communicating over the actual **A2A Python SDK** protocol using Agent Cards and A2A task/message flows, orchestrated with **LangGraph**.
5. **Tool & Data Integration (MCP Protocol)** — Dedicated **MCP Python SDK** servers exposing typed tools for GitHub metadata, Prometheus/local telemetry, and Alibaba Microservices 2021 workload analytics.
6. **Historical Production Workload Analysis** — Download, ingest, aggregate, and analyze real production microservice traces from the [Alibaba Cluster Trace Microservices v2021](https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2021) dataset using **Pandas** and **NumPy**.

---

## 3. Functional Requirements

### FR-1: Service Catalog
- Store service records in SQLite (name, owner, repo URL, template type, environment, status, timestamps).
- Sync real repository metadata (default branch, stars, open issues, latest commit, primary language, updated timestamp) from the GitHub REST API.
- Handle GitHub unauthenticated rate limits gracefully with caching and clear error states (optional `GITHUB_TOKEN` support).

### FR-2: Self-Service Deployment Templates
- Provide versioned, reusable templates under `templates/` (e.g., FastAPI microservice, worker/batch service, static frontend) with validated parameter schemas.
- Render deployment manifests/configs from user input without executing arbitrary shell code.
- Record deployment requests, rendered config snapshots, status transitions, and logs in SQLite.

### FR-3: Live Monitoring & Health
- Expose backend `/health` and `/metrics` endpoints (Prometheus exposition format).
- Configure Prometheus (`monitoring/`) to scrape NexusOps services and export real operational metrics (request rate, latency histograms, error counts, active jobs/deployments).
- Collect local host/container metrics (and Docker container metrics when Docker Engine is installed and running).

### FR-4: Historical Production Workload Analysis
- Ingest a manageable subset of Alibaba Microservices 2021 trace CSV files into `data/alibaba_2021/` (raw data gitignored).
- Process with Pandas and NumPy to produce real statistical summaries (call-graph fan-in/fan-out, latency/response-time distributions, error/status ratios, CPU/memory utilization trends, hot services/anomalies).
- Cache derived summaries in `data/processed/` or SQLite to stay fast on a single developer machine.

### FR-5: MCP Tool Integration
- Implement real MCP servers using the **MCP Python SDK**:
  - `github_mcp`: fetch real repository details, commits, and issues.
  - `telemetry_mcp`: query live Prometheus metrics, backend health endpoints, and Docker/local telemetry.
  - `analytics_mcp`: query processed Alibaba Microservices 2021 workload statistics.
- Tag every MCP tool response with explicit source metadata and provenance classification.

### FR-6: Multi-Agent Collaboration (LangGraph + A2A)
- Implement three distinct agents:
  - **Supervisor Agent**: coordinates user requests, runs LangGraph routing/planning workflow, delegates to Platform and Intelligence agents via A2A, and synthesizes evidence-backed responses.
  - **Platform Agent**: handles service catalog, GitHub metadata, deployment templates, and self-service deployment requests via MCP tools.
  - **Intelligence Agent**: handles Prometheus live monitoring queries, anomaly inspection, and Alibaba 2021 historical workload analysis via MCP tools.
- Expose and consume actual **A2A Agent Cards** and A2A task/message endpoints via the **A2A Python SDK**.
- Support deterministic / structured tool execution paths to minimize LLM token consumption.

### FR-7: Web Frontend
- Build a React + Vite single-page dashboard covering:
  - Service Catalog
  - Self-Service Deployment Portal
  - Live Monitoring & Health
  - Historical Workload Analysis (Alibaba 2021)
  - Multi-Agent Operations Console (showing agent delegation & MCP tool provenance)
- Visually label every metric/view with its data provenance badge (`live_telemetry`, `historical_production`, or `test_fixture`).

---

## 4. Non-Functional Requirements

- **No Fabricated Operational Data**: Never synthesize fake operational metrics or pass mock outputs off as real telemetry or production traces.
- **Explicit Data Provenance**: Every API response, MCP tool output, and UI view must clearly distinguish:
  - `live_telemetry` — real-time data from GitHub REST API, app `/metrics` & `/health`, local/Docker stats, or Prometheus.
  - `historical_production` — real trace records/aggregates from Alibaba Microservices 2021.
  - `test_fixture` — static sample payloads used strictly for automated tests when external dependencies are unavailable.
- **Single-Developer Feasibility**: Runs locally on a standard Windows workstation with minimal setup and low resource footprint.
- **Free-Tier AI Credit Efficiency**:
  - Use Gemini or Groq free-tier models via configurable provider abstraction.
  - Prefer compact, structured prompts and single-pass tool synthesis.
  - Cache GitHub API responses and Alibaba aggregate queries so repeat requests consume zero extra LLM or API quota.
  - Never call paid APIs automatically or in background polling loops.
- **Security & Hygiene**:
  - Secrets stored only in `.env` (gitignored); provide `.env.example` with placeholders in later phases.
  - Read-only MCP tools by default; deployment mutations strictly validated against templates and logged.
  - No arbitrary command execution from LLM outputs.

---

## 5. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite |
| Backend | Python, FastAPI |
| Database | SQLite |
| Data Processing | Pandas, NumPy |
| Agent Orchestration | LangGraph |
| Agent Communication | A2A Python SDK |
| Tool Integration | MCP Python SDK |
| LLM Provider | Gemini or Groq (free tier, configurable) |
| Monitoring | Prometheus |
| Packaging & CI | Docker Compose, GitHub Actions |
| Optional Final Deployment | AWS EC2 |

---

## 6. Data Sources

| Source | Type | Provenance Tag |
|---|---|---|
| GitHub REST API | External live API | `live_telemetry` |
| Local application health/metrics & Docker stats | Local runtime telemetry | `live_telemetry` |
| Prometheus | Scraped operational metrics | `live_telemetry` |
| [Alibaba Cluster Trace Microservices v2021](https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2021) | Historical production trace dataset | `historical_production` |
| Automated unit/integration test payloads | Static test data (never shown as live) | `test_fixture` |

---

## 7. Explicit Constraints & Non-Goals

- **No** Kubernetes, Helm, or service meshes.
- **No** Terraform or external IaC cloud provisioning stacks.
- **No** Kafka, RabbitMQ, or distributed message brokers.
- **No** external managed databases (SQLite only).
- **No** paid API dependencies or mandatory cloud accounts during core development.
- **No** feature code, dependency installs, or dataset downloads in Phase 0.

---

## 8. Verified Phase 0 Environment

Recorded on `2026-12-28` inside `e:\NexusOps`:

| Tool / Component | Status | Verified Output |
|---|---|---|
| Operating System | Verified | `Microsoft Windows NT 10.0.26300.0` |
| Python | Installed | `Python 3.13.4` (`C:\Python313\python.exe`, `py -0p`) |
| pip | Installed | `pip 26.2.1` |
| Node.js | Installed | `v20.19.2` |
| npm | Installed | `10.8.2` |
| Git | Installed | `git version 2.45.2.windows.1` |
| Docker CLI | **Not Found** | Not on `PATH`; not present at standard Docker Desktop paths |
| Docker Compose | **Not Found** | Not on `PATH` (requires Docker Desktop installation) |
| Workspace state | Empty | No pre-existing files; Git repo not yet initialized |

---

## 9. Mandatory GitHub Version Control Workflow

- **GitHub Account:** `https://github.com/Vyshnavi015/`
- **Repository Name:** `NexusOps`
- **Target Repository:** `https://github.com/Vyshnavi015/NexusOps`
- **Default Branch:** `main`

### Initial Setup (Phase 0)
1. Check whether Git is installed.
2. Check whether the current workspace is already a Git repository.
3. Check existing Git remotes and authentication status.
4. Verify whether the `NexusOps` GitHub repository exists.
5. If it does not exist and authenticated GitHub CLI access is available, create a public repository named `NexusOps`.
6. If authentication or repository creation requires user intervention, report the exact required action and wait.
7. Initialize Git if necessary and configure the correct remote repository (`origin` → `https://github.com/Vyshnavi015/NexusOps.git`, branch `main`).
8. Create an appropriate `.gitignore` before staging any files.

### Per-Phase Mandatory Workflow
After completing each phase:
1. Run the relevant tests and verify actual functionality.
2. Update `PROGRESS.md` with implementation status, test results, modified files, known issues, and remaining work.
3. Update `README.md` and `ARCHITECTURE.md` when relevant.
4. Review Git changes (`git status` / `git diff`) before staging.
5. Ensure no API keys, credentials, access tokens, private keys, sensitive data, or unnecessary generated files are committed.
6. Stage only intended project files.
7. Create a meaningful conventional commit describing the completed phase.
8. Push the commit to the `main` branch of `NexusOps`.
9. Verify that the remote commit matches the local commit.
10. Stop after completing the current phase.

### Repository Protection Rules
- Never commit `.env` files.
- Maintain `.env.example` with placeholder values only.
- Exclude `node_modules`, virtual environments, caches, local databases, logs, and build artifacts.
- Do not commit large raw datasets; store source URLs, acquisition scripts, schema documentation, and checksums instead.
- Commit small dataset samples only when redistribution is permitted by their license.
- Never expose GitHub credentials or API keys.
- Never force-push.
- Never overwrite unrelated existing repository content.
- Never claim a successful push unless it has been verified.
- If tests fail, report the failure rather than marking the phase complete.
- Do not proceed to the next phase automatically.

### Mandatory Phase Completion Report
Each phase report must include:
- Phase number and completion status
- Implemented features
- Created and modified files
- Actual test results
- Known issues and blockers
- Git commit message
- Git commit hash
- GitHub push status
- Remote repository URL
- Next phase requirements
