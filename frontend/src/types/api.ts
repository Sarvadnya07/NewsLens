export interface APIResponse<T> {
  success: boolean;
  data: T;
  message?: string;
}

/** Opaque, short-lived browser session returned after admin-key exchange. */
export interface AdminSessionResponse {
  access_token: string;
  token_type: 'admin-session';
  expires_in_seconds: number;
}

/** Runtime readiness reported by the backend, not a static deployment claim. */
export interface ReadinessStatus {
  ready: boolean;
  database: 'connected' | 'unreachable';
  ml_model: 'loaded' | 'uninitialized';
  fact_checks_indexed: number;
  retriever: 'ready' | 'empty';
}

/** RFC 9457 Problem Details field-level failure. */
export interface ProblemFieldError {
  field: string;
  message: string;
  code?: string | null;
}

/** RFC 9457 Problem Details body returned for every API error. */
export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail?: string | null;
  instance?: string | null;
  code: string;
  request_id?: string | null;
  errors?: ProblemFieldError[] | null;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  pagination: PaginationMeta;
}

export interface Article {
  id: string;
  title: string;
  url: string;
  publisher: string;
  published_at: string;
  ingested_at: string;
  source_type: string;
  summary: string;
  language?: string;
  country?: string;
  query?: string;
  discovery_profile?: string;
  image_url?: string | null;
  relevance_score?: number;
  matching_snippet?: string | null;
  matching_fields?: string[] | null;
}

export interface IngestionQuotaTelemetry {
  provider_id: string;
  daily_requests_used: number;
  daily_requests_budget: number;
  rolling_15m_used: number;
  rolling_15m_budget: number;
  is_exhausted: boolean;
  last_request_at?: string | null;
  last_outcome?: string | null;
}

export interface IngestionRefreshParams {
  source_type?: string;
  profile?: string;
  max_pages?: number;
}

/** One provider's contribution to a refresh, including failures. */
export interface IngestionProviderOutcome {
  provider_name: string;
  provider_id: string;
  source_type: string;
  status: string;
  error_category: string;
  error_message?: string | null;
  http_status?: number | null;
  items_count: number;
  inserted: number;
  updated: number;
  duplicates: number;
  invalid: number;
  requests_issued: number;
  retries: number;
  pages_completed: number;
  failed_pages: number;
  partial: boolean;
  cooldown_remaining_seconds: number;
}

/** Run-level state returned by the backend; never inferred in the UI. */
export type IngestionRunStatus =
  | 'queued'
  | 'running'
  | 'success'
  | 'success_empty'
  | 'partial_success'
  | 'failed'
  | 'cancelled'
  | 'interrupted';

export interface IngestionRefreshResponse {
  success: boolean;
  total_fetched: number;
  new_stored: number;
  duration_ms: number;
  all_succeeded: boolean;
  all_failed: boolean;
  summary: Record<string, string>;
  discovery_profile?: string | null;
  quota_telemetry?: IngestionQuotaTelemetry | null;
  status?: IngestionRunStatus | null;
  execution_id?: string | null;
  message?: string | null;
  updated_stored: number;
  duplicates_seen: number;
  providers: IngestionProviderOutcome[];
}

/** Live provider health derived from stored telemetry (no credentials). */
export interface IngestionProviderHealth {
  provider_id: string;
  provider_name: string;
  source_type: string;
  enabled: boolean;
  credential_configured: boolean | null;
  status: string;
  error_category: string;
  error_message?: string | null;
  last_attempt_at?: string | null;
  last_success_at?: string | null;
  last_http_status?: number | null;
  last_latency_ms?: number | null;
  last_items_fetched: number;
  last_inserted: number;
  cooldown_remaining_seconds: number;
  circuit_state: string;
}

export interface IngestionExecutionSummary {
  execution_id: string;
  scope: string;
  trigger: string;
  status: IngestionRunStatus | string;
  started_at?: string | null;
  finished_at?: string | null;
  duration_ms: number;
  providers_attempted: number;
  providers_failed: number;
  articles_received: number;
  articles_inserted: number;
  articles_updated: number;
  articles_duplicate: number;
  articles_invalid: number;
  message?: string | null;
}

