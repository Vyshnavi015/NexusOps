"""REST API endpoints for Alibaba Microservices 2021 historical analytics."""

from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, Query

from app.analytics.acquire_alibaba_2021 import OFFICIAL_REPO_URL
from app.analytics.engine import (
    AnalyticsThresholds,
    build_summary,
    compute_findings,
    get_service_analytics_detail,
    list_service_analytics,
    load_manifest,
    load_processed_dataframe,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.provenance import (
    AvailabilityStatus,
    CacheStatus,
    Provenance,
    ProvenanceEnvelope,
)
from app.models.analytics import (
    AnalyticsSummary,
    DatasetManifest,
    FindingsPayload,
    ServiceAnalyticsDetail,
    ServiceAnalyticsList,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])

_SOURCE_NAME = "alibaba_cluster_trace_microservices_v2021"


def get_dataset_manifest(settings: Settings = Depends(get_settings)) -> DatasetManifest:
    """Load dataset manifest or raise explicit 404 if not yet acquired."""
    manifest_path = settings.resolved_alibaba_raw_dir / "manifest.json"
    manifest = load_manifest(manifest_path)
    if manifest is None:
        raise AppError(
            status_code=404,
            code="dataset_not_acquired",
            message=(
                "Alibaba Microservices 2021 subset has not been acquired yet. "
                "Run backend/app/analytics/acquire_alibaba_2021.py first."
            ),
        )
    return manifest


def get_processed_df(settings: Settings = Depends(get_settings)) -> pd.DataFrame:
    """Load processed Alibaba dataset CSV or raise explicit 404."""
    csv_path = settings.resolved_alibaba_processed_dir / "msresource_0_processed.csv"
    if not csv_path.exists():
        raise AppError(
            status_code=404,
            code="dataset_not_processed",
            message=(
                "Processed Alibaba Microservices 2021 dataset not found. "
                "Run backend/app/analytics/acquire_alibaba_2021.py first."
            ),
        )
    return load_processed_dataframe(csv_path)


@router.get(
    "/dataset",
    response_model=ProvenanceEnvelope[DatasetManifest],
    summary="Get Alibaba Microservices 2021 dataset manifest and provenance",
)
def get_dataset_info(
    manifest: DatasetManifest = Depends(get_dataset_manifest),
) -> ProvenanceEnvelope[DatasetManifest]:
    return ProvenanceEnvelope(
        source=_SOURCE_NAME,
        provenance=Provenance(manifest.provenance),
        collected_at=manifest.acquisition_timestamp,
        cache_status=CacheStatus.HIT,
        source_reference=manifest.official_source_url,
        availability=AvailabilityStatus.AVAILABLE,
        warnings=[manifest.sampling_limitations],
        data=manifest,
    )


@router.get(
    "/summary",
    response_model=ProvenanceEnvelope[AnalyticsSummary],
    summary="Get deterministic fleet-level workload summary",
)
def get_analytics_summary(
    df: pd.DataFrame = Depends(get_processed_df),
    settings: Settings = Depends(get_settings),
) -> ProvenanceEnvelope[AnalyticsSummary]:
    manifest = load_manifest(settings.resolved_alibaba_raw_dir / "manifest.json")
    summary = build_summary(df)
    warnings = [manifest.sampling_limitations] if manifest else []
    provenance = (
        Provenance(manifest.provenance) if manifest else Provenance.HISTORICAL_PRODUCTION
    )
    return ProvenanceEnvelope(
        source=_SOURCE_NAME,
        provenance=provenance,
        collected_at=(
            manifest.acquisition_timestamp
            if manifest
            else ProvenanceEnvelope(
                source=_SOURCE_NAME, provenance=provenance, data={}
            ).collected_at
        ),
        cache_status=CacheStatus.HIT,
        source_reference=manifest.official_source_url if manifest else OFFICIAL_REPO_URL,
        availability=AvailabilityStatus.AVAILABLE if not df.empty else AvailabilityStatus.UNAVAILABLE,
        warnings=warnings,
        data=summary,
    )


