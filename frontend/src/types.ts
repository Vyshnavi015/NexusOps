export type Provenance =
  | 'live_api'
  | 'live_telemetry'
  | 'historical_production'
  | 'test_fixture';

export type CacheStatus = 'live' | 'hit' | 'miss' | 'bypass' | 'none';
export type AvailabilityStatus = 'available' | 'partial' | 'unavailable';

export interface ProvenanceEnvelope<T> {
  source: string;
  provenance: Provenance;
  collected_at: string;
  cache_status: CacheStatus;
  source_reference: string | null;
  availability: AvailabilityStatus;
  warnings: string[];
  data: T;
}

export interface HealthPayload {
  status: string;
  app_name: string;
  app_version: string;
  environment: string;
  database_status: string;
  database_path: string;
  github_token_configured: boolean;
}

export interface LatestCommitMetadata {
  sha: string;
  message: string | null;
  author_name: string | null;
  author_date: string | null;
  html_url: string | null;
}

export interface GitHubRepoMetadata {
  name: string;
  owner: string;
  full_name: string;
  description: string | null;
  primary_language: string | null;
  default_branch: string | null;
  visibility: string | null;
  stars: number | null;
  forks: number | null;
  open_issues_count: number | null;
  created_at: string | null;
  updated_at: string | null;
  latest_commit: LatestCommitMetadata | null;
}

export interface ServiceRecord {
  id: string;
  name: string;
  description: string | null;
  github_repo_url: string;
  repo_owner: string;
  repo_name: string;
  health_url: string | null;
  registered_at: string;
  updated_at: string;
  last_synced_at: string | null;
  metadata_status: string;
  metadata_error: string | null;
  metadata_source: string | null;
  metadata_provenance: Provenance | null;
  repository_metadata: GitHubRepoMetadata | null;
}

export interface ServiceListPayload {
  services: ServiceRecord[];
  count: number;
}

export interface ServiceSyncResult {
  service: ServiceRecord;
  synced: boolean;
  cache_status: CacheStatus;
  availability: AvailabilityStatus;
  error: string | null;
}

export interface ServiceCreateInput {
  name: string;
  description?: string | null;
  github_repo_url: string;
  health_url?: string | null;
}

export interface ServiceUpdateInput {
  name?: string;
  description?: string | null;
  github_repo_url?: string;
  health_url?: string | null;
}

export interface UnavailableMetric {
  metric: string;
  status: string;
  reason: string;
}

export interface DistributionStats {
  count: number;
  missing_count: number;
  unit: string;
  mean: number | null;
  median: number | null;
  std: number | null;
  min: number | null;
  max: number | null;
  p50: number | null;
  p90: number | null;
  p95: number | null;
  p99: number | null;
}

export interface TimeTrendPoint {
  timestamp_ms: number;
  elapsed_minutes: number;
  sample_count: number;
  unique_services: number;
  cpu_mean: number | null;
  cpu_p95: number | null;
  memory_mean: number | null;
  memory_p95: number | null;
}

export interface DatasetManifest {
  dataset_name: string;
  dataset_version: string;
  official_source_url: string;
  download_url: string;
  acquisition_timestamp: string;
  original_file_name: string;
  extracted_csv_file: string;
  compressed_bytes_downloaded: number;
  extracted_bytes: number;
  sha256_checksum: string;
  original_record_count_note: string;
  acquired_record_count: number;
  processed_record_count: number;
  duplicate_rows_removed: number;
  invalid_rows_flagged: number;
  columns: string[];
  measurement_units: Record<string, string>;
  collection_period: string;
  sampling_method: string;
  sampling_limitations: string;
  missing_value_counts: Record<string, number>;
  license_info: string;
  citation: string;
  provenance: string;
}

export interface AnalyticsSummary {
  record_count: number;
  unique_services: number;
  unique_instances: number;
  unique_nodes: number;
  timestamp_range_ms: { min: number; max: number } | null;
  elapsed_minutes_span: number | null;
  measurement_units: Record<string, string>;
  cpu_utilization: DistributionStats;
  memory_utilization: DistributionStats;
  utilization_trend: TimeTrendPoint[];
  unsupported_metrics: UnavailableMetric[];
  findings_counts: Record<string, number>;
}