/** Application safety budget vs. observed usage (not a provider quota). */
export interface IngestionProviderQuota {
  provider_id: string;
  application_daily_budget?: number | null;
  application_rolling_15m_budget?: number | null;
  usage_daily_requests: number;
  usage_rolling_15m: number;
  budget_exhausted: boolean;
  last_request_at?: string | null;
  last_outcome?: string | null;
  provider_reported_quota_remaining?: number | null;
  provider_reported_quota_limit?: number | null;
  note?: string | null;
}

export interface IngestionStatusResponse {
  is_syncing: boolean;
  last_sync_timestamp?: string | null;
  total_articles: number;
  source_statuses: Array<Record<string, unknown>>;
  quota?: IngestionQuotaTelemetry | null;
  supported_profiles: string[];
  providers: IngestionProviderHealth[];
  recent_executions: IngestionExecutionSummary[];
  quotas: IngestionProviderQuota[];
}

export interface SourceStatusItem {
  source_name: string;
  source_type: string;
  last_status: string;
  items_fetched: number;
  last_fetched_at: string | null;
  error_message: string | null;
}

export interface DashboardSummary {
  total_articles: number;
  active_sources_count: number;
  total_configured_sources: number;
  coverage_clusters_count: number;
  fact_check_matches_count: number;
  recent_articles: Article[];
  top_stories_limit?: number;
  top_stories_count?: number;
  source_statuses: SourceStatusItem[];
  sources_distribution: Record<string, number>;
  publishers_distribution: Record<string, number>;
}

export interface InfluentialToken {
  token: string;
  weight: string;
}

export interface MLScreeningResult {
  label: string;
  confidence: number;
  score: number;
  is_uncertain: boolean;
  explanation: string;
  decision_threshold: number;
  influential_tokens: InfluentialToken[];
}

export interface RelatedCoverageItem {
  title: string;
  publisher: string;
  url: string;
  published_at?: string | null;
  similarity: number;
  relationship: string;
  is_syndication: boolean;
}

export interface EvidenceAssessment {
  available_evidence: string[];
  missing_evidence: string[];
  analytical_recommendations: string;
}

export interface AnalysisResponse {
  input_text: string;
  screening: MLScreeningResult;
  related_coverage: RelatedCoverageItem[];
  fact_check_matches: any[];
  evidence_assessment?: EvidenceAssessment;
  analysis_timestamp: string;
}

export interface FactCheckItem {
  claim_id: string;
  claim: string;
  verdict: string;
  claimant: string;
  fact_checker: string;
  review_date: string;
  source_url: string;
  explanation: string;
  similarity_score?: number;
  match_type?: string | null;
  match_advisory?: string | null;
}

export interface EvidenceSearchResponse {
  query: string;
  matches: FactCheckItem[];
  total_matches: number;
  status?: string | null;
  advisory?: string | null;
}

export interface SearchHealthResponse {
  articles_fts_healthy: boolean;
  articles_indexed_count: number;
  fact_checks_fts_healthy: boolean;
  fact_checks_indexed_count: number;
  all_healthy: boolean;
  checked_at: string;
}

export interface CoverageRelatedArticleItem {
  article: Article;
  similarity: number;
  relationship: string;
}

export interface CoverageCluster {
  primary_article: Article;
  related_articles: CoverageRelatedArticleItem[];
  publishers: string[];
  total_coverage_count: number;
}

export interface GraphNode {
  id: string;
  label: string;
  type: 'article' | 'publisher' | 'wire_agency';
  cluster_id?: string;
  data: Record<string, any>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relationship: string;
  weight: number;
}

export interface CoverageGraphResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
  cluster_count: number;
  article_count: number;
  publisher_count: number;
}

