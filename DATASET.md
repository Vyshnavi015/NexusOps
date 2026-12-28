# Alibaba Cluster Trace Microservices v2021 — Dataset Documentation

## 1. Official Source & License

- **Official Repository:** https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2021
- **Dataset Version:** `v2021`
- **Download Base URL:** `http://aliopentrace.oss-cn-beijing.aliyuncs.com/v2021MicroservicesTraces/`
- **Provenance Classification:** `historical_production`
- **License / Usage Terms:** Published under the Alibaba Cluster Trace Program. The root repository `README.md` permits use of the traces for **research or study purposes** and requests citation of the accompanying SoCC'21 paper (no separate OSI license file exists in the repository root).
- **Required Citation:**
  > Luo, S., Xu, H., Lu, C., Ye, K., Xu, G., Zhang, L., Ding, Y., He, J., & Xu, C. (2021). *Characterizing Microservice Dependency and Performance: Alibaba Trace Analysis*. ACM Symposium on Cloud Computing (SoCC '21), pp. 412–426.

Raw and processed trace files are **excluded from Git** (`.gitignore`). This document and `backend/app/analytics/acquire_alibaba_2021.py` provide full reproducibility.

---

## 2. Available Official Archives (Verified via HTTP `HEAD`)

| Directory / File | Full Archive Size | HTTP Range Support | Contents |
|---|---:|---|---|
| `node/Node_0.tar.gz` | `1,151,425,356` bytes (`1,098.08 MiB`) | `Accept-Ranges: bytes` | Bare-metal node CPU & memory utilization |
| `MSResource/MSResource_0.tar.gz` | `1,425,575,146` bytes (`1,359.53 MiB`) | `Accept-Ranges: bytes` | **Selected** — microservice container CPU & memory utilization |
| `MSRTQps/MSRTQps_0.tar.gz` | `846,329,272` bytes (`807.12 MiB`) | `Accept-Ranges: bytes` | Call rate (MCR) & average response time (RT) |
| `MSCallGraph/MSCallGraph_0.tar.gz` | `161,892,812` bytes (`154.39 MiB`) | `Accept-Ranges: bytes` | 0.5% sampled microservice call graphs |

---

## 3. Selected Subset & Checksum (Phase 2)

- **Selected Source File:** `MSResource/MSResource_0.tar.gz` → inner CSV `MSResource_0.csv`
- **Acquisition Method:** HTTP byte-range prefix stream (`Range: bytes=...`) extracting the first `35,000` complete newline-terminated CSV rows (hard safety cap far below 100 MB).
- **Compressed Bytes Downloaded:** `4,718,592` bytes (`4.50 MiB`)
- **Extracted CSV File:** `data/alibaba_2021/msresource_0_subset.csv` (`8,636,283` bytes / `8.24 MiB`, gitignored)
- **SHA-256 Checksum (extracted CSV):** `ccff66b34d9b5e2a2355547e0c493de2c6f42c8f34a4366f6ebc079dabbdf024`
- **Acquisition Timestamp (UTC):** `2026-12-28T11:17:21.457302+00:00`
- **Collection Period:** 12-hour production window in 2021 (relative timestamps `0..43,200,000` ms; exact calendar date is not disclosed by Alibaba).
- **Sampled Span:** `timestamp` `0` to `3,570,000` ms (`59.5` elapsed minutes).
- **Sampling Limitation:** Prefix streaming covers the **first ~60 minutes** of `MSResource_0.csv` rather than a uniform random sample across all 12 hours. Do not generalize low-utilization observations to full-day peak capacity.

---

## 4. Actual CSV Schema vs README Documentation

> **Important finding:** The actual `MSResource_0.csv` header differs from the repository README's table names (`cpu_utilization` / `memory_utilization`). NexusOps validates and processes the **actual** CSV columns:

Actual raw header:
```text
,msname,msinstanceid,nodeid,instance_cpu_usage,instance_memory_usage,timestamp
```

| Column | Type | Unit / Meaning | Missing (Raw / Processed) |
|---|---|---|---:|
| *(unnamed leading col)* | integer | Original pandas CSV row index (dropped during processing) | — |
| `msname` | string | Anonymized SHA-256 microservice identifier (`service_id`) | `0` / `0` |
| `msinstanceid` | string | Anonymized container instance ID | `0` / `0` |
| `nodeid` | string | Anonymized bare-metal node ID | `0` / `0` |
| `instance_cpu_usage` | float | CPU utilization ratio (fraction of allocated container CPU; can exceed `1.0` when bursty) | `2` / `2` |
| `instance_memory_usage` | float | Memory utilization ratio (fraction of allocated container memory) | `2` / `2` |
| `timestamp` | int64 | Milliseconds elapsed since trace start (relative offset, 30s steps observed) | `0` / `0` |
| `elapsed_seconds` *(derived)* | float | `timestamp / 1000.0` | `0` |
| `elapsed_minutes` *(derived)* | float | `timestamp / 60000.0` | `0` |

### Unsupported Metrics (Explicitly Reported as `unavailable`)
- `response_time_ms` — Not present in `MSResource_0.csv` (published in `MSRTQps` / `MSCallGraph`).
- `call_rate_qps` — Not present in `MSResource_0.csv` (published in `MSRTQps`).

---

## 5. Processing Transformations (`backend/app/analytics/processor.py`)

1. Drop unnamed leading CSV index column.
2. Validate presence of all 6 required official columns (fail fast on mismatch).
3. Trim identifier strings and map documented invalid markers (`""`, `"(?)"`, `"NAN"`, `"NULL"`, `"NONE"`) to missing (`NaN`).
4. Coerce `instance_cpu_usage`, `instance_memory_usage`, and `timestamp` via `pandas.to_numeric(..., errors="coerce")`.
5. Replace impossible negative utilization or timestamp values with `NaN` (counted in `invalid_rows_flagged`; **never** imputed or fabricated).
6. Drop rows missing required `msname` or `timestamp`.
7. Deduplicate exact `(timestamp, msname, msinstanceid, nodeid)` observations (`keep="first"`).
8. Derive relative `elapsed_seconds` and `elapsed_minutes` columns without inventing wall-clock dates.

For the acquired `35,000`-row subset: `processed_record_count = 35,000`, `duplicate_rows_removed = 0`, `invalid_rows_flagged = 0`.

---

## 6. Reproducible Acquisition Command

```powershell
.\.venv\Scripts\python.exe backend\app\analytics\acquire_alibaba_2021.py --records 35000
```

Outputs (all gitignored):
- `data/alibaba_2021/msresource_0_subset.csv`
- `data/alibaba_2021/manifest.json`
- `data/processed/msresource_0_processed.csv`
- `data/processed/summary.json`
