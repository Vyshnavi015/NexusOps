"""Pydantic models for historical production workload analytics."""

from typing import Any, Optional

from pydantic import BaseModel, Field


class UnavailableMetric(BaseModel):
    """Explicit representation for metrics not present in the acquired dataset."""

    metric: str
    status: str = "unavailable"
    reason: str


class DistributionStats(BaseModel):
    """Deterministic summary statistics for a numeric series."""

    count: int
    missing_count: int
    unit: str
    mean: Optional[float] = None
    median: Optional[float] = None
    std: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    p50: Optional[float] = None
    p90: Optional[float] = None
    p95: Optional[float] = None
    p99: Optional[float] = None


class TimeTrendPoint(BaseModel):
    """Aggregated resource utilization at a relative trace timestamp."""

    timestamp_ms: int
    elapsed_minutes: float
    sample_count: int
    unique_services: int
    cpu_mean: Optional[float] = None
    cpu_p95: Optional[float] = None
    memory_mean: Optional[float] = None
    memory_p95: Optional[float] = None


class DatasetManifest(BaseModel):
    """Metadata and provenance manifest for the acquired Alibaba 2021 subset."""

    dataset_name: str
    dataset_version: str
    official_source_url: str
    download_url: str
    acquisition_timestamp: str
    original_file_name: str
    extracted_csv_file: str
    compressed_bytes_downloaded: int
    extracted_bytes: int
    sha256_checksum: str
    original_record_count_note: str
    acquired_record_count: int
    processed_record_count: int
    duplicate_rows_removed: int
    invalid_rows_flagged: int
    columns: list[str]
    measurement_units: dict[str, str]
    collection_period: str
    sampling_method: str
    sampling_limitations: str
    missing_value_counts: dict[str, int]
    license_info: str
    citation: str
    provenance: str = "historical_production"


class AnalyticsSummary(BaseModel):
    """Fleet-level deterministic summary over the processed trace subset."""

    record_count: int
    unique_services: int
    unique_instances: int
    unique_nodes: int
    timestamp_range_ms: Optional[dict[str, int]] = None
    elapsed_minutes_span: Optional[float] = None
    measurement_units: dict[str, str]
    cpu_utilization: DistributionStats
    memory_utilization: DistributionStats
    utilization_trend: list[TimeTrendPoint]
    unsupported_metrics: list[UnavailableMetric]
    findings_counts: dict[str, int]


class ServiceUtilizationSummary(BaseModel):
    """Aggregated resource profile for a single microservice (msname)."""

    service_id: str
    sample_count: int
    unique_instances: int
    unique_nodes: int
    first_timestamp_ms: Optional[int] = None
    last_timestamp_ms: Optional[int] = None
    cpu_utilization: DistributionStats
    memory_utilization: DistributionStats
    unsupported_metrics: list[UnavailableMetric]


class ServiceAnalyticsList(BaseModel):
    """Paginated list of service-level utilization summaries."""

    services: list[ServiceUtilizationSummary]
    total_services: int
    page: int
    page_size: int
    total_pages: int
    sort_by: str
    order: str


class ServiceAnalyticsDetail(BaseModel):
    """Detailed utilization profile and per-timestamp trend for one service."""

    service: ServiceUtilizationSummary
    utilization_trend: list[TimeTrendPoint]
    findings: list["PerformanceFinding"]


class PerformanceFinding(BaseModel):
    """Ranked heuristic finding grounded in measured dataset statistics."""

    rank: int
    service_id: str
    category: str
    severity: str
    score: float
    measured_fact: str
    heuristic_observation: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class FindingsPayload(BaseModel):
    """Ranked findings together with the thresholds used to produce them."""

    thresholds_used: dict[str, float | int]
    findings: list[PerformanceFinding]
    total_findings: int
    note: str
