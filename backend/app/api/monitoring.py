"""Prometheus exposition (/metrics) and JSON monitoring summary endpoints."""

import sqlite3

from fastapi import APIRouter, Depends, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST

from app.core.config import Settings, get_settings
from app.core.database import get_connection
from app.core.metrics import MetricsCollector
from app.core.provenance import (
    AvailabilityStatus,
    CacheStatus,
    Provenance,
    ProvenanceEnvelope,
)
from app.models.monitoring import MonitoringSummary

router = APIRouter(tags=["monitoring"])


def get_metrics_collector(request: Request) -> MetricsCollector:
    """Return the MetricsCollector attached to the FastAPI app state."""
    return request.app.state.metrics


def _check_db_status(settings: Settings) -> str:
    try:
        with get_connection(settings.resolved_db_path) as conn:
            conn.execute("SELECT 1").fetchone()
        return "healthy"
    except sqlite3.Error:
        return "unavailable"


@router.get(
    "/metrics",
    include_in_schema=True,
    summary="Prometheus-compatible operational metrics exposition",
)
def prometheus_metrics(
    collector: MetricsCollector = Depends(get_metrics_collector),
    settings: Settings = Depends(get_settings),
) -> Response:
    db_status = _check_db_status(settings)
    payload = collector.render_prometheus(database_status=db_status)
    return Response(content=payload, media_type=CONTENT_TYPE_LATEST)


@router.get(
    "/api/v1/monitoring/summary",
    response_model=ProvenanceEnvelope[MonitoringSummary],
    summary="Get live NexusOps backend operational telemetry summary",
)
def monitoring_summary(
    collector: MetricsCollector = Depends(get_metrics_collector),
    settings: Settings = Depends(get_settings),
) -> ProvenanceEnvelope[MonitoringSummary]:
    db_status = _check_db_status(settings)
    summary = collector.build_summary(database_status=db_status)
    warnings: list[str] = []
    availability = AvailabilityStatus.AVAILABLE
    if db_status != "healthy":
        availability = AvailabilityStatus.PARTIAL
        warnings.append("SQLite database health check returned unavailable.")
    if not summary.process_metrics.available:
        availability = AvailabilityStatus.PARTIAL
        warnings.append(
            summary.process_metrics.reason or "Process metrics are unavailable."
        )

    return ProvenanceEnvelope(
        source="nexusops_backend_metrics",
        provenance=Provenance.LIVE_TELEMETRY,
        cache_status=CacheStatus.LIVE,
        source_reference="/api/v1/monitoring/summary",
        availability=availability,
        warnings=warnings,
        data=summary,
    )
