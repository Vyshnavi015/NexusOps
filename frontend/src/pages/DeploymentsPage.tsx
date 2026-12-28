import { type FormEvent, useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Eye, Plus, RefreshCw } from 'lucide-react';
import { api } from '../api';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusViews';
import type {
  DeploymentPlanPreview,
  DeploymentRecord,
  TemplateDescriptor,
} from '../types';

export function DeploymentsPage() {
  const [templates, setTemplates] = useState<TemplateDescriptor[]>([]);
  const [deployments, setDeployments] = useState<DeploymentRecord[]>([]);
  const [preview, setPreview] = useState<DeploymentPlanPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [templateId, setTemplateId] = useState<'python-fastapi' | 'nodejs-app' | 'react-static'>('python-fastapi');
  const [serviceName, setServiceName] = useState('my-service');
  const [environment, setEnvironment] = useState<'development' | 'staging' | 'production'>('development');
  const [port, setPort] = useState(8000);
  const [healthPath, setHealthPath] = useState('/health');
  const [replicas, setReplicas] = useState(1);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [tEnv, dEnv] = await Promise.all([api.listTemplates(), api.listDeployments()]);
      setTemplates(tEnv.data);
      setDeployments(dEnv.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load templates/deployments.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const currentPayload = {
    template_id: templateId,
    service_name: serviceName.trim(),
    environment,
    port: Number(port),
    health_path: healthPath.trim(),
    replicas: Number(replicas),
  };

  const handlePreview = async () => {
    setError(null);
    setNotice(null);
    try {
      const env = await api.previewDeployment(currentPayload);
      setPreview(env.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Preview failed.');
    }
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const env = await api.createDeployment(currentPayload);
      setNotice(`Created deployment request "${env.data.service_name}" (status: ${env.data.status}).`);
      setPreview(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create deployment request.');
    }
  };

  const handleApprove = async (id: string) => {
    setError(null);
    setNotice(null);
    try {
      const env = await api.approveDeployment(id);
      setNotice(`Approved "${env.data.service_name}" — status: ${env.data.status} (artifacts ready; Docker unavailable).`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval failed.');
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>Self-Service Deployment</h2>
          <p className="page-subtitle">
            Generate validated Dockerfile, Compose, and GitHub Actions artifacts from golden-path templates with explicit approval.
          </p>
        </div>
        <button className="btn" onClick={() => void load()} disabled={loading}>
          <RefreshCw size={15} />
          Refresh
        </button>
      </div>

      <div className="state-box state-warn small mb-16">
        <strong>Artifacts Only:</strong> Docker is not installed locally. Approving a request stores validated configuration artifacts in SQLite without executing container deployments.
      </div>

      {error && <ErrorState message={error} />}
      {notice && <div className="state-box mb-16">{notice}</div>}

      <div className="card mb-16">
        <h3 className="card-title">Golden-Path Configuration</h3>
        <form onSubmit={(e) => void handleCreate(e)}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="tpl-id">Template</label>
              <select
                id="tpl-id"
                value={templateId}
                onChange={(e) => {
                  const id = e.target.value as 'python-fastapi' | 'nodejs-app' | 'react-static';
                  setTemplateId(id);
                  const found = templates.find((t) => t.id === id);
                  if (found) {
                    setPort(found.default_port);
                    setHealthPath(found.health_path);
                  }
                }}
              >
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="dep-name">Service Name (lowercase kebab-case)</label>
              <input id="dep-name" required value={serviceName} onChange={(e) => setServiceName(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="dep-env">Environment</label>
              <select id="dep-env" value={environment} onChange={(e) => setEnvironment(e.target.value as 'development' | 'staging' | 'production')}>
                <option value="development">development</option>
                <option value="staging">staging</option>
                <option value="production">production</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="dep-port">Port (1024–65535)</label>
              <input id="dep-port" type="number" min={1024} max={65535} value={port} onChange={(e) => setPort(Number(e.target.value))} />
            </div>
            <div className="field">
              <label htmlFor="dep-health">Health Path</label>
              <input id="dep-health" value={healthPath} onChange={(e) => setHealthPath(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="dep-replicas">Replicas (1–10)</label>
              <input id="dep-replicas" type="number" min={1} max={10} value={replicas} onChange={(e) => setReplicas(Number(e.target.value))} />
            </div>
          </div>
          <div className="row-gap">
            <button className="btn" type="button" onClick={() => void handlePreview()}>
              <Eye size={14} /> Preview Plan
            </button>
            <button className="btn btn-primary" type="submit">
              <Plus size={14} /> Create Request
            </button>
          </div>
        </form>
      </div>

      {preview && (
        <div className="card mb-16">
          <h3 className="card-title">Deployment Plan Preview</h3>
          <ol className="small" style={{ margin: '0 0 12px 18px', padding: 0 }}>
            {preview.steps.map((s, i) => <li key={i}>{s}</li>)}
          </ol>
          <div className="grid-2">
            <div>
              <div className="kpi-label">Dockerfile</div>
              <pre className="state-box mono small" style={{ overflowX: 'auto', margin: 0 }}>{preview.artifacts.dockerfile}</pre>
            </div>
            <div>
              <div className="kpi-label">docker-compose.yml</div>
              <pre className="state-box mono small" style={{ overflowX: 'auto', margin: 0 }}>{preview.artifacts.docker_compose}</pre>
            </div>
          </div>
        </div>
      )}

      <div className="card">
        <h3 className="card-title">Deployment Request History ({deployments.length})</h3>
        {loading ? (
          <LoadingState label="Loading deployment history..." />
        ) : deployments.length === 0 ? (
          <EmptyState message="No deployment requests created yet." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Template</th>
                  <th>Env</th>
                  <th>Port</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {deployments.map((d) => (
                  <tr key={d.id}>
                    <td className="mono">{d.service_name}</td>
                    <td>{d.template_id}</td>
                    <td>{d.environment}</td>
                    <td className="mono">{d.port}</td>
                    <td>
                      <span className={`badge ${d.approved ? 'badge-live' : 'badge-warn'}`}>
                        {d.status}
                      </span>
                    </td>
                    <td>
                      {d.approved ? (
                        <span className="small text-muted">Approved</span>
                      ) : (
                        <button className="btn btn-primary" onClick={() => void handleApprove(d.id)}>
                          <CheckCircle2 size={14} /> Approve
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
