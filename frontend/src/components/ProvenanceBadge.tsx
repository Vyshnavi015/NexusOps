import type { CacheStatus, Provenance } from '../types';

export function ProvenanceBadge({
  provenance,
  source,
  cacheStatus,
}: {
  provenance: Provenance | string;
  source?: string;
  cacheStatus?: CacheStatus;
}) {
  let cls = 'badge badge-muted';
  let label = provenance;
  if (provenance === 'live_telemetry') {
    cls = 'badge badge-live';
    label = 'Live Telemetry';
  } else if (provenance === 'live_api') {
    cls = 'badge badge-api';
    label = 'Live API';
  } else if (provenance === 'historical_production') {
    cls = 'badge badge-historical';
    label = 'Historical Production';
  } else if (provenance === 'test_fixture') {
    cls = 'badge badge-warn';
    label = 'Test Fixture';
  }

  return (
    <span className="row-gap" style={{ gap: 6 }}>
      <span className={cls} title={source ? `Source: ${source}` : undefined}>
        {label}
      </span>
      {cacheStatus && cacheStatus !== 'none' && (
        <span className="badge badge-muted">cache: {cacheStatus}</span>
      )}
    </span>
  );
}
