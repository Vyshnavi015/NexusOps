import { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { api } from '../api';
import { ProvenanceBadge } from '../components/ProvenanceBadge';
import { ErrorState, LoadingState } from '../components/StatusViews';
import type { MonitoringSummary, ProvenanceEnvelope } from '../types';

function formatUptime(seconds: number): string {
  const s = Math.floor(seconds);
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  return `${hrs}h ${mins}m ${rem}s`;
}

export function LiveMonitoringPage() {
  const [env, setEnv] = useState<ProvenanceEnvelope<MonitoringSummary> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pollSeconds, setPollSeconds] = useState<number>(10);

  const load = useCallback(async () => {
    setError(null);
    try {
      const result = await api.getMonitoringSummary();
      setEnv(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Monitoring endpoint unavailable.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (pollSeconds <= 0) return;
    const timer = window.setInterval(() => {
      void load();
    }, pollSeconds * 1000);
    return () => window.clearInterval(timer);
  }, [pollSeconds, load]);

  const data = env?.data;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="row-gap">
            <h2>Live Monitoring</h2>
            <ProvenanceBadge
              provenance={env?.provenance ?? 'live_telemetry'}
              source={env?.source ?? 'nexusops_backend_metrics'}
              cacheStatus={env?.cache_status}
            />
          </div>
          <p className="page-subtitle">
            Real-time NexusOps backend telemetry. Polling requests are tracked separately from business API traffic.
          </p>
        </div>
        <div className="toolbar">
          <select
            aria-label="Polling interval"
            value={pollSeconds}
            onChange={(e) => setPollSeconds(Number(e.target.value))}
            style={{ padding: '7px 10px', borderRadius: 7, background: '#0e192d', color: '#e6eefc', border: '1px solid #1e3154' }}
          >
            <option value={0}>Polling: Off</option>
            <option value={5}>Polling: 5s</option>
            <option value={10}>Polling: 10s</option>
            <option value={30}>Polling: 30s</option>
          </select>
          <button className="btn" onClick={() => void load()}>
            <RefreshCw size={15} />
            Refresh
          </button>
          <a className="btn" href="/metrics" target="_blank" rel="noreferrer">
            Prometheus /metrics
          </a>
        </div>
      </div>

      {loading && <LoadingState label="Loading live backend telemetry..." />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {data && (
        <>
          <div className="kpi-grid">
            <div className="card">
              <div className="kpi-label">Backend Uptime</div>
              <div className="kpi-value">{formatUptime(data.uptime_seconds)}</div>
              <div className="kpi-meta mono">Started: {data.started_at}</div>
            </div>

            <div className="card">
              <div className="kpi-label">Business Requests</div>
              <div className="kpi-value">{data.business_traffic.total_requests}</div>
              <div className="kpi-meta">Cumulative (excludes polling)</div>
            </div>

            <div className="card">
              <div className="kpi-label">Mean / Max Latency</div>
              <div className="kpi-value">
                {data.business_traffic.latency.mean_duration_ms != null
                  ? `${data.business_traffic.latency.mean_duration_ms.toFixed(1)} ms`
                  : '—'}
              </div>
              <div className="kpi-meta">
                Max:{' '}
                {data.business_traffic.latency.max_duration_ms != null
                  ? `${data.business_traffic.latency.max_duration_ms.toFixed(1)} ms`
                  : '—'}
              </div>
            </div>

            <div className="card">
              <div className="kpi-label">HTTP Errors (4xx / 5xx)</div>
              <div className="kpi-value">
                {data.business_traffic.error_requests_4xx} / {data.business_traffic.error_requests_5xx}
              </div>
              <div className="kpi-meta">Business traffic only</div>
            </div>

            <div className="card">
              <div className="kpi-label">Database Health</div>
              <div className="kpi-value" style={{ color: data.database_status === 'healthy' ? 'var(--green)' : 'var(--red)' }}>
                {data.database_status}
              </div>
              <div className="kpi-meta">Instantaneous SQLite check</div>
            </div>

            <div className="card">
              <div className="kpi-label">Process CPU / Memory</div>
              <div className="kpi-value">
                {data.process_metrics.available
                  ? `${data.process_metrics.memory_rss_mb ?? '—'} MB`
                  : 'Unavailable'}
              </div>
              <div className="kpi-meta">
                {data.process_metrics.available
                  ? `CPU: ${data.process_metrics.cpu_percent ?? 0}% · Threads: ${data.process_metrics.thread_count ?? '—'}`
                  : data.process_metrics.reason ?? 'Process metrics unsupported'}
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <h3 className="card-title">Business Traffic by Route (Bounded Labels)</h3>
              {data.route_counts.length === 0 ? (
                <div className="small text-muted">No business requests recorded since process start.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Method</th>
                        <th>Route Template</th>
                        <th>Status</th>
                        <th>Count</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.route_counts.map((r) => (
                        <tr key={`${r.method}-${r.route}-${r.status_class}`}>
                          <td className="mono">{r.method}</td>
                          <td className="mono">{r.route}</td>
                          <td><span className="badge badge-muted">{r.status_class}</span></td>
                          <td>{r.count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="card">
              <h3 className="card-title">Metric Semantics &amp; Polling Separation</h3>
              <div className="small text-muted mb-16">
                Monitoring/polling requests recorded separately:{' '}
                <strong>{data.monitoring_traffic.total_requests}</strong>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th>Window / Type</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.metric_semantics).map(([k, v]) => (
                      <tr key={k}>
                        <td className="mono">{k}</td>
                        <td className="text-muted">{v}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
