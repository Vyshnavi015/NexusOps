import { type FormEvent, useState } from 'react';
import { Bot, Send } from 'lucide-react';
import { api } from '../api';
import { ProvenanceBadge } from '../components/ProvenanceBadge';
import { ErrorState, LoadingState } from '../components/StatusViews';
import type { AssistantQueryResponse } from '../types';

const SUGGESTIONS = [
  'Check live platform health, database status, and registered GitHub services.',
  'Analyze historical Alibaba 2021 CPU and memory utilization and findings.',
  'Give me a combined operational assessment of live platform health and historical workload patterns.',
];

export function AssistantPage() {
  const [query, setQuery] = useState(SUGGESTIONS[2]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AssistantQueryResponse | null>(null);

  const runQuery = async (text: string) => {
    setLoading(true);
    setError(null);
    try {
      const env = await api.queryAssistant(text.trim());
      setResult(env.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assistant query failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    void runQuery(query);
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="row-gap">
            <h2>AI Operations Assistant</h2>
            <span className="badge badge-api">LangGraph + A2A + MCP (Read-Only)</span>
          </div>
          <p className="page-subtitle">
            Natural-language queries routed through a bounded 5-node LangGraph StateGraph to live A2A specialist agents.
          </p>
        </div>
      </div>

      <div className="card mb-16">
        <form onSubmit={handleSubmit}>
          <div className="field mb-16">
            <label htmlFor="assistant-query">Ask NexusOps (read-only)</label>
            <input
              id="assistant-query"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about live platform health, GitHub catalog, or Alibaba 2021 historical resources..."
            />
          </div>
          <div className="row-gap" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
            <div className="row-gap" style={{ flexWrap: 'wrap' }}>
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="btn small"
                  onClick={() => {
                    setQuery(s);
                    void runQuery(s);
                  }}
                >
                  {s.slice(0, 42)}…
                </button>
              ))}
            </div>
            <button className="btn btn-primary" type="submit" disabled={loading || !query.trim()}>
              <Send size={14} />
              {loading ? 'Running...' : 'Ask Assistant'}
            </button>
          </div>
        </form>
      </div>

      {loading && <LoadingState label="Running LangGraph → A2A → MCP workflow..." />}
      {error && <ErrorState message={error} />}

      {result && (
        <div className="stack-sm" style={{ gap: 16 }}>
          <div className="card">
            <div className="card-title" style={{ flexWrap: 'wrap' }}>
              <span className="row-gap">
                <Bot size={16} />
                Workflow: <code className="mono">{result.selected_workflow}</code>
              </span>
              <span className="row-gap">
                <span className="badge badge-muted">LLM mode: {result.llm_mode}</span>
                <span className="badge badge-muted">LLM calls: {result.llm_calls_made}</span>
                <span className="badge badge-muted">{result.total_duration_ms.toFixed(0)} ms</span>
              </span>
            </div>
            <p style={{ marginTop: 0 }}>{result.summary}</p>
            <div className="row-gap" style={{ flexWrap: 'wrap' }}>
              {result.provenances.map((p) => (
                <ProvenanceBadge key={p} provenance={p} />
              ))}
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <h3 className="card-title">Findings &amp; Recommendations</h3>
              <ul className="small" style={{ margin: '0 0 12px 18px', padding: 0 }}>
                {result.findings.length === 0 ? (
                  <li className="text-muted">No verified findings returned.</li>
                ) : (
                  result.findings.map((f, i) => <li key={i} style={{ marginBottom: 6 }}>{f}</li>)
                )}
              </ul>
              <div className="kpi-label">Recommendations</div>
              <ul className="small text-muted" style={{ margin: '4px 0 0 18px', padding: 0 }}>
                {result.recommendations.map((r, i) => <li key={i}>{r}</li>)}
              </ul>
            </div>

            <div className="card">
              <h3 className="card-title">Agent Execution Trace</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Step</th>
                      <th>Status</th>
                      <th>Duration</th>
                      <th>Detail</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.execution_trace.map((step) => (
                      <tr key={step.step}>
                        <td className="mono">{step.step}</td>
                        <td><span className="badge badge-muted">{step.status}</span></td>
                        <td className="mono">{step.duration_ms.toFixed(1)} ms</td>
                        <td className="small text-muted">{step.detail ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {result.limitations.length > 0 && (
            <div className="state-box state-warn small">
              <strong>Limitations:</strong>
              <ul style={{ margin: '6px 0 0 18px', padding: 0 }}>
                {result.limitations.map((l, i) => <li key={i}>{l}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
