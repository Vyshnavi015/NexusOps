"""Backend health check endpoint."""

import sqlite3

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.database import get_connection
from app.core.provenance import (
    AvailabilityStatus,
    CacheStatus,
    Provenance,
    ProvenanceEnvelope,
)
from app.models.service import HealthPayload

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=ProvenanceEnvelope[HealthPayload],
    summary="Check NexusOps backend and SQLite health",
)
def health_check(
    settings: Settings = Depends(get_settings),
) -> ProvenanceEnvelope[HealthPayload]:
    """Return actual runtime health for the API and SQLite database."""
    db_status = "healthy"
    warnings: list[str] = []
    availability = AvailabilityStatus.AVAILABLE
    try:
        with get_connection(settings.resolved_db_path) as conn:
            conn.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        db_status = "unavailable"
        availability = AvailabilityStatus.PARTIAL
        warnings.append(f"SQLite health check failed: {exc}")

    overall = "ok" if db_status == "healthy" else "degraded"
    return ProvenanceEnvelope(
        source="nexusops_backend",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference="/health",
        availability=availability,
        warnings=warnings,
        data=HealthPayload(
            status=overall,
            app_name=settings.app_name,
            app_version=settings.app_version,
            environment=settings.app_env,
            database_status=db_status,
            database_path=settings.sqlite_db_path,
            github_token_configured=bool(
                settings.github_token and settings.github_token.strip()
            ),
        ),
    )
