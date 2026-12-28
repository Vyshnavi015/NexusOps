import type {
  AnalyticsSummary,
  AssistantQueryResponse,
  DatasetManifest,
  DeploymentPlanPreview,
  DeploymentRecord,
  DeploymentRequestInput,
  FindingsPayload,
  HealthPayload,
  MonitoringSummary,
  ProvenanceEnvelope,
  ServiceAnalyticsDetail,
  ServiceAnalyticsList,
  ServiceCreateInput,
  ServiceListPayload,
  ServiceRecord,
  ServiceSyncResult,
  ServiceUpdateInput,
  TemplateDescriptor,
} from './types';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let code = 'http_error';
    let message = `Request failed (HTTP ${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.error) {
        code = errBody.error.code || code;
        message = errBody.error.message || message;
      }
    } catch {
      // Keep fallback status message
    }
    throw new ApiError(response.status, code, message);
  }

  return response.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<ProvenanceEnvelope<HealthPayload>>('/health'),

  listServices: () =>
    request<ProvenanceEnvelope<ServiceListPayload>>('/api/v1/services'),

  createService: (payload: ServiceCreateInput) =>
    request<ProvenanceEnvelope<ServiceRecord>>('/api/v1/services', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateService: (serviceId: string, payload: ServiceUpdateInput) =>
    request<ProvenanceEnvelope<ServiceRecord>>(
      `/api/v1/services/${encodeURIComponent(serviceId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    ),

  deleteService: (serviceId: string) =>
    request<ProvenanceEnvelope<ServiceRecord>>(
      `/api/v1/services/${encodeURIComponent(serviceId)}`,
      { method: 'DELETE' },
    ),

  syncService: (serviceId: string, force = false) =>
    request<ProvenanceEnvelope<ServiceSyncResult>>(
      `/api/v1/services/${encodeURIComponent(serviceId)}/sync${force ? '?force=true' : ''}`,
      { method: 'POST' },
    ),

  getDatasetManifest: () =>
    request<ProvenanceEnvelope<DatasetManifest>>('/api/v1/analytics/dataset'),

  getAnalyticsSummary: () =>
    request<ProvenanceEnvelope<AnalyticsSummary>>('/api/v1/analytics/summary'),

  listAnalyticsServices: (params: {
    page: number;
    pageSize: number;
    sortBy: string;
    order: 'asc' | 'desc';
  }) =>
    request<ProvenanceEnvelope<ServiceAnalyticsList>>(
      `/api/v1/analytics/services?page=${params.page}&page_size=${params.pageSize}&sort_by=${params.sortBy}&order=${params.order}`,
    ),

  getAnalyticsServiceDetail: (serviceId: string) =>
    request<ProvenanceEnvelope<ServiceAnalyticsDetail>>(
      `/api/v1/analytics/services/${encodeURIComponent(serviceId)}`,
    ),

  getFindings: (limit = 25) =>
    request<ProvenanceEnvelope<FindingsPayload>>(
      `/api/v1/analytics/findings?limit=${limit}`,
    ),

  getMonitoringSummary: () =>
    request<ProvenanceEnvelope<MonitoringSummary>>('/api/v1/monitoring/summary'),

  queryAssistant: (query: string) =>
    request<ProvenanceEnvelope<AssistantQueryResponse>>('/api/v1/assistant/query', {
      method: 'POST',
      body: JSON.stringify({ query }),
    }),

  listTemplates: () =>
    request<ProvenanceEnvelope<TemplateDescriptor[]>>('/api/v1/templates'),

  previewDeployment: (payload: DeploymentRequestInput) =>
    request<ProvenanceEnvelope<DeploymentPlanPreview>>('/api/v1/deployments/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listDeployments: () =>
    request<ProvenanceEnvelope<DeploymentRecord[]>>('/api/v1/deployments'),

  createDeployment: (payload: DeploymentRequestInput) =>
    request<ProvenanceEnvelope<DeploymentRecord>>('/api/v1/deployments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  approveDeployment: (deploymentId: string) =>
    request<ProvenanceEnvelope<DeploymentRecord>>(
      `/api/v1/deployments/${encodeURIComponent(deploymentId)}/approve`,
      { method: 'POST' },
    ),
};
