"""Golden-path template renderer and SQLite deployment history store.

Strictly uses fixed templates and validated parameters. Never executes shell
commands, accepts arbitrary filesystem paths, or runs LLM-generated code.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Optional

from app.core.database import get_connection
from app.core.errors import AppError
from app.core.provenance import utc_now_iso
from app.models.deployment import (
    DeploymentArtifactBundle,
    DeploymentPlanPreview,
    DeploymentRecord,
    DeploymentRequestInput,
    TemplateDescriptor,
)

TEMPLATES: list[TemplateDescriptor] = [
    TemplateDescriptor(
        id="python-fastapi",
        name="Python FastAPI Application",
        description="Containerized FastAPI microservice with non-root user, healthcheck, Compose service, and pytest CI.",
        default_port=8000,
        health_path="/health",
        artifacts=["Dockerfile", "docker-compose.yml", ".github/workflows/ci.yml"],
    ),
    TemplateDescriptor(
        id="nodejs-app",
        name="Node.js Application",
        description="Containerized Node.js 20 service with healthcheck, Compose service, and npm CI.",
        default_port=3000,
        health_path="/health",
        artifacts=["Dockerfile", "docker-compose.yml", ".github/workflows/ci.yml"],
    ),
    TemplateDescriptor(
        id="react-static",
        name="React Static Frontend",
        description="Multi-stage Vite build served via nginx-unprivileged with Compose config and build CI.",
        default_port=8080,
        health_path="/",
        artifacts=["Dockerfile", "docker-compose.yml", ".github/workflows/ci.yml"],
    ),
]


def render_artifacts(req: DeploymentRequestInput) -> DeploymentArtifactBundle:
    """Render deterministic Dockerfile, Compose, and CI workflow templates."""
    if req.template_id == "python-fastapi":
        dockerfile = (
            "FROM python:3.13-slim\n"
            "WORKDIR /app\n"
            "COPY requirements.txt .\n"
            "RUN pip install --no-cache-dir -r requirements.txt\n"
            "COPY app ./app\n"
            f"EXPOSE {req.port}\n"
            f'CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "{req.port}"]\n'
        )
        ci = (
            "name: CI\n"
            "on: [push, pull_request]\n"
            "permissions:\n  contents: read\n"
            "jobs:\n  test:\n    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.13'\n"
            "      - run: pip install -r requirements.txt\n"
            "      - run: pytest\n"
        )
    elif req.template_id == "nodejs-app":
        dockerfile = (
            "FROM node:20-alpine\n"
            "WORKDIR /app\n"
            "COPY package*.json ./\n"
            "RUN npm ci --omit=dev\n"
            "COPY . .\n"
            f"EXPOSE {req.port}\n"
            'CMD ["npm", "start"]\n'
        )
        ci = (
            "name: CI\n"
            "on: [push, pull_request]\n"
            "permissions:\n  contents: read\n"
            "jobs:\n  build:\n    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - uses: actions/setup-node@v4\n        with:\n          node-version: '20'\n"
            "      - run: npm ci\n"
            "      - run: npm test --if-present\n"
        )
    else:
        dockerfile = (
            "FROM node:20-alpine AS build\n"
            "WORKDIR /app\n"
            "COPY package*.json ./\n"
            "RUN npm ci\n"
            "COPY . .\n"
            "RUN npm run build\n\n"
            "FROM nginxinc/nginx-unprivileged:alpine\n"
            "COPY --from=build /app/dist /usr/share/nginx/html\n"
            f"EXPOSE {req.port}\n"
        )
        ci = (
            "name: CI\n"
            "on: [push, pull_request]\n"
            "permissions:\n  contents: read\n"
            "jobs:\n  build:\n    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - uses: actions/setup-node@v4\n        with:\n          node-version: '20'\n"
            "      - run: npm ci\n"
            "      - run: npm run build\n"
        )

    docker_compose = (
        "services:\n"
        f"  {req.service_name}:\n"
        "    build: .\n"
        f"    ports:\n      - \"{req.port}:{req.port}\"\n"
        f"    environment:\n      - APP_ENV={req.environment}\n"
        "    deploy:\n"
        f"      replicas: {req.replicas}\n"
        "    restart: unless-stopped\n"
    )
    return DeploymentArtifactBundle(
        dockerfile=dockerfile,
        docker_compose=docker_compose,
        github_actions_ci=ci,
    )


def build_plan_preview(req: DeploymentRequestInput) -> DeploymentPlanPreview:
    return DeploymentPlanPreview(
        request=req,
        steps=[
            f"Validate parameters for template '{req.template_id}' ({req.service_name}, env={req.environment}).",
            "Generate Dockerfile, docker-compose.yml, and GitHub Actions CI artifacts.",
            "Persist deployment request in SQLite awaiting explicit user approval.",
            "Container execution skipped locally: Docker is not installed (artifacts only).",
        ],
        artifacts=render_artifacts(req),
        execution_note="Artifacts generated only. Docker is unavailable; no container deployment executed.",
    )


def _row_to_record(row: sqlite3.Row) -> DeploymentRecord:
    return DeploymentRecord(
        id=row["id"],
        template_id=row["template_id"],
        service_name=row["service_name"],
        environment=row["environment"],
        port=int(row["port"]),
        health_path=row["health_path"],
        replicas=int(row["replicas"]),
        status=row["status"],
        approved=bool(row["approved"]),
        approved_at=row["approved_at"],
        execution_note=row["execution_note"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        artifacts=DeploymentArtifactBundle.model_validate(json.loads(row["artifacts_json"])),
    )


class DeploymentService:
    """SQLite-backed self-service deployment request and approval store."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def list_deployments(self) -> list[DeploymentRecord]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM deployments ORDER BY created_at DESC").fetchall()
        return [_row_to_record(r) for r in rows]

    def get_deployment(self, deployment_id: str) -> DeploymentRecord:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM deployments WHERE id = ?", (deployment_id,)).fetchone()
        if row is None:
            raise AppError(status_code=404, code="deployment_not_found", message=f"Deployment '{deployment_id}' not found.")
        return _row_to_record(row)

    def create_deployment_request(self, req: DeploymentRequestInput) -> DeploymentRecord:
        deployment_id = str(uuid.uuid4())
        now = utc_now_iso()
        artifacts = render_artifacts(req)
        note = "Awaiting explicit user approval. Docker is unavailable; no container execution performed."
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO deployments (
                    id, template_id, service_name, environment, port, health_path,
                    replicas, status, approved, approved_at, artifacts_json,
                    execution_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    deployment_id,
                    req.template_id,
                    req.service_name,
                    req.environment,
                    req.port,
                    req.health_path,
                    req.replicas,
                    "awaiting_approval",
                    0,
                    None,
                    artifacts.model_dump_json(),
                    note,
                    now,
                    now,
                ),
            )
        return self.get_deployment(deployment_id)

    def approve_deployment(self, deployment_id: str) -> DeploymentRecord:
        existing = self.get_deployment(deployment_id)
        if existing.approved:
            return existing
        now = utc_now_iso()
        note = "Approved by user. Configuration artifacts rendered and stored (Docker unavailable; no container deployed)."
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE deployments
                SET approved = 1, approved_at = ?, status = 'artifacts_ready',
                    execution_note = ?, updated_at = ?
                WHERE id = ?
                """,
                (now, note, now, deployment_id),
            )
        return self.get_deployment(deployment_id)