@router.get(
    "/services",
    response_model=ProvenanceEnvelope[ServiceAnalyticsList],
    summary="List paginated microservice resource analytics (keyed by msname)",
)
def list_services_analytics(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort_by: Literal[
        "service_id", "sample_count", "cpu_mean", "cpu_p95", "memory_mean", "memory_p95"
    ] = Query(default="cpu_p95"),
    order: Literal["asc", "desc"] = Query(default="desc"),
    df: pd.DataFrame = Depends(get_processed_df),
    settings: Settings = Depends(get_settings),
) -> ProvenanceEnvelope[ServiceAnalyticsList]:
    manifest = load_manifest(settings.resolved_alibaba_raw_dir / "manifest.json")
    payload = list_service_analytics(
        df,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        order=order,
    )
    provenance = (
        Provenance(manifest.provenance) if manifest else Provenance.HISTORICAL_PRODUCTION
    )
    return ProvenanceEnvelope(
        source=_SOURCE_NAME,
        provenance=provenance,
        cache_status=CacheStatus.HIT,
        source_reference=manifest.official_source_url if manifest else OFFICIAL_REPO_URL,
        availability=AvailabilityStatus.AVAILABLE if not df.empty else AvailabilityStatus.UNAVAILABLE,
        warnings=[manifest.sampling_limitations] if manifest else [],
        data=payload,
    )


@router.get(
    "/services/{service_id}",
    response_model=ProvenanceEnvelope[ServiceAnalyticsDetail],
    summary="Get utilization stats, trend, and findings for one microservice (msname)",
)
def get_service_analytics(
    service_id: str,
    df: pd.DataFrame = Depends(get_processed_df),
    settings: Settings = Depends(get_settings),
) -> ProvenanceEnvelope[ServiceAnalyticsDetail]:
    detail = get_service_analytics_detail(df, service_id=service_id)
    if detail is None:
        raise AppError(
            status_code=404,
            code="analytics_service_not_found",
            message=f"Microservice '{service_id}' was not found in the processed dataset.",
        )
    manifest = load_manifest(settings.resolved_alibaba_raw_dir / "manifest.json")
    provenance = (
        Provenance(manifest.provenance) if manifest else Provenance.HISTORICAL_PRODUCTION
    )
    return ProvenanceEnvelope(
        source=_SOURCE_NAME,
        provenance=provenance,
        cache_status=CacheStatus.HIT,
        source_reference=manifest.official_source_url if manifest else OFFICIAL_REPO_URL,
        availability=AvailabilityStatus.AVAILABLE,
        warnings=[manifest.sampling_limitations] if manifest else [],
        data=detail,
    )


@router.get(
    "/findings",
    response_model=ProvenanceEnvelope[FindingsPayload],
    summary="Get ranked heuristic workload findings backed by measured statistics",
)
def get_analytics_findings(
    high_cpu_p95: float = Query(default=0.70, ge=0.0, le=5.0),
    high_memory_p95: float = Query(default=0.85, ge=0.0, le=5.0),
    low_cpu_mean: float = Query(default=0.05, ge=0.0, le=1.0),
    low_memory_mean: float = Query(default=0.15, ge=0.0, le=1.0),
    anomaly_z_score: float = Query(default=3.0, gt=0.0, le=10.0),
    min_samples: int = Query(default=5, ge=1, le=1000),
    limit: int = Query(default=50, ge=1, le=500),
    df: pd.DataFrame = Depends(get_processed_df),
    settings: Settings = Depends(get_settings),
) -> ProvenanceEnvelope[FindingsPayload]:
    thresholds = AnalyticsThresholds(
        high_cpu_p95=high_cpu_p95,
        high_memory_p95=high_memory_p95,
        low_cpu_mean=low_cpu_mean,
        low_memory_mean=low_memory_mean,
        anomaly_z_score=anomaly_z_score,
        min_samples_for_findings=min_samples,
    )
    payload = compute_findings(df, thresholds=thresholds, limit=limit)
    manifest = load_manifest(settings.resolved_alibaba_raw_dir / "manifest.json")
    provenance = (
        Provenance(manifest.provenance) if manifest else Provenance.HISTORICAL_PRODUCTION
    )
    return ProvenanceEnvelope(
        source=_SOURCE_NAME,
        provenance=provenance,
        cache_status=CacheStatus.HIT,
        source_reference=manifest.official_source_url if manifest else OFFICIAL_REPO_URL,
        availability=AvailabilityStatus.AVAILABLE if not df.empty else AvailabilityStatus.UNAVAILABLE,
        warnings=[manifest.sampling_limitations] if manifest else [],
        data=payload,
    )
