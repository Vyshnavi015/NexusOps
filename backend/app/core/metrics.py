"""Lightweight Prometheus instrumentation and live telemetry tracker.

Design notes:
- Uses bounded, low-cardinality labels only: ``method``, ``route`` (template
  path such as ``/api/v1/services/{service_id}`` or ``unmatched``), and
  ``status_class`` (``2xx``, ``4xx``, ``5xx``, etc.). Never records raw URLs,
  query strings, request bodies, or credentials as metric labels.
- Separates monitoring/polling endpoints (``/metrics``, ``/api/v1/monitoring/summary``)
  from business traffic so dashboard polling does not skew API request counts.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from fastapi import Request, Response
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.routing import Match

from app.models.monitoring import (
    LatencySummary,
    MonitoringSummary,
    ProcessMetrics,
    RouteMetric,
    TrafficBreakdown,
)

MONITORING_PATHS = frozenset({"/metrics", "/api/v1/monitoring/summary"})

METRIC_SEMANTICS = {
    "request_counts": "cumulative counter since backend process start",
    "error_counts": "cumulative counter since backend process start",
    "latency": "cumulative histogram / mean / max since backend process start",
    "uptime_seconds": "instantaneous elapsed seconds since backend process start",
    "process_cpu_percent": "instantaneous non-blocking CPU % reported by psutil",
    "process_memory_rss": "instantaneous resident set size (RSS) reported by psutil",
    "database_status": "instantaneous SQLite SELECT 1 check at scrape/request time",
}


def _status_class(status_code: int) -> str:
    return f"{status_code // 100}xx"


def _resolve_route_label(request: Request) -> str:
    """Resolve matched FastAPI route template to avoid high-cardinality labels."""
    app = request.scope.get("app")
    if app is not None and hasattr(app, "router"):
        for candidate in app.router.routes:
            match, _ = candidate.matches(request.scope)
            if match == Match.FULL and getattr(candidate, "path", None):
                return str(candidate.path)
    route = request.scope.get("route")
    if route is not None and getattr(route, "path", None):
        return str(route.path)
    return "unmatched"


class _TrafficBucket:
    """Thread-safe in-memory snapshot backing /api/v1/monitoring/summary."""

    def __init__(self) -> None:
        self.total_requests = 0
        self.error_4xx = 0
        self.error_5xx = 0
        self.status_classes: dict[str, int] = {}
        self.total_duration = 0.0
        self.max_duration = 0.0
        self.route_counts: dict[tuple[str, str, str], int] = {}

    def record(self, method: str, route: str, status_code: int, duration: float) -> None:
        sc = _status_class(status_code)
        self.total_requests += 1
        if 400 <= status_code < 500:
            self.error_4xx += 1
        elif 500 <= status_code < 600:
            self.error_5xx += 1
        self.status_classes[sc] = self.status_classes.get(sc, 0) + 1
        self.total_duration += duration
        if duration > self.max_duration:
            self.max_duration = duration
        key = (method, route, sc)
        self.route_counts[key] = self.route_counts.get(key, 0) + 1

    def to_breakdown(self) -> TrafficBreakdown:
        mean_ms = (
            round((self.total_duration / self.total_requests) * 1000.0, 3)
            if self.total_requests > 0
            else None
        )
        max_ms = (
            round(self.max_duration * 1000.0, 3)
            if self.total_requests > 0
            else None
        )
        return TrafficBreakdown(
            total_requests=self.total_requests,
            error_requests_4xx=self.error_4xx,
            error_requests_5xx=self.error_5xx,
            status_class_counts=dict(sorted(self.status_classes.items())),
            latency=LatencySummary(
                observation_count=self.total_requests,
                total_duration_seconds=round(self.total_duration, 6),
                mean_duration_ms=mean_ms,
                max_duration_ms=max_ms,
            ),
        )


class MetricsCollector:
    """Owns Prometheus metrics and JSON telemetry state for the backend."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started_at_monotonic = time.monotonic()
        self.started_at_iso = datetime.now(timezone.utc).isoformat()
        self.registry = CollectorRegistry(auto_describe=True)

        self.http_requests_total = Counter(
            "nexusops_http_requests_total",
            "Cumulative HTTP requests handled by NexusOps backend",
            ["method", "route", "status_class", "traffic_type"],
            registry=self.registry,
        )
        self.http_request_duration_seconds = Histogram(
            "nexusops_http_request_duration_seconds",
            "HTTP request duration in seconds",
            ["method", "route", "traffic_type"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
            registry=self.registry,
        )
        self.uptime_gauge = Gauge(
            "nexusops_backend_uptime_seconds",
            "Instantaneous backend uptime in seconds",
            registry=self.registry,
        )
        self.process_cpu_gauge = Gauge(
            "nexusops_process_cpu_percent",
            "Instantaneous backend process CPU percentage",
            registry=self.registry,
        )
        self.process_memory_rss_gauge = Gauge(
            "nexusops_process_memory_rss_bytes",
            "Instantaneous backend process resident memory in bytes",
            registry=self.registry,
        )
        self.db_healthy_gauge = Gauge(
            "nexusops_database_healthy",
            "SQLite health status (1=healthy, 0=unavailable)",
            registry=self.registry,
        )

        self._business = _TrafficBucket()
        self._monitoring = _TrafficBucket()

    def record_request(
        self,
        method: str,
        route: str,
        status_code: int,
        duration_seconds: float,
    ) -> None:
        traffic_type = "monitoring" if route in MONITORING_PATHS else "business"
        sc = _status_class(status_code)
        safe_method = method.upper() if method else "UNKNOWN"
        safe_duration = max(0.0, float(duration_seconds))

        self.http_requests_total.labels(
            method=safe_method,
            route=route,
            status_class=sc,
            traffic_type=traffic_type,
        ).inc()
        self.http_request_duration_seconds.labels(
            method=safe_method,
            route=route,
            traffic_type=traffic_type,
        ).observe(safe_duration)

        with self._lock:
            bucket = self._monitoring if traffic_type == "monitoring" else self._business
            bucket.record(safe_method, route, status_code, safe_duration)

    def collect_process_metrics(self) -> ProcessMetrics:
        """Read instantaneous process CPU and memory via psutil when supported."""
        try:
            import psutil

            proc = psutil.Process()
            cpu_pct = round(float(proc.cpu_percent(interval=None)), 2)
            mem_info = proc.memory_info()
            rss_bytes = int(mem_info.rss)
            mem_pct = round(float(proc.memory_percent()), 2)
            threads = int(proc.num_threads())

            self.process_cpu_gauge.set(cpu_pct)
            self.process_memory_rss_gauge.set(rss_bytes)

            return ProcessMetrics(
                available=True,
                status="available",
                cpu_percent=cpu_pct,
                memory_rss_bytes=rss_bytes,
                memory_rss_mb=round(rss_bytes / (1024 * 1024), 2),
                memory_percent=mem_pct,
                thread_count=threads,
            )
        except Exception as exc:
            return ProcessMetrics(
                available=False,
                status="unavailable",
                reason=f"Process metrics unavailable: {type(exc).__name__}",
            )

    def uptime_seconds(self) -> float:
        uptime = max(0.0, time.monotonic() - self.started_at_monotonic)
        self.uptime_gauge.set(uptime)
        return round(uptime, 2)

    def build_summary(self, database_status: str) -> MonitoringSummary:
        self.db_healthy_gauge.set(1.0 if database_status == "healthy" else 0.0)
        uptime = self.uptime_seconds()
        proc_metrics = self.collect_process_metrics()

        with self._lock:
            business = self._business.to_breakdown()
            monitoring = self._monitoring.to_breakdown()
            routes = [
                RouteMetric(method=m, route=r, status_class=sc, count=c)
                for (m, r, sc), c in sorted(
                    self._business.route_counts.items(),
                    key=lambda item: (-item[1], item[0][1], item[0][0]),
                )
            ]

        return MonitoringSummary(
            uptime_seconds=uptime,
            started_at=self.started_at_iso,
            database_status=database_status,
            business_traffic=business,
            monitoring_traffic=monitoring,
            route_counts=routes,
            process_metrics=proc_metrics,
            metric_semantics=METRIC_SEMANTICS,
        )

    def render_prometheus(self, database_status: str) -> bytes:
        self.db_healthy_gauge.set(1.0 if database_status == "healthy" else 0.0)
        self.uptime_seconds()
        self.collect_process_metrics()
        return generate_latest(self.registry)


def create_metrics_middleware(
    collector: MetricsCollector,
) -> Callable[[Request, Callable], Response]:
    """Create FastAPI HTTP middleware capturing bounded request metrics."""

    async def metrics_middleware(request: Request, call_next: Callable) -> Response:
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start
            route = _resolve_route_label(request)
            collector.record_request(
                method=request.method,
                route=route,
                status_code=status_code,
                duration_seconds=duration,
            )

    return metrics_middleware
