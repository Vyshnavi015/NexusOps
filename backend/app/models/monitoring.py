"""Pydantic schemas for live NexusOps backend monitoring."""

from typing import Optional

from pydantic import BaseModel, Field


class LatencySummary(BaseModel):
    """Cumulative request duration statistics across instrumented HTTP routes."""

    observation_count: int
    total_duration_seconds: float
    mean_duration_ms: Optional[float] = None
    max_duration_ms: Optional[float] = None
    unit: str = "milliseconds"
    window_type: str = "cumulative_since_process_start"


class TrafficBreakdown(BaseModel):
    """Cumulative HTTP traffic counters separated into business vs monitoring."""

    total_requests: int
    error_requests_4xx: int
    error_requests_5xx: int
    status_class_counts: dict[str, int]
    latency: LatencySummary
    window_type: str = "cumulative_since_process_start"


class RouteMetric(BaseModel):
    """Low-cardinality route-level cumulative request metrics."""

    method: str
    route: str
    status_class: str
    count: int


class ProcessMetrics(BaseModel):
    """Instantaneous backend process resource metrics (via psutil when available)."""

    available: bool
    status: str
    cpu_percent: Optional[float] = None
    memory_rss_bytes: Optional[int] = None
    memory_rss_mb: Optional[float] = None
    memory_percent: Optional[float] = None
    thread_count: Optional[int] = None
    reason: Optional[str] = None
    window_type: str = "instantaneous"


class MonitoringSummary(BaseModel):
    """JSON operational telemetry summary for the Live Monitoring dashboard."""

    uptime_seconds: float
    started_at: str
    database_status: str
    business_traffic: TrafficBreakdown
    monitoring_traffic: TrafficBreakdown
    route_counts: list[RouteMetric] = Field(default_factory=list)
    process_metrics: ProcessMetrics
    metric_semantics: dict[str, str]
    prometheus_endpoint: str = "/metrics"
