"""Chunked schema validation and preprocessing for Alibaba 2021 MSResource CSV."""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = (
    "msname",
    "msinstanceid",
    "nodeid",
    "instance_cpu_usage",
    "instance_memory_usage",
    "timestamp",
)

NUMERIC_COLUMNS = (
    "instance_cpu_usage",
    "instance_memory_usage",
    "timestamp",
)

IDENTIFIER_COLUMNS = ("msname", "msinstanceid", "nodeid")
INVALID_ID_MARKERS = {"", "nan", "none", "null", "(?)"}


class DatasetSchemaError(ValueError):
    """Raised when a dataset file violates the expected MSResource schema."""


def validate_columns(columns: list[str]) -> None:
    """Ensure all required official MSResource columns are present."""
    missing = [col for col in REQUIRED_COLUMNS if col not in columns]
    if missing:
        raise DatasetSchemaError(
            f"Missing required MSResource columns: {', '.join(missing)}"
        )


def _normalize_chunk(chunk: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Validate types and normalize derived time columns without fabricating values."""
    # Drop unnamed leading pandas index column if present in the official CSV
    drop_cols = [c for c in chunk.columns if c == "" or c.startswith("Unnamed:")]
    if drop_cols:
        chunk = chunk.drop(columns=drop_cols)

    # Keep only documented official columns
    chunk = chunk.loc[:, list(REQUIRED_COLUMNS)].copy()

    # Clean identifier strings; treat documented placeholder tokens as missing (NaN)
    for col in IDENTIFIER_COLUMNS:
        series = chunk[col].astype("string").str.strip()
        lower = series.str.lower()
        chunk[col] = series.mask(lower.isin(INVALID_ID_MARKERS), pd.NA)

    # Numeric coercion preserving actual values; non-numeric strings become NaN
    for col in NUMERIC_COLUMNS:
        chunk[col] = pd.to_numeric(chunk[col], errors="coerce")

    # Flag negative utilization or negative timestamps (never fabricate replacements)
    invalid_cpu = chunk["instance_cpu_usage"].notna() & (chunk["instance_cpu_usage"] < 0)
    invalid_mem = chunk["instance_memory_usage"].notna() & (chunk["instance_memory_usage"] < 0)
    invalid_ts = chunk["timestamp"].notna() & (chunk["timestamp"] < 0)
    invalid_mask = invalid_cpu | invalid_mem | invalid_ts
    invalid_count = int(invalid_mask.sum())

    # Replace impossible negative values with NaN so they do not skew aggregations
    chunk.loc[invalid_cpu, "instance_cpu_usage"] = np.nan
    chunk.loc[invalid_mem, "instance_memory_usage"] = np.nan
    chunk.loc[invalid_ts, "timestamp"] = np.nan

    # Drop rows completely lacking required identity or timestamp
    chunk = chunk.dropna(subset=["msname", "timestamp"])

    # Derived relative time columns (no synthetic wall-clock dates invented)
    chunk["timestamp"] = chunk["timestamp"].astype("int64")
    chunk["elapsed_seconds"] = chunk["timestamp"] / 1000.0
    chunk["elapsed_minutes"] = chunk["timestamp"] / 60_000.0

    return chunk, invalid_count


def process_msresource_csv(
    csv_path: Path,
    chunk_size: int = 10_000,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load, validate, clean, deduplicate, and return processed MSResource data.

    Transformations performed (documented in DATASET.md):
    1. Drop unnamed leading CSV index column (if present).
    2. Validate presence of all 6 official MSResource columns.
    3. Map documented invalid identifier markers (``""``, ``"(?)"``, ``"NAN"``) to missing.
    4. Coerce numeric columns via ``pandas.to_numeric(..., errors="coerce")``.
    5. Null out impossible negative CPU, memory, or timestamp values (counted, never imputed).
    6. Drop rows missing ``msname`` or ``timestamp`` (required for service/time aggregation).
    7. Remove exact duplicate ``(timestamp, msname, msinstanceid, nodeid)`` observations.
    8. Add derived relative columns ``elapsed_seconds`` and ``elapsed_minutes``.
    """
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset CSV not found: {csv_path}")

    # Peek header first to fail fast on bad schema
    header_df = pd.read_csv(csv_path, nrows=0)
    validate_columns(list(header_df.columns))

    frames: list[pd.DataFrame] = []
    raw_row_count = 0
    invalid_rows_flagged = 0
    missing_before: dict[str, int] = {col: 0 for col in REQUIRED_COLUMNS}

    for chunk in pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False):
        raw_row_count += len(chunk)
        for col in REQUIRED_COLUMNS:
            missing_before[col] += int(chunk[col].isna().sum())
        cleaned, invalid_in_chunk = _normalize_chunk(chunk)
        invalid_rows_flagged += invalid_in_chunk
        if not cleaned.empty:
            frames.append(cleaned)

    if frames:
        df = pd.concat(frames, ignore_index=True)
        before_dedup = len(df)
        df = df.drop_duplicates(
            subset=["timestamp", "msname", "msinstanceid", "nodeid"],
            keep="first",
        ).reset_index(drop=True)
        duplicate_rows_removed = before_dedup - len(df)
    else:
        df = pd.DataFrame(
            columns=[*REQUIRED_COLUMNS, "elapsed_seconds", "elapsed_minutes"]
        )
        duplicate_rows_removed = 0

    missing_after = {
        col: int(df[col].isna().sum()) for col in REQUIRED_COLUMNS if col in df.columns
    }
    stats: dict[str, Any] = {
        "raw_record_count": raw_row_count,
        "processed_record_count": int(len(df)),
        "duplicate_rows_removed": int(duplicate_rows_removed),
        "invalid_rows_flagged": int(invalid_rows_flagged),
        "missing_value_counts_raw": missing_before,
        "missing_value_counts": missing_after,
    }
    return df, stats
