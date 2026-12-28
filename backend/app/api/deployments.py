"""Phase 7 REST API endpoints for golden-path templates and deployment requests."""

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.core.provenance import (
    AvailabilityStatus,
    CacheStatus,
    Provenance,
    ProvenanceEnvelope,
)
from app.models.deployment import (
    DeploymentPlanPreview,
    DeploymentRecord,
    DeploymentRequestInput,
    TemplateDescriptor,
)
from app.services.deployment_templates import (
    TEMPLATES,
    DeploymentService,
    build_plan_preview,
)

router = APIRouter(tags=["deployments"])


def get_deployment_service(settings: Settings = Depends(get_settings)) -> DeploymentService:
    return DeploymentService(db_path=settings.resolved_db_path)


@router.get("/templates", response_model=ProvenanceEnvelope[list[TemplateDescriptor]])
def list_templates() -> ProvenanceEnvelope[list[TemplateDescriptor]]:
    return ProvenanceEnvelope(
        source="nexusops_template_catalog",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.NONE,
        source_reference="/api/v1/templates",
        availability=AvailabilityStatus.AVAILABLE,
        data=TEMPLATES,
    )


@router.post("/deployments/preview", response_model=ProvenanceEnvelope[DeploymentPlanPreview])
def preview_deployment(
    payload: DeploymentRequestInput,
) -> ProvenanceEnvelope[DeploymentPlanPreview]:
    return ProvenanceEnvelope(
        source="nexusops_template_renderer",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.NONE,
        source_reference="/api/v1/deployments/preview",
        availability=AvailabilityStatus.AVAILABLE,
        warnings=["Docker is unavailable locally; preview generates validated configuration artifacts only."],
        data=build_plan_preview(payload),
    )


@router.get("/deployments", response_model=ProvenanceEnvelope[list[DeploymentRecord]])
def list_deployments(
    svc: DeploymentService = Depends(get_deployment_service),
) -> ProvenanceEnvelope[list[DeploymentRecord]]:
    return ProvenanceEnvelope(
        source="sqlite_deployments",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference="/api/v1/deployments",
        availability=AvailabilityStatus.AVAILABLE,
        data=svc.list_deployments(),
    )


@router.post(
    "/deployments",
    response_model=ProvenanceEnvelope[DeploymentRecord],
    status_code=status.HTTP_201_CREATED,
)
def create_deployment(
    payload: DeploymentRequestInput,
    svc: DeploymentService = Depends(get_deployment_service),
) -> ProvenanceEnvelope[DeploymentRecord]:
    record = svc.create_deployment_request(payload)
    return ProvenanceEnvelope(
        source="sqlite_deployments",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference="/api/v1/deployments",
        availability=AvailabilityStatus.AVAILABLE,
        warnings=["Explicit user approval is required before finalizing artifacts."],
        data=record,
    )


@router.post(
    "/deployments/{deployment_id}/approve",
    response_model=ProvenanceEnvelope[DeploymentRecord],
)
def approve_deployment(
    deployment_id: str,
    svc: DeploymentService = Depends(get_deployment_service),
) -> ProvenanceEnvelope[DeploymentRecord]:
    record = svc.approve_deployment(deployment_id)
    return ProvenanceEnvelope(
        source="sqlite_deployments",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference=f"/api/v1/deployments/{deployment_id}/approve",
        availability=AvailabilityStatus.AVAILABLE,
        warnings=["Artifacts approved and stored. Docker is unavailable; no container deployed."],
        data=record,
    )
