"""Deterministic Pandas/NumPy analytics engine (FastAPI-independent).

All calculations are purely numerical and reproducible. Heuristic findings
strictly separate measured facts from cautious investigation suggestions.
No LLM calls are made anywhere in this module.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from app.analytics.acquire_alibaba_2021 import MEASUREMENT_UNITS
from app.models.analytics import (
    AnalyticsSummary,
    DatasetManifest,
    DistributionStats,
    FindingsPayload,
    PerformanceFinding,
    ServiceAnalyticsDetail,
    ServiceAnalyticsList,
    ServiceUtilizationSummary,
    TimeTrendPoint,
    UnavailableMetric,
)

UNSUPPORTED_METRICS = [
    UnavailableMetric(
        metric="response_time_ms",
        status="unavailable",
        reason=(
            "Not present in MSResource_0.csv (CPU/memory table). "
            "Response time is published separately in MSRTQps and MSCallGraph."
        ),
    ),
    UnavailableMetric(
        metric="call_rate_qps",
        status="unavailable",
        reason=(
            "Not present in MSResource_0.csv (CPU/memory table). "
            "Call rate (MCR) is published separately in MSRTQps."
        ),
    ),
]


@dataclass(frozen=True)
class AnalyticsThresholds:
    """Configurable thresholds governing heuristic performance findings."""

    high_cpu_p95: float = 0.70
    high_memory_p95: float = 0.85
    low_cpu_mean: float = 0.05
    low_memory_mean: float = 0.15
    anomaly_z_score: float = 3.0
    min_samples_for_findings: int = 5

    def to_dict(self) -> dict[str, float | int]:
        return {
            "high_cpu_p95": self.high_cpu_p95,
            "high_memory_p95": self.high_memory_p95,
            "low_cpu_mean": self.low_cpu_mean,
            "low_memory_mean": self.low_memory_mean,
            "anomaly_z_score": self.anomaly_z_score,
            "min_samples_for_findings": self.min_samples_for_findings,
        }


def _clean_float(value: float | np.floating | None, digits: int = 6) -> Optional[float]:
    if value is None:
        return None
    f = float(value)
    if not math.isfinite(f):
        return None
    return round(f, digits)


def compute_distribution(series: pd.Series, unit: str) -> DistributionStats:
    """Compute mean, median, std, min/max, and percentiles for a numeric series."""
    numeric = pd.to_numeric(series, errors="coerce")
    missing_count = int(numeric.isna().sum())
    valid = numeric.dropna().to_numpy(dtype=np.float64)
    count = int(valid.size)
    if count == 0:
        return DistributionStats(count=0, missing_count=missing_count, unit=unit)

    p50, p90, p95, p99 = np.percentile(valid, [50, 90, 95, 99])
    std_val = float(np.std(valid, ddof=1)) if count > 1 else 0.0
    return DistributionStats(
        count=count,
        missing_count=missing_count,
        unit=unit,
        mean=_clean_float(np.mean(valid)),
        median=_clean_float(p50),
        std=_clean_float(std_val),
        min=_clean_float(np.min(valid)),
        max=_clean_float(np.max(valid)),
        p50=_clean_float(p50),
        p90=_clean_float(p90),
        p95=_clean_float(p95),
        p99=_clean_float(p99),
    )


def compute_time_trend(df: pd.DataFrame, max_points: int = 120) -> list[TimeTrendPoint]:
    """Aggregate CPU and memory utilization per relative trace timestamp."""
    if df.empty:
        return []

    grouped = df.groupby("timestamp", sort=True)
    points: list[TimeTrendPoint] = []
    for ts, group in grouped:
        cpu_valid = group["instance_cpu_usage"].dropna().to_numpy(dtype=np.float64)
        mem_valid = group["instance_memory_usage"].dropna().to_numpy(dtype=np.float64)
        ts_int = int(ts)
        points.append(
            TimeTrendPoint(
                timestamp_ms=ts_int,
                elapsed_minutes=round(ts_int / 60_000.0, 3),
                sample_count=int(len(group)),
                unique_services=int(group["msname"].nunique(dropna=True)),
                cpu_mean=_clean_float(np.mean(cpu_valid)) if cpu_valid.size else None,
                cpu_p95=_clean_float(np.percentile(cpu_valid, 95)) if cpu_valid.size else None,
                memory_mean=_clean_float(np.mean(mem_valid)) if mem_valid.size else None,
                memory_p95=_clean_float(np.percentile(mem_valid, 95)) if mem_valid.size else None,
            )
        )

    if len(points) > max_points:
        step = max(1, math.ceil(len(points) / max_points))
        points = points[::step]
    return points


def _summarize_service_group(service_id: str, group: pd.DataFrame) -> ServiceUtilizationSummary:
    ts_valid = group["timestamp"].dropna()
    return ServiceUtilizationSummary(
        service_id=service_id,
        sample_count=int(len(group)),
        unique_instances=int(group["msinstanceid"].nunique(dropna=True)),
        unique_nodes=int(group["nodeid"].nunique(dropna=True)),
        first_timestamp_ms=int(ts_valid.min()) if not ts_valid.empty else None,
        last_timestamp_ms=int(ts_valid.max()) if not ts_valid.empty else None,
        cpu_utilization=compute_distribution(
            group["instance_cpu_usage"], unit="utilization_ratio"
        ),
        memory_utilization=compute_distribution(
            group["instance_memory_usage"], unit="utilization_ratio"
        ),
        unsupported_metrics=UNSUPPORTED_METRICS,
    )


def compute_all_service_summaries(df: pd.DataFrame) -> list[ServiceUtilizationSummary]:
    """Compute per-service resource profiles for all microservices in ``df``."""
    if df.empty:
        return []
    return [
        _summarize_service_group(str(service_id), group)
        for service_id, group in df.groupby("msname", sort=True)
    ]


def compute_findings(
    df: pd.DataFrame,
    thresholds: AnalyticsThresholds = AnalyticsThresholds(),
    limit: int = 50,
) -> FindingsPayload:
    """Generate ranked threshold-based and statistical anomaly findings."""
    summaries = compute_all_service_summaries(df)
    eligible = [s for s in summaries if s.sample_count >= thresholds.min_samples_for_findings]

    cpu_p95_values = np.array(
        [s.cpu_utilization.p95 for s in eligible if s.cpu_utilization.p95 is not None],
        dtype=np.float64,
    )
    mem_p95_values = np.array(
        [s.memory_utilization.p95 for s in eligible if s.memory_utilization.p95 is not None],
        dtype=np.float64,
    )
    cpu_fleet_mean = float(np.mean(cpu_p95_values)) if cpu_p95_values.size > 1 else None
    cpu_fleet_std = float(np.std(cpu_p95_values, ddof=1)) if cpu_p95_values.size > 1 else None
    mem_fleet_mean = float(np.mean(mem_p95_values)) if mem_p95_values.size > 1 else None
    mem_fleet_std = float(np.std(mem_p95_values, ddof=1)) if mem_p95_values.size > 1 else None

    raw_findings: list[PerformanceFinding] = []

    for svc in eligible:
        cpu = svc.cpu_utilization
        mem = svc.memory_utilization

        if cpu.p95 is not None and cpu.p95 >= thresholds.high_cpu_p95:
            severity = "high" if cpu.p95 >= min(0.95, thresholds.high_cpu_p95 + 0.15) else "medium"
            score = round(cpu.p95 * 100.0, 2)
            raw_findings.append(
                PerformanceFinding(
                    rank=0,
                    service_id=svc.service_id,
                    category="high_utilization",
                    severity=severity,
                    score=score,
                    measured_fact=(
                        f"Measured CPU p95 is {cpu.p95:.3f} (mean {cpu.mean:.3f}) across "
                        f"{cpu.count} samples and {svc.unique_instances} container instance(s), "
                        f"exceeding threshold {thresholds.high_cpu_p95:.2f}."
                    ),
                    heuristic_observation=(
                        "Candidate for latency/saturation review against external request-rate "
                        "and SLA data (not included in MSResource_0.csv). Does not establish root cause."
                    ),
                    evidence={
                        "metric": "instance_cpu_usage",
                        "cpu_p95": cpu.p95,
                        "cpu_mean": cpu.mean,
                        "cpu_max": cpu.max,
                        "sample_count": cpu.count,
                        "threshold_high_cpu_p95": thresholds.high_cpu_p95,
                    },
                )
            )

        if mem.p95 is not None and mem.p95 >= thresholds.high_memory_p95:
            severity = "high" if mem.p95 >= min(0.95, thresholds.high_memory_p95 + 0.08) else "medium"
            score = round(mem.p95 * 100.0, 2)
            raw_findings.append(
                PerformanceFinding(
                    rank=0,
                    service_id=svc.service_id,
                    category="high_utilization",
                    severity=severity,
                    score=score,
                    measured_fact=(
                        f"Measured memory p95 is {mem.p95:.3f} (mean {mem.mean:.3f}) across "
                        f"{mem.count} samples, exceeding threshold {thresholds.high_memory_p95:.2f}."
                    ),
                    heuristic_observation=(
                        "Candidate for checking memory limits or headroom trends over a longer "
                        "trace window. Does not prove a memory leak or OOM risk."
                    ),
                    evidence={
                        "metric": "instance_memory_usage",
                        "memory_p95": mem.p95,
                        "memory_mean": mem.mean,
                        "memory_max": mem.max,
                        "sample_count": mem.count,
                        "threshold_high_memory_p95": thresholds.high_memory_p95,
                    },
                )
            )

        if (
            cpu.mean is not None
            and mem.mean is not None
            and cpu.mean <= thresholds.low_cpu_mean
            and mem.mean <= thresholds.low_memory_mean
        ):
            score = round((1.0 - max(cpu.mean, mem.mean)) * 40.0, 2)
            raw_findings.append(
                PerformanceFinding(
                    rank=0,
                    service_id=svc.service_id,
                    category="low_utilization",
                    severity="info",
                    score=score,
                    measured_fact=(
                        f"Measured mean CPU is {cpu.mean:.3f} and mean memory is {mem.mean:.3f} "
                        f"across {svc.sample_count} samples (thresholds: CPU <= {thresholds.low_cpu_mean:.2f}, "
                        f"memory <= {thresholds.low_memory_mean:.2f})."
                    ),
                    heuristic_observation=(
                        "Low observed utilization within this prefix window only. Do not infer "
                        "overprovisioning or cost savings without full 12-hour peaks and redundancy specs."
                    ),
                    evidence={
                        "cpu_mean": cpu.mean,
                        "cpu_p95": cpu.p95,
                        "memory_mean": mem.mean,
                        "memory_p95": mem.p95,
                        "sample_count": svc.sample_count,
                        "threshold_low_cpu_mean": thresholds.low_cpu_mean,
                        "threshold_low_memory_mean": thresholds.low_memory_mean,
                    },
                )
            )

        # Statistical fleet outlier detection on p95 CPU and memory
        if (
            cpu.p95 is not None
            and cpu_fleet_mean is not None
            and cpu_fleet_std is not None
            and cpu_fleet_std > 0
        ):
            z_cpu = (cpu.p95 - cpu_fleet_mean) / cpu_fleet_std
            if abs(z_cpu) >= thresholds.anomaly_z_score:
                raw_findings.append(
                    PerformanceFinding(
                        rank=0,
                        service_id=svc.service_id,
                        category="statistical_anomaly",
                        severity="medium",
                        score=round(abs(z_cpu) * 20.0, 2),
                        measured_fact=(
                            f"Service CPU p95 ({cpu.p95:.3f}) has fleet z-score {z_cpu:.2f} "
                            f"(fleet mean {cpu_fleet_mean:.3f}, std {cpu_fleet_std:.3f})."
                        ),
                        heuristic_observation=(
                            "Statistical outlier relative to sampled peers; verify workload profile "
                            "before classifying as an incident."
                        ),
                        evidence={
                            "metric": "instance_cpu_usage_p95",
                            "value": cpu.p95,
                            "fleet_mean": round(cpu_fleet_mean, 6),
                            "fleet_std": round(cpu_fleet_std, 6),
                            "z_score": round(z_cpu, 4),
                            "threshold_z_score": thresholds.anomaly_z_score,
                        },
                    )
                )

        if (
            mem.p95 is not None
            and mem_fleet_mean is not None
            and mem_fleet_std is not None
            and mem_fleet_std > 0
        ):
            z_mem = (mem.p95 - mem_fleet_mean) / mem_fleet_std
            if abs(z_mem) >= thresholds.anomaly_z_score:
                raw_findings.append(
                    PerformanceFinding(
                        rank=0,
                        service_id=svc.service_id,
                        category="statistical_anomaly",
                        severity="medium",
                        score=round(abs(z_mem) * 20.0, 2),
                        measured_fact=(
                            f"Service memory p95 ({mem.p95:.3f}) has fleet z-score {z_mem:.2f} "
                            f"(fleet mean {mem_fleet_mean:.3f}, std {mem_fleet_std:.3f})."
                        ),
                        heuristic_observation=(
                            "Statistical outlier relative to sampled peers; verify memory "
                            "allocation pattern before classifying as an incident."
                        ),
                        evidence={
                            "metric": "instance_memory_usage_p95",
                            "value": mem.p95,
                            "fleet_mean": round(mem_fleet_mean, 6),
                            "fleet_std": round(mem_fleet_std, 6),
                            "z_score": round(z_mem, 4),
                            "threshold_z_score": thresholds.anomaly_z_score,
                        },
                    )
                )

    raw_findings.sort(key=lambda item: (-item.score, item.service_id, item.category))
    total_findings = len(raw_findings)
    ranked = [
        item.model_copy(update={"rank": idx + 1})
        for idx, item in enumerate(raw_findings[:limit])
    ]
    return FindingsPayload(
        thresholds_used=thresholds.to_dict(),
        findings=ranked,
        total_findings=total_findings,
        note=(
            "Findings separate measured statistics from heuristic observations. "
            "No root causes, overprovisioning claims, or financial savings are inferred."
        ),
    )


def build_summary(
    df: pd.DataFrame,
    thresholds: AnalyticsThresholds = AnalyticsThresholds(),
) -> AnalyticsSummary:
    """Compute complete dataset-level deterministic analytics summary."""
    if df.empty:
        return AnalyticsSummary(
            record_count=0,
            unique_services=0,
            unique_instances=0,
            unique_nodes=0,
            timestamp_range_ms=None,
            elapsed_minutes_span=None,
            measurement_units=MEASUREMENT_UNITS,
            cpu_utilization=DistributionStats(count=0, missing_count=0, unit="utilization_ratio"),
            memory_utilization=DistributionStats(count=0, missing_count=0, unit="utilization_ratio"),
            utilization_trend=[],
            unsupported_metrics=UNSUPPORTED_METRICS,
            findings_counts={
                "high_utilization": 0,
                "low_utilization": 0,
                "statistical_anomaly": 0,
            },
        )

    ts_min = int(df["timestamp"].min())
    ts_max = int(df["timestamp"].max())
    findings = compute_findings(df, thresholds=thresholds, limit=10_000)
    counts = {"high_utilization": 0, "low_utilization": 0, "statistical_anomaly": 0}
    for f in findings.findings:
        counts[f.category] = counts.get(f.category, 0) + 1

    return AnalyticsSummary(
        record_count=int(len(df)),
        unique_services=int(df["msname"].nunique(dropna=True)),
        unique_instances=int(df["msinstanceid"].nunique(dropna=True)),
        unique_nodes=int(df["nodeid"].nunique(dropna=True)),
        timestamp_range_ms={"min": ts_min, "max": ts_max},
        elapsed_minutes_span=round((ts_max - ts_min) / 60_000.0, 3),
        measurement_units=MEASUREMENT_UNITS,
        cpu_utilization=compute_distribution(df["instance_cpu_usage"], unit="utilization_ratio"),
        memory_utilization=compute_distribution(df["instance_memory_usage"], unit="utilization_ratio"),
        utilization_trend=compute_time_trend(df),
        unsupported_metrics=UNSUPPORTED_METRICS,
        findings_counts=counts,
    )


def list_service_analytics(
    df: pd.DataFrame,
    page: int = 1,
    page_size: int = 20,
    sort_by: str = "cpu_p95",
    order: str = "desc",
) -> ServiceAnalyticsList:
    """Return paginated and sorted service-level analytics."""
    summaries = compute_all_service_summaries(df)
    key_map = {
        "service_id": lambda s: s.service_id,
        "sample_count": lambda s: s.sample_count,
        "cpu_mean": lambda s: s.cpu_utilization.mean if s.cpu_utilization.mean is not None else -1.0,
        "cpu_p95": lambda s: s.cpu_utilization.p95 if s.cpu_utilization.p95 is not None else -1.0,
        "memory_mean": lambda s: s.memory_utilization.mean if s.memory_utilization.mean is not None else -1.0,
        "memory_p95": lambda s: s.memory_utilization.p95 if s.memory_utilization.p95 is not None else -1.0,
    }
    sort_fn = key_map.get(sort_by, key_map["cpu_p95"])
    reverse = order.lower() != "asc"
    summaries.sort(key=sort_fn, reverse=reverse)

    total = len(summaries)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    start = (page - 1) * page_size
    end = start + page_size
    return ServiceAnalyticsList(
        services=summaries[start:end],
        total_services=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        sort_by=sort_by,
        order="asc" if not reverse else "desc",
    )


def get_service_analytics_detail(
    df: pd.DataFrame,
    service_id: str,
    thresholds: AnalyticsThresholds = AnalyticsThresholds(),
) -> Optional[ServiceAnalyticsDetail]:
    """Return detailed utilization, trend, and findings for one service ID."""
    if df.empty:
        return None
    sub = df.loc[df["msname"] == service_id]
    if sub.empty:
        return None
    svc_summary = _summarize_service_group(service_id, sub)
    trend = compute_time_trend(sub)
    all_findings = compute_findings(df, thresholds=thresholds, limit=10_000)
    svc_findings = [f for f in all_findings.findings if f.service_id == service_id]
    return ServiceAnalyticsDetail(
        service=svc_summary,
        utilization_trend=trend,
        findings=svc_findings,
    )


def load_manifest(manifest_path: Path) -> Optional[DatasetManifest]:
    """Load the dataset manifest JSON if present on disk."""
    if not manifest_path.exists():
        return None
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    return DatasetManifest.model_validate(raw)


def load_processed_dataframe(processed_csv: Path) -> pd.DataFrame:
    """Load the processed MSResource dataset CSV into a DataFrame."""
    if not processed_csv.exists():
        raise FileNotFoundError(f"Processed dataset not found: {processed_csv}")
    return pd.read_csv(processed_csv)
