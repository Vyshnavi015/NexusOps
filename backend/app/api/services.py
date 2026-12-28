"""REST API endpoints for the Service Catalog and GitHub sync."""

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings, get_settings
from app.core.provenance import (
    AvailabilityStatus,
    CacheStatus,
    Provenance,
    ProvenanceEnvelope,
)
from app.models.service import (
    ServiceCreate,
    ServiceListPayload,
    ServiceRecord,
    ServiceSyncResult,
    ServiceUpdate,
)
from app.services.github_client import GitHubClient
from app.services.service_catalog import ServiceCatalogService

router = APIRouter(prefix="/services", tags=["services"])


def get_github_client(settings: Settings = Depends(get_settings)) -> GitHubClient:
    """Provide a GitHub REST API client configured from environment settings."""
    return GitHubClient(
        api_base_url=settings.github_api_base_url,
        timeout_seconds=settings.github_timeout_seconds,
        token=settings.github_token,
    )


def get_catalog_service(
    settings: Settings = Depends(get_settings),
    github_client: GitHubClient = Depends(get_github_client),
) -> ServiceCatalogService:
    """Provide the SQLite-backed service catalog manager."""
    return ServiceCatalogService(
        db_path=settings.resolved_db_path,
        github_client=github_client,
        cache_ttl_seconds=settings.github_cache_ttl_seconds,
    )


def _service_provenance(service: ServiceRecord) -> tuple[str, Provenance, AvailabilityStatus, list[str]]:
    warnings: list[str] = []
    if service.metadata_status == "available" and service.metadata_provenance:
        return (
            service.metadata_source or "github_rest_api",
            service.metadata_provenance,
            AvailabilityStatus.AVAILABLE,
            warnings,
        )
    if service.metadata_status == "unavailable" and service.metadata_error:
        warnings.append(service.metadata_error)
        availability = (
            AvailabilityStatus.PARTIAL
            if service.repository_metadata is not None
            else AvailabilityStatus.UNAVAILABLE
        )
        return (
            "sqlite_catalog",
            Provenance.LIVE_TELEMETRY,
            availability,
            warnings,
        )
    return (
        "sqlite_catalog",
        Provenance.LIVE_TELEMETRY,
        AvailabilityStatus.AVAILABLE,
        warnings,
    )


@router.get(
    "",
    response_model=ProvenanceEnvelope[ServiceListPayload],
    summary="List registered services",
)
def list_services(
    catalog: ServiceCatalogService = Depends(get_catalog_service),
) -> ProvenanceEnvelope[ServiceListPayload]:
    """List all services persisted in the SQLite catalog."""
    services = catalog.list_services()
    return ProvenanceEnvelope(
        source="sqlite_catalog",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference="/api/v1/services",
        availability=AvailabilityStatus.AVAILABLE,
        data=ServiceListPayload(services=services, count=len(services)),
    )


@router.post(
    "",
    response_model=ProvenanceEnvelope[ServiceRecord],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new service and sync GitHub metadata",
)
async def create_service(
    payload: ServiceCreate,
    catalog: ServiceCatalogService = Depends(get_catalog_service),
) -> ProvenanceEnvelope[ServiceRecord]:
    """Validate GitHub URL, persist service, and attempt initial metadata sync."""
    (
        service,
        cache_status,
        availability,
        warnings,
        source,
        provenance,
        collected_at,
    ) = await catalog.create_service(payload)
    return ProvenanceEnvelope(
        source=source,
        provenance=provenance,
        collected_at=collected_at,
        cache_status=cache_status,
        source_reference=service.github_repo_url,
        availability=availability,
        warnings=warnings,
        data=service,
    )


@router.get(
    "/{service_id}",
    response_model=ProvenanceEnvelope[ServiceRecord],
    summary="Get a registered service by ID",
)
def get_service(
    service_id: str,
    catalog: ServiceCatalogService = Depends(get_catalog_service),
) -> ProvenanceEnvelope[ServiceRecord]:
    """Return a single registered service and its last synced metadata."""
    service = catalog.get_service(service_id)
    source, provenance, availability, warnings = _service_provenance(service)
    return ProvenanceEnvelope(
        source=source,
        provenance=provenance,
        collected_at=service.last_synced_at or service.updated_at,
        cache_status=CacheStatus.HIT if service.last_synced_at else CacheStatus.NONE,
        source_reference=service.github_repo_url,
        availability=availability,
        warnings=warnings,
        data=service,
    )


@router.patch(
    "/{service_id}",
    response_model=ProvenanceEnvelope[ServiceRecord],
    summary="Update a registered service",
)
def update_service(
    service_id: str,
    payload: ServiceUpdate,
    catalog: ServiceCatalogService = Depends(get_catalog_service),
) -> ProvenanceEnvelope[ServiceRecord]:
    """Partially update service metadata."""
    service = catalog.update_service(service_id, payload)
    return ProvenanceEnvelope(
        source="sqlite_catalog",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference=f"/api/v1/services/{service_id}",
        availability=AvailabilityStatus.AVAILABLE,
        data=service,
    )


@router.delete(
    "/{service_id}",
    response_model=ProvenanceEnvelope[ServiceRecord],
    summary="Delete a registered service",
)
def delete_service(
    service_id: str,
    catalog: ServiceCatalogService = Depends(get_catalog_service),
) -> ProvenanceEnvelope[ServiceRecord]:
    """Remove a registered service from the SQLite catalog."""
    deleted = catalog.delete_service(service_id)
    return ProvenanceEnvelope(
        source="sqlite_catalog",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference=f"/api/v1/services/{service_id}",
        availability=AvailabilityStatus.AVAILABLE,
        data=deleted,
    )


@router.post(
    "/{service_id}/sync",
    response_model=ProvenanceEnvelope[ServiceSyncResult],
    summary="Synchronize service metadata with the GitHub REST API",
)
async def sync_service(
    service_id: str,
    force: bool = Query(default=False, description="Bypass TTL cache and query GitHub live."),
    catalog: ServiceCatalogService = Depends(get_catalog_service),
) -> ProvenanceEnvelope[ServiceSyncResult]:
    """Sync repository metadata using cache unless ``force=true``."""
    (
        result,
        warnings,
        source,
        provenance,
        collected_at,
        source_ref,
    ) = await catalog.sync_service(service_id=service_id, force=force)
    return ProvenanceEnvelope(
        source=source,
        provenance=provenance,
        collected_at=collected_at,
        cache_status=result.cache_status,
        source_reference=source_ref,
        availability=result.availability,
        warnings=warnings,
        data=result,
    )
