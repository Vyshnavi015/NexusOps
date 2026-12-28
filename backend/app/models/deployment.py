"""Pydantic schemas for Phase 7 golden-path self-service deployment templates."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

TemplateId = Literal["python-fastapi", "nodejs-app", "react-static"]


class TemplateDescriptor(BaseModel):
    """Metadata describing one reusable golden-path template."""

    id: TemplateId
    name: str
    description: str
    default_port: int
    health_path: str
    artifacts: list[str]


class DeploymentRequestInput(BaseModel):
    """Validated user parameters for generating deployment configuration artifacts."""

    template_id: TemplateId
    service_name: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$")
    environment: Literal["development", "staging", "production"] = "development"
    port: int = Field(..., ge=1024, le=65535)
    health_path: str = Field(default="/health", min_length=1, max_length=120, pattern=r"^/[A-Za-z0-9/_-]*$")
    replicas: int = Field(default=1, ge=1, le=10)


class DeploymentArtifactBundle(BaseModel):
    """Generated configuration files (no shell execution performed)."""

    dockerfile: str
    docker_compose: str
    github_actions_ci: str


class DeploymentRecord(BaseModel):
    """SQLite-persisted deployment request and approval audit record."""

    id: str
    template_id: str
    service_name: str
    environment: str
    port: int
    health_path: str
    replicas: int
    status: str
    approved: bool
    approved_at: Optional[str] = None
    execution_note: str
    created_at: str
    updated_at: str
    artifacts: DeploymentArtifactBundle


class DeploymentPlanPreview(BaseModel):
    """Dry-run preview before creating/approving a deployment request."""

    request: DeploymentRequestInput
    steps: list[str]
    artifacts: DeploymentArtifactBundle
    execution_note: str