export interface InvestigationDossier {
  schema_version: string;
  dossier: Record<string, any>;
  investigation: Record<string, any>;
  provenance: Record<string, any>;
  fact_checks: any[];
  fact_check_state: string;
  ml_screening: Record<string, any>;
  limitations: string[];
  data_quality: Record<string, any>;
}

export interface CoverageInvestigationResponse {
  investigation_id: string;
  primary_article: Article;
  related_coverage: {
    article: Article;
    similarity: number;
    relationship: string;
  }[];
  distinct_publishers: string[];
  distinct_publishers_count: number;
  total_coverage_count: number;
  wire_attribution?: string | null;
  provenance: Record<string, any>;
  fact_checks: any[];
  fact_check_state: string;
  ml_screening: MLScreeningResult;
  graph: CoverageGraphResponse;
  dossier_export: InvestigationDossier;
}

export interface PipelineStage {
  stage_id: string;
  title: string;
  description: string;
  badge: string;
  icon: string;
  details: string;
}

export interface MetricEvaluation {
  metric: string;
  evaluation_score: string;
  baseline_random: string;
  validation_set_description: string;
}

export interface SystemLimitation {
  id: string;
  title: string;
  description: string;
  policy: string;
  policy_badge: string;
}

export interface MethodologyResponse {
  version: string;
  status: string;
  pipeline_stages: PipelineStage[];
  performance_metrics: MetricEvaluation[];
  dataset_split: {
    total_articles: number;
    segments: Array<{ label: string; percentage: number; count: number }>;
    sampling_interval: string;
  };
  limitations: SystemLimitation[];
  architecture_stack: Record<string, string>;
}

export interface ProviderStatusItem {
  id: string;
  name: string;
  category: string;
  source_type: string;
  domain: string;
  is_active: boolean;
  requires_api_key: boolean;
  env_key_name?: string | null;
  is_configured: boolean;
  is_enabled: boolean;
  status_label:
    | 'operational'
    | 'degraded'
    | 'configured_not_tested'
    | 'not_configured'
    | 'disabled'
    | 'rate_limited'
    | 'provider_error'
    | 'retired'
    | 'backlog';
  last_refresh_at?: string | null;
  last_attempt_at?: string | null;
  last_attempt_status?: string | null;
  last_http_status?: number | null;
  last_latency_ms?: number | null;
  /** Most recent successful contact; never implies the latest attempt succeeded. */
  last_success_at?: string | null;
  items_count: number;
  new_items_inserted: number;
  error_message?: string | null;
  error_category?: string;
  consecutive_failures?: number;
  last_failure_at?: string | null;
  recent_history?: Array<Record<string, unknown>>;
  cooldown_remaining_seconds?: number;
  circuit_state?: string;
  quota?: ProviderQuotaTelemetry | null;
  supported_profiles: string[];
  documentation_url?: string | null;
  terms_url?: string | null;
}

/** NewsLens request-budget telemetry (internal governance, not a provider quota). */
export interface ProviderQuotaTelemetry {
  provider_id: string;
  quota_supported: boolean;
  limit?: number | null;
  used?: number | null;
  remaining?: number | null;
  window: string;
  reset_at?: string | null;
  unit: string;
  source: string;
  rolling_15m_used?: number | null;
  rolling_15m_limit?: number | null;
  is_exhausted?: boolean | null;
  last_request_at?: string | null;
  last_outcome?: string | null;
  last_updated_at?: string | null;
}

export interface IntegrationsOverview {
  total_registered: number;
  active_count?: number;
  enabled_count?: number;
  configured_count: number;
  operational_count: number;
  degraded_or_failed_count?: number;
  configured_not_tested_count?: number;
  disabled_count: number;
  awaiting_credentials_count: number;
  backlog_count?: number;
  retired_count?: number;
  providers: ProviderStatusItem[];
}