export interface ServiceUtilizationSummary {
  service_id: string;
  sample_count: number;
  unique_instances: number;
  unique_nodes: number;
  first_timestamp_ms: number | null;
  last_timestamp_ms: number | null;
  cpu_utilization: DistributionStats;
  memory_utilization: DistributionStats;
  unsupported_metrics: UnavailableMetric[];
}

export interface ServiceAnalyticsList {
  services: ServiceUtilizationSummary[];
  total_services: number;
  page: number;
  page_size: number;
  total_pages: number;
  sort_by: string;
  order: string;
}

export interface PerformanceFinding {
  rank: number;
  service_id: string;
  category: string;
  severity: string;
  score: number;
  measured_fact: string;
  heuristic_observation: string;
  evidence: Record<string, unknown>;
}

export interface ServiceAnalyticsDetail {
  service: ServiceUtilizationSummary;
  utilization_trend: TimeTrendPoint[];
  findings: PerformanceFinding[];
}

export interface FindingsPayload {
  thresholds_used: Record<string, number>;
  findings: PerformanceFinding[];
  total_findings: number;
  note: string;
}

export interface LatencySummary {
  observation_count: number;
  total_duration_seconds: number;
  mean_duration_ms: number | null;
  max_duration_ms: number | null;
  unit: string;
  window_type: string;
}

export interface TrafficBreakdown {
  total_requests: number;
  error_requests_4xx: number;
  error_requests_5xx: number;
  status_class_counts: Record<string, number>;
  latency: LatencySummary;
  window_type: string;
}

export interface RouteMetric {
  method: string;
  route: string;
  status_class: string;
  count: number;
}

export interface ProcessMetrics {
  available: boolean;
  status: string;
  cpu_percent: number | null;
  memory_rss_bytes: number | null;
  memory_rss_mb: number | null;
  memory_percent: number | null;
  thread_count: number | null;
  reason: string | null;
  window_type: string;
}

export interface MonitoringSummary {
  uptime_seconds: number;
  started_at: string;
  database_status: string;
  business_traffic: TrafficBreakdown;
  monitoring_traffic: TrafficBreakdown;
  route_counts: RouteMetric[];
  process_metrics: ProcessMetrics;
  metric_semantics: Record<string, string>;
  prometheus_endpoint: string;
}

export interface AgentExecutionStep {
  step: string;
  status: string;
  duration_ms: number;
  detail: string | null;
}

export interface AssistantQueryResponse {
  query: string;
  selected_workflow: string;
  llm_mode: string;
  llm_provider: string;
  llm_calls_made: number;
  summary: string;
  findings: string[];
  evidence: Record<string, unknown>;
  recommendations: string[];
  limitations: string[];
  provenances: string[];
  execution_trace: AgentExecutionStep[];
  total_duration_ms: number;
}

export interface TemplateDescriptor {
  id: 'python-fastapi' | 'nodejs-app' | 'react-static';
  name: string;
  description: string;
  default_port: number;
  health_path: string;
  artifacts: string[];
}

export interface DeploymentArtifactBundle {
  dockerfile: string;
  docker_compose: string;
  github_actions_ci: string;
}

export interface DeploymentRequestInput {
  template_id: 'python-fastapi' | 'nodejs-app' | 'react-static';
  service_name: string;
  environment: 'development' | 'staging' | 'production';
  port: number;
  health_path: string;
  replicas: number;
}

export interface DeploymentPlanPreview {
  request: DeploymentRequestInput;
  steps: string[];
  artifacts: DeploymentArtifactBundle;
  execution_note: string;
}

export interface DeploymentRecord {
  id: string;
  template_id: string;
  service_name: string;
  environment: string;
  port: number;
  health_path: string;
  replicas: number;
  status: string;
  approved: boolean;
  approved_at: string | null;
  execution_note: string;
  created_at: string;
  updated_at: string;
  artifacts: DeploymentArtifactBundle;
}
