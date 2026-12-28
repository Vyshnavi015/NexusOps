import { type FormEvent, useCallback, useEffect, useState } from 'react';
import { Pencil, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { api } from '../api';
import { ProvenanceBadge } from '../components/ProvenanceBadge';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusViews';
import type { ServiceRecord } from '../types';

export function ServiceCatalogPage() {
  const [services, setServices] = useState<ServiceRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Create form
  const [name, setName] = useState('');
  const [githubUrl, setGithubUrl] = useState('');
  const [description, setDescription] = useState('');
  const [healthUrl, setHealthUrl] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Edit form
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [editHealthUrl, setEditHealthUrl] = useState('');

  const loadServices = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const env = await api.listServices();
      setServices(env.data.services);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load services.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadServices();
  }, [loadServices]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const env = await api.createService({
        name: name.trim(),
        github_repo_url: githubUrl.trim(),
        description: description.trim() || null,
        health_url: healthUrl.trim() || null,
      });
      setName('');
      setGithubUrl('');
      setDescription('');
      setHealthUrl('');
      setNotice(
        `Registered "${env.data.name}" (metadata: ${env.data.metadata_status}, cache: ${env.cache_status}).`,
      );
      await loadServices();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register service.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSync = async (service: ServiceRecord, force: boolean) => {
    setBusyId(service.id);
    setError(null);
    setNotice(null);
    try {
      const env = await api.syncService(service.id, force);
      setNotice(
        `Synced "${service.name}" — status: ${env.availability}, cache: ${env.cache_status}.`,
      );
      await loadServices();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sync failed.');
    } finally {
      setBusyId(null);
    }
  };

  const startEdit = (service: ServiceRecord) => {
    setEditingId(service.id);
    setEditName(service.name);
    setEditDescription(service.description ?? '');
    setEditHealthUrl(service.health_url ?? '');
  };

  const handleUpdate = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingId) return;
    setBusyId(editingId);
    setError(null);
    setNotice(null);
    try {
      await api.updateService(editingId, {
        name: editName.trim(),
        description: editDescription.trim() || null,
        health_url: editHealthUrl.trim() || null,
      });
      setEditingId(null);
      setNotice('Service updated.');
      await loadServices();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update service.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (service: ServiceRecord) => {
    const confirmed = window.confirm(
      `Delete service "${service.name}" (${service.repo_owner}/${service.repo_name}) from the catalog?`,
    );
    if (!confirmed) return;
    setBusyId(service.id);
    setError(null);
    setNotice(null);
    try {
      await api.deleteService(service.id);
      setNotice(`Deleted "${service.name}".`);
      await loadServices();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete service.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Service Catalog</h2>
          <p className="page-subtitle">
            Register public GitHub repositories and inspect real repository metadata from the official GitHub REST API.
          </p>
        </div>
        <button className="btn" onClick={() => void loadServices()} disabled={loading}>
          <RefreshCw size={15} />
          Refresh
        </button>
      </div>

      {error && <ErrorState message={error} />}
      {notice && <div className="state-box mb-16">{notice}</div>}

      <div className="card mb-16">
        <h3 className="card-title">Register GitHub Repository</h3>
        <form onSubmit={(e) => void handleCreate(e)}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="svc-name">Service Name *</label>
              <input
                id="svc-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. NexusOps Platform"
              />
            </div>
            <div className="field">
              <label htmlFor="svc-url">GitHub Repository URL *</label>
              <input
                id="svc-url"
                required
                type="url"
                value={githubUrl}
                onChange={(e) => setGithubUrl(e.target.value)}
                placeholder="https://github.com/owner/repo"
              />
            </div>
            <div className="field">
              <label htmlFor="svc-desc">Description</label>
              <input
                id="svc-desc"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Optional service description"
              />
            </div>
            <div className="field">
              <label htmlFor="svc-health">Health URL (optional, stored only)</label>
              <input
                id="svc-health"
                value={healthUrl}
                onChange={(e) => setHealthUrl(e.target.value)}
                placeholder="http://localhost:8000/health"
              />
            </div>
          </div>
          <button className="btn btn-primary" type="submit" disabled={submitting}>
            <Plus size={15} />
            {submitting ? 'Registering...' : 'Register & Sync'}
          </button>
        </form>
      </div>

      {editingId && (
        <div className="card mb-16">
          <h3 className="card-title">Edit Service</h3>
          <form onSubmit={(e) => void handleUpdate(e)}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="edit-name">Service Name *</label>
                <input
                  id="edit-name"
                  required
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="edit-desc">Description</label>
                <input
                  id="edit-desc"
                  value={editDescription}
                  onChange={(e) => setEditDescription(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="edit-health">Health URL</label>
                <input
                  id="edit-health"
                  value={editHealthUrl}
                  onChange={(e) => setEditHealthUrl(e.target.value)}
                />
              </div>
            </div>
            <div className="row-gap">
              <button className="btn btn-primary" type="submit" disabled={busyId === editingId}>
                Save Changes
              </button>
              <button className="btn" type="button" onClick={() => setEditingId(null)}>
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading registered services..." />
      ) : services.length === 0 ? (
        <EmptyState message="No services registered yet. Register a public GitHub repository above to sync live metadata." />
      ) : (
        <div className="stack-sm" style={{ gap: 14 }}>
          {services.map((svc) => {
            const meta = svc.repository_metadata;
            return (
              <div key={svc.id} className="card">
                <div className="card-title" style={{ flexWrap: 'wrap' }}>
                  <div className="row-gap">
                    <strong>{svc.name}</strong>
                    <a
                      href={svc.github_repo_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mono small"
                    >
                      {svc.repo_owner}/{svc.repo_name}
                    </a>
                    <ProvenanceBadge
                      provenance={svc.metadata_provenance ?? 'live_telemetry'}
                      source={svc.metadata_source ?? 'sqlite_catalog'}
                    />
                  </div>
                  <div className="row-gap">
                    <button
                      className="btn"
                      disabled={busyId === svc.id}
                      onClick={() => void handleSync(svc, false)}
                      title="Sync using 300s cache"
                    >
                      <RefreshCw size={14} />
                      Sync
                    </button>
                    <button
                      className="btn"
                      disabled={busyId === svc.id}
                      onClick={() => void handleSync(svc, true)}
                      title="Bypass cache and query GitHub live"
                    >
                      Force Sync
                    </button>
                    <button className="btn" onClick={() => startEdit(svc)}>
                      <Pencil size={14} />
                      Edit
                    </button>
                    <button
                      className="btn btn-danger"
                      disabled={busyId === svc.id}
                      onClick={() => void handleDelete(svc)}
                    >
                      <Trash2 size={14} />
                      Delete
                    </button>
                  </div>
                </div>

                {svc.description && <p className="small text-muted" style={{ marginTop: 0 }}>{svc.description}</p>}
                {svc.metadata_error && (
                  <div className="state-box state-warn small" style={{ padding: '10px 12px', marginBottom: 10 }}>
                    Metadata unavailable: {svc.metadata_error}
                  </div>
                )}

                <div className="kpi-grid" style={{ marginBottom: 8 }}>
                  <div>
                    <div className="kpi-label">Default Branch</div>
                    <div className="mono">{meta?.default_branch ?? 'unavailable'}</div>
                  </div>
                  <div>
                    <div className="kpi-label">Language</div>
                    <div>{meta?.primary_language ?? 'not specified'}</div>
                  </div>
                  <div>
                    <div className="kpi-label">Stars / Forks / Issues</div>
                    <div>
                      {meta
                        ? `${meta.stars ?? 0} / ${meta.forks ?? 0} / ${meta.open_issues_count ?? 0}`
                        : 'unavailable'}
                    </div>
                  </div>
                  <div>
                    <div className="kpi-label">Visibility</div>
                    <div>{meta?.visibility ?? 'unavailable'}</div>
                  </div>
                </div>

                {meta?.latest_commit && (
                  <div className="small text-muted mb-16">
                    Latest commit:{' '}
                    <code className="mono">{meta.latest_commit.sha.slice(0, 10)}</code>{' '}
                    — {meta.latest_commit.message ?? 'no message'}{' '}
                    ({meta.latest_commit.author_name ?? 'unknown'}, {meta.latest_commit.author_date ?? '—'})
                  </div>
                )}

                <div className="small text-muted row-gap" style={{ justifyContent: 'space-between' }}>
                  <span>Status: <strong>{svc.metadata_status}</strong></span>
                  <span>Last synced: <span className="mono">{svc.last_synced_at ?? 'never'}</span></span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