/** Canonical connection-test outcome; identical for every provider. */
export interface ConnectionTestResult {
  provider_id: string;
  status:
    | 'connected'
    | 'not_configured'
    | 'not_implemented'
    | 'auth_failed'
    | 'rate_limited'
    | 'timeout'
    | 'unavailable'
    | 'invalid_response'
    | 'error';
  connected: boolean;
  configured: boolean;
  implemented: boolean;
  success: boolean;
  message: string;
  checked_at: string;
  http_status?: number | null;
  latency_ms?: number | null;
  error?: string | null;
  request_id?: string | null;
  diagnostic_stages?: Array<Record<string, unknown>> | null;
  failure_category?: string | null;
}

export interface DiagnosticStageItem {
  stage_number: number;
  stage_name: string;
  status: 'passed' | 'failed' | 'skipped';
  latency_ms: number;
  message: string;
  details?: Record<string, unknown>;
}

export interface ProviderDiagnosticReportResponse {
  provider_id: string;
  provider_name: string;
  timestamp: string;
  overall_status: string;
  failure_category: string;
  stages: DiagnosticStageItem[];
  passed_stages: number;
  total_stages: number;
  cooldown_remaining_seconds: number;
  latency_ms: number;
  sanitized_message: string;
  can_ingest: boolean;
}

export interface IntegrationRefreshResult {
  provider_id: string;
  profile?: string | null;
  success: boolean;
  status: string;
  items_fetched: number;
  new_stored: number;
  duration_ms: number;
  error_message?: string | null;
}

export interface StoryMemberItem {
  article: Article;
  is_primary: boolean;
  similarity: number;
  title_similarity: number;
  description_similarity?: number | null;
  keyword_overlap: number;
  relationship: string;
  relationship_confidence: number;
  is_deterministic_fact: boolean;
  evidence: string[];
  wire_agency?: string | null;
}

export interface StoryClusterV2 {
  cluster_id: string;
  canonical_title: string;
  summary: string;
  primary_article: Article;
  members: StoryMemberItem[];
  publishers: string[];
  total_article_count: number;
  distinct_publisher_count: number;
  identifiable_origin_count: number;
  unknown_publisher_count: number;
  suspected_syndicated_groups: Array<Record<string, any>>;
  first_observed_at?: string | null;
  latest_observed_at?: string | null;
  timeline: Array<Record<string, any>>;
  publisher_participation: Array<Record<string, any>>;
  explanation: string;
}

export interface StoryIntelligenceResponse {
  items: StoryClusterV2[];
  total: number;
  page: number;
  page_size: number;
}

export interface TopicProfile {
  topic_id: string;
  name: string;
  normalized_slug: string;
  keywords: string[];
  entities: string[];
  article_ids: string[];
  story_cluster_ids: string[];
  publishers: string[];
  total_articles: number;
  unique_story_count: number;
  distinct_publishers: number;
  first_observed_at?: string | null;
  latest_observed_at?: string | null;
  activity_timeline: Array<Record<string, any>>;
  publisher_timeline: Array<Record<string, any>>;
  spike_analysis: Record<string, any>;
  emerging_status: string;
  related_topics: Array<Record<string, any>>;
}

export interface TopicIntelligenceResponse {
  items: TopicProfile[];
  total: number;
  page: number;
  page_size: number;
  spikes: Array<Record<string, any>>;
  emerging_candidates: Array<Record<string, any>>;
  methodology: string;
}

export interface CreateInvestigationRequest {
  source_type: 'article' | 'story' | 'topic';
  source_id?: string | null;
}

export interface AdvancedInvestigationDossier {
  schema_version: string;
  investigation_id: string;
  source_type: string;
  source_id: string;
  created_at: string;
  generated_at: string;
  executive_overview: Record<string, any>;
  story_context: Record<string, any>;
  chronological_timeline: Array<Record<string, any>>;
  publisher_analysis: Record<string, any>;
  evidence_and_fact_checks: Record<string, any>;
  source_provenance: Record<string, any>;
  topic_context: Record<string, any>;
  ml_screening: Record<string, any>;
  methodology_and_limitations: Record<string, any>;
}
