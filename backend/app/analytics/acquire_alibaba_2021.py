"""Reusable acquisition script for Alibaba Cluster Trace Microservices v2021.

Safely streams a bounded byte range from the official ``MSResource_0.tar.gz``
archive so only a small subset (default: 35,000 complete records, well under
the 100 MB safety cap) is downloaded without fetching the 1.33 GiB archive.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

OFFICIAL_REPO_URL = "https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2021"
OFFICIAL_ARCHIVE_URL = (
    "http://aliopentrace.oss-cn-beijing.aliyuncs.com/v2021MicroservicesTraces/MSResource/MSResource_0.tar.gz"
)
ORIGINAL_FILE_NAME = "MSResource_0.tar.gz -> MSResource_0.csv"
MAX_DOWNLOAD_BYTES_DEFAULT = 25 * 1024 * 1024  # Hard safety cap below 100 MB
CHUNK_BYTES = 512 * 1024  # 512 KiB HTTP range chunks

LICENSE_INFO = (
    "Alibaba Cluster Trace Program: repository README permits use of the traces "
    "for research or study purposes and requests citation of the SoCC'21 paper."
)
CITATION = (
    "Luo et al., 'Characterizing Microservice Dependency and Performance: "
    "Alibaba Trace Analysis', ACM SoCC 2021."
)
COLLECTION_PERIOD = (
    "12-hour production window in 2021 (relative timestamps in ms, 0..43200000; "
    "exact calendar date not disclosed by Alibaba)."
)
MEASUREMENT_UNITS = {
    "timestamp": "milliseconds since trace start (relative)",
    "instance_cpu_usage": "utilization ratio (fraction of allocated container CPU; 0.0-1.0+)",
    "instance_memory_usage": "utilization ratio (fraction of allocated container memory; 0.0-1.0+)",
}


def stream_msresource_subset(
    output_csv: Path,
    target_records: int = 35_000,
    max_download_bytes: int = MAX_DOWNLOAD_BYTES_DEFAULT,
    archive_url: str = OFFICIAL_ARCHIVE_URL,
) -> dict[str, Any]:
    """Stream complete CSV rows from the start of ``MSResource_0.tar.gz``."""
    if target_records <= 0:
        raise ValueError("target_records must be positive.")
    if max_download_bytes > 100 * 1024 * 1024:
        raise ValueError("max_download_bytes must not exceed 100 MiB without explicit approval.")

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    buffer = bytearray()
    header_parsed = False
    header_line = ""
    rows_written = 0
    bytes_downloaded = 0
    hasher = hashlib.sha256()
    offset = 0

    with output_csv.open("wb") as out_file:
        while rows_written < target_records and bytes_downloaded < max_download_bytes:
            end_byte = offset + CHUNK_BYTES - 1
            if bytes_downloaded + CHUNK_BYTES > max_download_bytes:
                end_byte = offset + (max_download_bytes - bytes_downloaded) - 1

            req = urllib.request.Request(
                archive_url,
                headers={"Range": f"bytes={offset}-{end_byte}"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                chunk = resp.read()
                if not chunk:
                    break
            bytes_downloaded += len(chunk)
            offset += len(chunk)
            buffer.extend(decompressor.decompress(chunk))

            if not header_parsed:
                if len(buffer) < 512:
                    continue
                # Skip 512-byte POSIX tar header for the first member (MSResource_0.csv)
                del buffer[:512]
                nl = buffer.find(b"\n")
                if nl == -1:
                    continue
                raw_header = bytes(buffer[: nl + 1])
                del buffer[: nl + 1]
                header_line = raw_header.decode("utf-8").strip()
                out_file.write(raw_header)
                hasher.update(raw_header)
                header_parsed = True

            # Emit only complete newline-terminated records
            while rows_written < target_records:
                nl = buffer.find(b"\n")
                if nl == -1:
                    break
                line = bytes(buffer[: nl + 1])
                del buffer[: nl + 1]
                if line.strip():
                    out_file.write(line)
                    hasher.update(line)
                    rows_written += 1

    if not header_parsed or rows_written == 0:
        raise RuntimeError("Failed to extract header and records from MSResource_0.tar.gz.")

    extracted_bytes = output_csv.stat().st_size
    return {
        "dataset_name": "Alibaba Cluster Trace Microservices v2021 (MSResource subset)",
        "dataset_version": "v2021",
        "official_source_url": OFFICIAL_REPO_URL,
        "download_url": archive_url,
        "acquisition_timestamp": datetime.now(timezone.utc).isoformat(),
        "original_file_name": ORIGINAL_FILE_NAME,
        "extracted_csv_file": output_csv.name,
        "compressed_bytes_downloaded": bytes_downloaded,
        "extracted_bytes": extracted_bytes,
        "sha256_checksum": hasher.hexdigest(),
        "original_record_count_note": (
            "Full MSResource directory is ~16 GiB compressed (MSResource_0.tar.gz alone is "
            "1,425,575,146 bytes / 1,359.53 MiB). Only a bounded prefix was streamed."
        ),
        "acquired_record_count": rows_written,
        "raw_header": header_line,
        "measurement_units": MEASUREMENT_UNITS,
        "collection_period": COLLECTION_PERIOD,
        "sampling_method": (
            f"HTTP byte-range prefix stream of the first {rows_written} complete CSV rows "
            f"from MSResource_0.csv inside MSResource_0.tar.gz."
        ),
        "sampling_limitations": (
            "Prefix sampling captures the early portion of the 12-hour trace window rather "
            "than a uniform random sample across all 12 hours."
        ),
        "license_info": LICENSE_INFO,
        "citation": CITATION,
        "provenance": "historical_production",
    }


def run_acquisition(
    raw_dir: Path,
    processed_dir: Path,
    target_records: int = 35_000,
    max_download_bytes: int = MAX_DOWNLOAD_BYTES_DEFAULT,
) -> dict[str, Any]:
    """Download subset, process it, persist manifest and derived summaries."""
    backend_dir = Path(__file__).resolve().parents[2]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.analytics.engine import build_summary
    from app.analytics.processor import process_msresource_csv

    output_csv = raw_dir / "msresource_0_subset.csv"
    manifest = stream_msresource_subset(
        output_csv=output_csv,
        target_records=target_records,
        max_download_bytes=max_download_bytes,
    )

    df, stats = process_msresource_csv(output_csv)
    manifest["processed_record_count"] = stats["processed_record_count"]
    manifest["duplicate_rows_removed"] = stats["duplicate_rows_removed"]
    manifest["invalid_rows_flagged"] = stats["invalid_rows_flagged"]
    manifest["columns"] = list(df.columns)
    manifest["missing_value_counts"] = stats["missing_value_counts"]

    processed_dir.mkdir(parents=True, exist_ok=True)
    processed_csv = processed_dir / "msresource_0_processed.csv"
    df.to_csv(processed_csv, index=False)

    summary = build_summary(df)
    (processed_dir / "summary.json").write_text(
        summary.model_dump_json(indent=2),
        encoding="utf-8",
    )

    manifest_path = raw_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(
        description="Acquire a bounded subset of Alibaba Microservices 2021 MSResource_0.tar.gz."
    )
    parser.add_argument("--records", type=int, default=35_000, help="Target record count (default: 35000).")
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=repo_root / "data" / "alibaba_2021",
        help="Directory for extracted CSV and manifest.json.",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=repo_root / "data" / "processed",
        help="Directory for processed CSV and summary.json.",
    )
    args = parser.parse_args()
    manifest = run_acquisition(
        raw_dir=args.raw_dir,
        processed_dir=args.processed_dir,
        target_records=args.records,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
