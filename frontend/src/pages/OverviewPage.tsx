import { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { api } from '../api';
import { ProvenanceBadge } from '../components/ProvenanceBadge';
import { ErrorState, LoadingState } from '../components/StatusViews';
import type { AnalyticsSummary, HealthPayload, ProvenanceEnvelope } from '../types';

export function OverviewPage() {
  const [loading, setLoading] = useState(true);
  const [health, setHealth] = useState<ProvenanceEnvelope<HealthPayload> | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [serviceCount, setServiceCount] = useState<number | null>(null);
  const [serviceError, setServiceError] = useState<string | null>(null);
  const [summary, setSummary] = useState<ProvenanceEnvelope<AnalyticsSummary> | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setHealthError(null);
    setServiceError(null);
    setSummaryError(null);

    const [hRes, sRes, aRes] = await Promise.allSettled([
      api.getHealth(),
      api.listServices(),
      api.getAnalyticsSummary(),
    ]);

    if (hRes.status === 'fulfilled') {
      setHealth(hRes.value);
    } else {
      setHealth(null);
      setHealthError(hRes.reason?.message || 'Backend health endpoint unreachable.');
    }

    if (sRes.status === 'fulfilled') {
      setServiceCount(sRes.value.data.count);
    } else {
      setServiceCount(null);
      setServiceError(sRes.reason?.message || 'Service catalog unavailable.');
    }

    if (aRes.status === 'fulfilled') {
      setSummary(aRes.value);
    } else {
      setSummary(null);
      setSummaryError(aRes.reason?.message || 'Historical dataset analytics unavailable.');
    }

    setLoading(false);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const findingsTotal = summary
    ? Object.values(summary.data.findings_counts).reduce((acc, v) => acc + v, 0)
    : null;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Platform Overview</h2>
          <p className="page-subtitle">
            Unified view of live NexusOps backend health, catalog state, and Alibaba 2021 historical production analytics.
          </p>
        </div>
        <button className="btn" onClick={() => void load()} disabled={loading}>
          <RefreshCw size={15} />
          Refresh
        </button>
      </div>

      {loading && <LoadingState label="Fetching live backend and historical analytics..." />}
      {healthError && <ErrorState message={`Backend unavailable: ${healthError}`} onRetry={() => void load()} />}
      {serviceError && <ErrorState message={`Service catalog error: ${serviceError}`} />}
      {summaryError && <ErrorState message={`Analytics unavailable: ${summaryError}`} />}

      <div className="kpi-grid">
        <div className="card">
          <div className="kpi-label">Backend Health</div>
          <div className="kpi-value">
            {health ? health.data.status.toUpperCase() : 'UNAVAILABLE'}
          </div>
          <div className="kpi-meta stack-sm">
            <span>DB: {health ? health.data.database_status : 'unknown'}</span>
            {health && (
              <ProvenanceBadge
                provenance={health.provenance}
                source={health.source}
                cacheStatus={health.cache_status}
              />
            )}
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Registered Services</div>
          <div className="kpi-value">{serviceCount !== null ? serviceCount : '—'}</div>
          <div className="kpi-meta stack-sm">
            <span>SQLite catalog count</span>
            <ProvenanceBadge provenance="live_telemetry" source="sqlite_catalog" />
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Historical Dataset Records</div>
          <div className="kpi-value">
            {summary ? summary.data.record_count.toLocaleString() : '—'}
          </div>
          <div className="kpi-meta stack-sm">
            <span>Alibaba Microservices 2021</span>
            {summary && (
              <ProvenanceBadge
                provenance={summary.provenance}
                source={summary.source}
                cacheStatus={summary.cache_status}
              />
            )}
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Unique Microservices</div>
          <div className="kpi-value">
            {summary ? summary.data.unique_services.toLocaleString() : '—'}
          </div>
          <div className="kpi-meta stack-sm">
            <span>
              {summary
                ? `${summary.data.unique_instances.toLocaleString()} instances · ${summary.data.unique_nodes.toLocaleString()} nodes`
                : 'No dataset summary'}
            </span>
            <ProvenanceBadge provenance="historical_production" source="alibaba_2021" />
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Mean CPU Utilization</div>
          <div className="kpi-value">
            {summary?.data.cpu_utilization.mean != null
              ? `${(summary.data.cpu_utilization.mean * 100).toFixed(2)}%`
              : '—'}
          </div>
          <div className="kpi-meta stack-sm">
            <span>Historical ratio (fraction of allocated CPU)</span>
            <ProvenanceBadge provenance="historical_production" />
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Mean Memory Utilization</div>
          <div className="kpi-value">
            {summary?.data.memory_utilization.mean != null
              ? `${(summary.data.memory_utilization.mean * 100).toFixed(2)}%`
              : '—'}
          </div>
          <div className="kpi-meta stack-sm">
            <span>Historical ratio (fraction of allocated memory)</span>
            <ProvenanceBadge provenance="historical_production" />
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Operational Findings</div>
          <div className="kpi-value">{findingsTotal !== null ? findingsTotal : '—'}</div>
          <div className="kpi-meta stack-sm">
            <span>
              {summary
                ? `High: ${summary.data.findings_counts.high_utilization ?? 0} · Low: ${summary.data.findings_counts.low_utilization ?? 0} · Anomaly: ${summary.data.findings_counts.statistical_anomaly ?? 0}`
                : 'No findings loaded'}
            </span>
            <ProvenanceBadge provenance="historical_production" />
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Backend Availability</div>
          <div className="kpi-value">{health ? 'Online' : 'Offline'}</div>
          <div className="kpi-meta stack-sm">
            <span>
              {health ? `v${health.data.app_version} (${health.data.environment})` : 'Check uvicorn on :8000'}
            </span>
            {health && <span className="small text-muted">Checked: {health.collected_at}</span>}
          </div>
        </div>
      </div>

      <div className="card">
        <h3 className="card-title">Data Sources &amp; Provenance</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Source</th>
                <th>Provenance</th>
                <th>Collection Timestamp</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>NexusOps Backend &amp; SQLite (<code>/health</code>)</td>
                <td><ProvenanceBadge provenance={health?.provenance ?? 'live_telemetry'} /></td>
                <td className="mono">{health?.collected_at ?? '—'}</td>
                <td>{health ? health.availability : 'unavailable'}</td>
              </tr>
              <tr>
                <td>Alibaba Cluster Trace Microservices v2021</td>
                <td><ProvenanceBadge provenance={summary?.provenance ?? 'historical_production'} /></td>
                <td className="mono">{summary?.collected_at ?? '—'}</td>
                <td>{summary ? summary.availability : 'unavailable'}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
