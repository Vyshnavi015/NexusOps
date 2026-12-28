import { useCallback, useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react';
import { api } from '../api';
import { ProvenanceBadge } from '../components/ProvenanceBadge';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusViews';
import type {
  AnalyticsSummary,
  DatasetManifest,
  FindingsPayload,
  ServiceAnalyticsDetail,
  ServiceAnalyticsList,
} from '../types';

export function ResourceIntelligencePage() {
  const [manifest, setManifest] = useState<DatasetManifest | null>(null);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [servicesPage, setServicesPage] = useState<ServiceAnalyticsList | null>(null);
  const [findings, setFindings] = useState<FindingsPayload | null>(null);
  const [detail, setDetail] = useState<ServiceAnalyticsDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [page, setPage] = useState(1);
  const [sortBy, setSortBy] = useState('cpu_p95');
  const [order, setOrder] = useState<'asc' | 'desc'>('desc');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCore = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [mEnv, sEnv, fEnv] = await Promise.all([
        api.getDatasetManifest(),
        api.getAnalyticsSummary(),
        api.getFindings(20),
      ]);
      setManifest(mEnv.data);
      setSummary(sEnv.data);
      setFindings(fEnv.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Alibaba 2021 analytics.');
    } finally {
      setLoading(false);
    }
  }, []);

  const loadTable = useCallback(async () => {
    try {
      const env = await api.listAnalyticsServices({
        page,
        pageSize: 10,
        sortBy,
        order,
      });
      setServicesPage(env.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load microservice table.');
    }
  }, [page, sortBy, order]);

  useEffect(() => {
    void loadCore();
  }, [loadCore]);

  useEffect(() => {
    void loadTable();
  }, [loadTable]);

  const inspectService = async (serviceId: string) => {
    setDetailLoading(true);
    try {
      const env = await api.getAnalyticsServiceDetail(serviceId);
      setDetail(env.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load service details.');
    } finally {
      setDetailLoading(false);
    }
  };

  const percentileChartData = summary
    ? [
        { metric: 'Mean', CPU: summary.cpu_utilization.mean, Memory: summary.memory_utilization.mean },
        { metric: 'Median', CPU: summary.cpu_utilization.median, Memory: summary.memory_utilization.median },
        { metric: 'P90', CPU: summary.cpu_utilization.p90, Memory: summary.memory_utilization.p90 },
        { metric: 'P95', CPU: summary.cpu_utilization.p95, Memory: summary.memory_utilization.p95 },
        { metric: 'P99', CPU: summary.cpu_utilization.p99, Memory: summary.memory_utilization.p99 },
      ]
    : [];

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="row-gap">
            <h2>Resource Intelligence</h2>
            <ProvenanceBadge provenance="historical_production" source="alibaba_2021" />
          </div>
          <p className="page-subtitle">
            Deterministic Pandas/NumPy analysis over real Alibaba Cluster Trace Microservices v2021 data (relative elapsed time — not current dates).
          </p>
        </div>
        <button className="btn" onClick={() => void loadCore()} disabled={loading}>
          <RefreshCw size={15} />
          Refresh
        </button>
      </div>

      {error && <ErrorState message={error} onRetry={() => void loadCore()} />}
      {loading && <LoadingState label="Loading historical production analytics..." />}

      {manifest && (
        <div className="state-box state-warn mb-16 small">
          <strong>Historical Production Data &amp; Sampling Limitation:</strong>{' '}
          {manifest.sampling_limitations} Source:{' '}
          <a href={manifest.official_source_url} target="_blank" rel="noreferrer">
            {manifest.official_source_url}
          </a>{' '}
          · Acquired: <span className="mono">{manifest.acquisition_timestamp}</span> · Records:{' '}
          <strong>{manifest.processed_record_count.toLocaleString()}</strong> · Window:{' '}
          <strong>{summary?.elapsed_minutes_span ?? 0} relative minutes</strong>.
        </div>
      )}

      {summary && (
        <>
          <div className="grid-2">
            <div className="card">
              <h3 className="card-title">CPU &amp; Memory Percentiles (Ratio)</h3>
              <div style={{ width: '100%', height: 280 }}>
                <ResponsiveContainer>
                  <BarChart data={percentileChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e3154" />
                    <XAxis dataKey="metric" stroke="#93a7cc" />
                    <YAxis stroke="#93a7cc" />
                    <Tooltip contentStyle={{ background: '#0e192d', border: '1px solid #1e3154' }} />
                    <Legend />
                    <Bar dataKey="CPU" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Memory" fill="#a78bfa" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <h3 className="card-title">Utilization Trend (Elapsed Minutes)</h3>
              <div style={{ width: '100%', height: 280 }}>
                <ResponsiveContainer>
                  <LineChart data={summary.utilization_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e3154" />
                    <XAxis
                      dataKey="elapsed_minutes"
                      stroke="#93a7cc"
                      label={{ value: 'Elapsed min', position: 'insideBottomRight', offset: -4, fill: '#93a7cc', fontSize: 11 }}
                    />
                    <YAxis stroke="#93a7cc" />
                    <Tooltip contentStyle={{ background: '#0e192d', border: '1px solid #1e3154' }} />
                    <Legend />
                    <Line type="monotone" dataKey="cpu_mean" name="CPU mean" stroke="#38bdf8" dot={false} />
                    <Line type="monotone" dataKey="memory_mean" name="Memory mean" stroke="#a78bfa" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="card mb-16">
            <h3 className="card-title">Unsupported Metrics in MSResource_0.csv</h3>
            <div className="row-gap">
              {summary.unsupported_metrics.map((m) => (
                <div key={m.metric} className="state-box" style={{ flex: '1 1 280px', marginBottom: 0, padding: '12px 14px' }}>
                  <div className="row-gap" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
                    <code className="mono">{m.metric}</code>
                    <span className="badge badge-muted">{m.status}</span>
                  </div>
                  <div className="small text-muted">{m.reason}</div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      <div className="card mb-16">
        <div className="card-title" style={{ flexWrap: 'wrap' }}>
          <span>Microservices ({servicesPage?.total_services ?? 0})</span>
          <div className="toolbar">
            <select
              aria-label="Sort by"
              value={sortBy}
              onChange={(e) => {
                setPage(1);
                setSortBy(e.target.value);
              }}
              style={{ padding: '6px 8px', borderRadius: 6, background: '#080f1d', color: '#e6eefc', border: '1px solid #1e3154' }}
            >
              <option value="cpu_p95">Sort: CPU P95</option>
              <option value="cpu_mean">Sort: CPU Mean</option>
              <option value="memory_p95">Sort: Memory P95</option>
              <option value="memory_mean">Sort: Memory Mean</option>
              <option value="sample_count">Sort: Samples</option>
              <option value="service_id">Sort: Service ID</option>
            </select>
            <button
              className="btn"
              onClick={() => {
                setPage(1);
                setOrder((o) => (o === 'desc' ? 'asc' : 'desc'));
              }}
            >
              Order: {order.toUpperCase()}
            </button>
          </div>
        </div>

        {!servicesPage || servicesPage.services.length === 0 ? (
          <EmptyState message="No microservices available in processed dataset." />
        ) : (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Service ID (msname)</th>
                    <th>Samples</th>
                    <th>Instances</th>
                    <th>CPU Mean</th>
                    <th>CPU P95</th>
                    <th>Mem Mean</th>
                    <th>Mem P95</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {servicesPage.services.map((svc) => (
                    <tr key={svc.service_id}>
                      <td className="mono" title={svc.service_id}>{svc.service_id.slice(0, 14)}…</td>
                      <td>{svc.sample_count}</td>
                      <td>{svc.unique_instances}</td>
                      <td>{svc.cpu_utilization.mean?.toFixed(4) ?? '—'}</td>
                      <td>{svc.cpu_utilization.p95?.toFixed(4) ?? '—'}</td>
                      <td>{svc.memory_utilization.mean?.toFixed(4) ?? '—'}</td>
                      <td>{svc.memory_utilization.p95?.toFixed(4) ?? '—'}</td>
                      <td>
                        <button className="btn" onClick={() => void inspectService(svc.service_id)}>
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="row-gap" style={{ justifyContent: 'space-between', marginTop: 12 }}>
              <span className="small text-muted">
                Page {servicesPage.page} of {servicesPage.total_pages}
              </span>
              <div className="row-gap">
                <button
                  className="btn"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft size={14} /> Prev
                </button>
                <button
                  className="btn"
                  disabled={page >= servicesPage.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next <ChevronRight size={14} />
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {detailLoading && <LoadingState label="Loading service details..." />}
      {detail && (
        <div className="card mb-16">
          <div className="card-title">
            <span>Service Detail: <code className="mono">{detail.service.service_id}</code></span>
            <button className="btn" onClick={() => setDetail(null)}>Close</button>
          </div>
          <div className="kpi-grid">
            <div>
              <div className="kpi-label">Samples / Instances / Nodes</div>
              <div>{detail.service.sample_count} / {detail.service.unique_instances} / {detail.service.unique_nodes}</div>
            </div>
            <div>
              <div className="kpi-label">CPU Mean / P95</div>
              <div>{detail.service.cpu_utilization.mean?.toFixed(4) ?? '—'} / {detail.service.cpu_utilization.p95?.toFixed(4) ?? '—'}</div>
            </div>
            <div>
              <div className="kpi-label">Memory Mean / P95</div>
              <div>{detail.service.memory_utilization.mean?.toFixed(4) ?? '—'} / {detail.service.memory_utilization.p95?.toFixed(4) ?? '—'}</div>
            </div>
            <div>
              <div className="kpi-label">Relative Window (ms)</div>
              <div className="mono">{detail.service.first_timestamp_ms ?? '—'} → {detail.service.last_timestamp_ms ?? '—'}</div>
            </div>
          </div>
        </div>
      )}

      {findings && (
        <div className="card">
          <h3 className="card-title">
            <span>Ranked Operational Findings ({findings.total_findings})</span>
            <ProvenanceBadge provenance="historical_production" />
          </h3>
          <p className="small text-muted" style={{ marginTop: 0 }}>{findings.note}</p>
          {findings.findings.length === 0 ? (
            <EmptyState message="No findings triggered under current thresholds." />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Service</th>
                    <th>Category</th>
                    <th>Severity</th>
                    <th>Measured Fact</th>
                    <th>Heuristic Observation</th>
                  </tr>
                </thead>
                <tbody>
                  {findings.findings.map((f) => (
                    <tr key={`${f.rank}-${f.service_id}-${f.category}`}>
                      <td>{f.rank}</td>
                      <td className="mono" title={f.service_id}>{f.service_id.slice(0, 12)}…</td>
                      <td><span className="badge badge-muted">{f.category}</span></td>
                      <td>
                        <span className={`badge ${f.severity === 'high' ? 'badge-error' : f.severity === 'medium' ? 'badge-warn' : 'badge-muted'}`}>
                          {f.severity}
                        </span>
                      </td>
                      <td>{f.measured_fact}</td>
                      <td className="text-muted">{f.heuristic_observation}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
