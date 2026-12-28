"""Tests for Alibaba 2021 processing, deterministic analytics, and API endpoints.

All synthetic inputs in this file are explicitly labeled ``test_fixture``.
"""

import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.analytics.acquire_alibaba_2021 import (
    CITATION,
    COLLECTION_PERIOD,
    LICENSE_INFO,
    MEASUREMENT_UNITS,
    OFFICIAL_ARCHIVE_URL,
    OFFICIAL_REPO_URL,
)
from app.analytics.engine import (
    AnalyticsThresholds,
    build_summary,
    compute_distribution,
    compute_findings,
    get_service_analytics_detail,
    list_service_analytics,
)
from app.analytics.processor import DatasetSchemaError, process_msresource_csv
from app.core.config import Settings, get_settings
from app.core.database import init_database
from app.main import create_app


def _write_fixture_csv(path: Path) -> Path:
    """Create a small clearly labeled test_fixture MSResource CSV."""
    rows = [
        ",msname,msinstanceid,nodeid,instance_cpu_usage,instance_memory_usage,timestamp",
        # svc-hot: 5 samples with high CPU & memory
        "0,svc-hot,i1,n1,0.80,0.90,0",
        "1,svc-hot,i1,n1,0.85,0.92,60000",
        "2,svc-hot,i1,n1,0.90,0.94,120000",
        "3,svc-hot,i1,n1,0.95,0.96,180000",
        "4,svc-hot,i1,n1,0.88,0.91,240000",
        # exact duplicate row -> should be removed
        "5,svc-hot,i1,n1,0.88,0.91,240000",
        # svc-low: 5 samples with low CPU & memory
        "6,svc-low,i2,n2,0.01,0.05,0",
        "7,svc-low,i2,n2,0.02,0.06,60000",
        "8,svc-low,i2,n2,0.03,0.07,120000",
        "9,svc-low,i2,n2,0.02,0.08,180000",
        "10,svc-low,i2,n2,0.01,0.04,240000",
        # missing CPU & invalid negative memory -> handled without fabrication
        "11,svc-low,i3,n2,,,-1",
        # invalid marker msname -> dropped
        "12,(?),i4,n3,0.50,0.50,60000",
        # svc-mid: missing one numeric CPU value, negative memory nulled
        "13,svc-mid,i5,n3,,0.50,0",
        "14,svc-mid,i5,n3,0.40,-0.20,60000",
        "15,svc-mid,i5,n3,0.45,0.48,120000",
        "16,svc-mid,i5,n3,0.42,0.49,180000",
        "17,svc-mid,i5,n3,0.41,0.51,240000",
    ]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _write_fixture_manifest(manifest_path: Path, csv_name: str, processed_count: int) -> None:
    manifest = {
        "dataset_name": "test_fixture MSResource",
        "dataset_version": "fixture-v1",
        "official_source_url": OFFICIAL_REPO_URL,
        "download_url": OFFICIAL_ARCHIVE_URL,
        "acquisition_timestamp": "2026-12-28T11:00:00+00:00",
        "original_file_name": "fixture.csv",
        "extracted_csv_file": csv_name,
        "compressed_bytes_downloaded": 0,
        "extracted_bytes": 100,
        "sha256_checksum": "fixture-sha256",
        "original_record_count_note": "Static unit test fixture only.",
        "acquired_record_count": 18,
        "processed_record_count": processed_count,
        "duplicate_rows_removed": 1,
        "invalid_rows_flagged": 2,
        "columns": [
            "msname", "msinstanceid", "nodeid",
            "instance_cpu_usage", "instance_memory_usage",
            "timestamp", "elapsed_seconds", "elapsed_minutes",
        ],
        "measurement_units": MEASUREMENT_UNITS,
        "collection_period": COLLECTION_PERIOD,
        "sampling_method": "unit test fixture",
        "sampling_limitations": "Synthetic test_fixture payload used only in pytest.",
        "missing_value_counts": {"instance_cpu_usage": 1, "instance_memory_usage": 1},
        "license_info": LICENSE_INFO,
        "citation": CITATION,
        "provenance": "test_fixture",
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def test_schema_validation_rejects_missing_columns(tmp_path: Path) -> None:
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("msname,timestamp\nsvc-a,0\n", encoding="utf-8")
    with pytest.raises(DatasetSchemaError) as exc_info:
        process_msresource_csv(bad_csv)
    assert "instance_cpu_usage" in str(exc_info.value)


def test_processor_handles_missing_invalid_duplicates_and_derives_time(tmp_path: Path) -> None:
    csv_path = _write_fixture_csv(tmp_path / "fixture.csv")
    df, stats = process_msresource_csv(csv_path, chunk_size=5)

    assert stats["raw_record_count"] == 18
    assert stats["duplicate_rows_removed"] == 1
    assert stats["invalid_rows_flagged"] == 2
    # 18 raw - 1 duplicate - 1 negative ts - 1 '(?)' msname = 15 processed rows
    assert stats["processed_record_count"] == 15
    assert "elapsed_seconds" in df.columns
    assert "elapsed_minutes" in df.columns
    assert stats["missing_value_counts"]["instance_cpu_usage"] == 1
    assert stats["missing_value_counts"]["instance_memory_usage"] == 1
    assert "(?)" not in set(df["msname"].tolist())


def test_compute_distribution_percentiles_and_missing() -> None:
    s = pd.Series([0.1, 0.2, 0.3, 0.4, 0.5, None])
    dist = compute_distribution(s, unit="utilization_ratio")
    assert dist.count == 5
    assert dist.missing_count == 1
    assert dist.mean == pytest.approx(0.3)
    assert dist.median == pytest.approx(0.3)
    assert dist.p50 == pytest.approx(0.3)
    assert dist.p95 == pytest.approx(0.48)
    assert dist.min == pytest.approx(0.1)
    assert dist.max == pytest.approx(0.5)


def test_empty_dataset_summary_and_unsupported_metrics() -> None:
    empty_df = pd.DataFrame(
        columns=[
            "msname", "msinstanceid", "nodeid",
            "instance_cpu_usage", "instance_memory_usage", "timestamp",
        ]
    )
    summary = build_summary(empty_df)
    assert summary.record_count == 0
    assert summary.unique_services == 0
    assert summary.cpu_utilization.mean is None
    assert summary.utilization_trend == []
    unsupported = {m.metric: m.status for m in summary.unsupported_metrics}
    assert unsupported["response_time_ms"] == "unavailable"
    assert unsupported["call_rate_qps"] == "unavailable"


def test_threshold_findings_separate_facts_from_heuristics(tmp_path: Path) -> None:
    df, _ = process_msresource_csv(_write_fixture_csv(tmp_path / "fixture.csv"))
    findings = compute_findings(df, thresholds=AnalyticsThresholds(min_samples_for_findings=5))
    categories = {(f.service_id, f.category) for f in findings.findings}
    assert ("svc-hot", "high_utilization") in categories
    assert ("svc-low", "low_utilization") in categories
    for f in findings.findings:
        assert f.rank >= 1
        assert f.measured_fact
        assert f.heuristic_observation
        assert "evidence" in f.model_dump()


def test_analytics_api_endpoints_and_provenance(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    proc_dir = tmp_path / "processed"
    raw_dir.mkdir()
    proc_dir.mkdir()
    db_file = tmp_path / "test.db"

    df, _ = process_msresource_csv(_write_fixture_csv(raw_dir / "fixture.csv"))
    df.to_csv(proc_dir / "msresource_0_processed.csv", index=False)
    _write_fixture_manifest(raw_dir / "manifest.json", "fixture.csv", len(df))

    settings = Settings(
        app_env="test",
        sqlite_db_path=str(db_file),
        alibaba_raw_dir=str(raw_dir),
        alibaba_processed_dir=str(proc_dir),
    )
    init_database(settings.resolved_db_path)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        ds = client.get("/api/v1/analytics/dataset")
        assert ds.status_code == 200
        assert ds.json()["provenance"] == "test_fixture"
        assert ds.json()["data"]["processed_record_count"] == 15

        summary = client.get("/api/v1/analytics/summary")
        assert summary.status_code == 200
        assert summary.json()["data"]["unique_services"] == 3
        assert len(summary.json()["data"]["unsupported_metrics"]) == 2

        services = client.get("/api/v1/analytics/services?page=1&page_size=2&sort_by=cpu_p95&order=desc")
        assert services.status_code == 200
        svc_data = services.json()["data"]
        assert svc_data["total_services"] == 3
        assert svc_data["total_pages"] == 2
        assert len(svc_data["services"]) == 2
        assert svc_data["services"][0]["service_id"] == "svc-hot"

        detail = client.get("/api/v1/analytics/services/svc-hot")
        assert detail.status_code == 200
        assert detail.json()["data"]["service"]["service_id"] == "svc-hot"
        assert len(detail.json()["data"]["utilization_trend"]) == 5

        missing = client.get("/api/v1/analytics/services/does-not-exist")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "analytics_service_not_found"

        findings = client.get("/api/v1/analytics/findings?high_cpu_p95=0.70&limit=10")
        assert findings.status_code == 200
        assert findings.json()["data"]["total_findings"] >= 2


def test_analytics_api_returns_404_when_dataset_missing(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    settings = Settings(
        app_env="test",
        sqlite_db_path=str(db_file),
        alibaba_raw_dir=str(tmp_path / "empty_raw"),
        alibaba_processed_dir=str(tmp_path / "empty_proc"),
    )
    init_database(settings.resolved_db_path)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        assert client.get("/api/v1/analytics/dataset").status_code == 404
        assert client.get("/api/v1/analytics/summary").status_code == 404
