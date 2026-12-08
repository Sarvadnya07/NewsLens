import axios, { AxiosError } from 'axios';
import type {
  APIResponse,
  ReadinessStatus,
  PaginatedResponse,
  Article,
  DashboardSummary,
  AnalysisResponse,
  EvidenceSearchResponse,
  CoverageGraphResponse,
  MethodologyResponse,
  IngestionRefreshParams,
  IngestionRefreshResponse,
  IngestionStatusResponse,
  ProblemDetails,
  ProblemFieldError,
} from '../types/api';

const LOCALHOST_HOSTNAMES = new Set(['localhost', '127.0.0.1', '0.0.0.0', '::1', '[::1]']);

export function resolveApiBaseUrl(
  raw?: string,
  options: { strictProd?: boolean } = {},
): string {
  const strictProd = Boolean(options.strictProd);
  const trimmed = (raw || '').trim().replace(/\/+$/, '');

  if (!trimmed) {
    if (strictProd) {
      throw new Error(
        'VITE_API_BASE_URL is required in production and cannot fall back to relative /api/v1.',
      );
    }
    return '/api/v1';
  }

  if (trimmed.startsWith('/')) {
    if (strictProd) {
      throw new Error(
        `VITE_API_BASE_URL must be an absolute HTTPS URL in production, got "${trimmed}".`,
      );
    }
    if (trimmed === '/api/v1' || trimmed.endsWith('/api/v1')) return trimmed;
    return trimmed === '' ? '/api/v1' : `${trimmed}/api/v1`;
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error(`Invalid VITE_API_BASE_URL "${trimmed}": expected a valid http(s) URL.`);
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error(`Invalid VITE_API_BASE_URL protocol "${parsed.protocol}": expected http: or https:.`);
  }

  if (strictProd) {
    if (parsed.protocol !== 'https:') {
      throw new Error(`Production VITE_API_BASE_URL must use https:, got "${parsed.protocol}".`);
    }
    if (LOCALHOST_HOSTNAMES.has(parsed.hostname.toLowerCase())) {
      throw new Error(`Production VITE_API_BASE_URL cannot target localhost ("${parsed.hostname}").`);
    }
  }

  const normalizedPath = parsed.pathname.replace(/\/+$/, '');
  const basePath = normalizedPath.endsWith('/api/v1')
    ? normalizedPath
    : `${normalizedPath}/api/v1`;

  return `${parsed.origin}${basePath}`;
}

const api = axios.create({
  baseURL: resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL, {
    strictProd: import.meta.env.VITE_VERCEL_ENV === 'production',
  }),
  headers: {
    'Content-Type': 'application/json',
  },
  // 45s timeout for standard API requests once backend is warm.
  timeout: 45000,
});

/**
 * Short-lived admin session token held only in this tab's JavaScript memory.
 * The permanent ADMIN_API_KEY is submitted once to the exchange endpoint and
 * is never retained or attached to regular API requests.
 */
let adminSessionToken: string | null = null;
let adminSessionExpiresAt = 0;

export function setAdminSessionToken(value: string, expiresInSeconds = 900): void {
  adminSessionToken = value.trim() || null;
  adminSessionExpiresAt = adminSessionToken
    ? Date.now() + Math.max(expiresInSeconds, 1) * 1000
    : 0;
}

export function clearAdminSessionToken(): void {
  adminSessionToken = null;
  adminSessionExpiresAt = 0;
}

export function hasAdminSessionToken(): boolean {
  if (adminSessionToken && Date.now() >= adminSessionExpiresAt) {
    clearAdminSessionToken();
  }
  return adminSessionToken !== null;
}

api.interceptors.request.use((config) => {
  const path = (config.url ?? '').split('?')[0].replace(/^\/+/, '');
  const method = config.method?.toLowerCase();
  const isPrivilegedAction =
    method === 'post' &&
    (path === 'ingestion/refresh' ||
      /^integrations\/[^/]+\/(?:test|diagnose|refresh)$/.test(path));
  const isSessionRevocation = method === 'delete' && path === 'admin/session';

  if ((isPrivilegedAction || isSessionRevocation) && hasAdminSessionToken()) {
    config.headers.set('X-Admin-Session', adminSessionToken!);
  }

  return config;
});

/**
 * The API answers every failure with RFC 9457 Problem Details
 * (`application/problem+json`). Parsing lives here so components never
 * interpret error payloads themselves.
 */
export function parseProblem(payload: unknown): ProblemDetails | null {
  if (!payload || typeof payload !== 'object') return null;
  const candidate = payload as Partial<ProblemDetails>;
  if (typeof candidate.type !== 'string' || typeof candidate.code !== 'string') {
    const legacyDetail = (payload as { detail?: unknown }).detail;
    if (typeof legacyDetail === 'string') {
      return {
        type: 'urn:newslens:problem:unknown',
        title: 'Request failed',
        status: 0,
        detail: legacyDetail,
        code: 'UNKNOWN_ERROR',
      };
    }
    return null;
  }
  return candidate as ProblemDetails;
}

export function getProblem(error: unknown): ProblemDetails | null {
  const axiosError = error as AxiosError & { problem?: ProblemDetails | null };
  if (axiosError?.problem) return axiosError.problem;
  return parseProblem(axiosError?.response?.data);
}

export function getFieldErrors(error: unknown): ProblemFieldError[] {
  return getProblem(error)?.errors ?? [];
}

/** Human readable message safe to render in the UI (never raw internals). */
export function getErrorMessage(error: unknown, fallback = 'Something went wrong.'): string {
  const problem = getProblem(error);
  if (problem) {
    return problem.detail || problem.title || fallback;
  }
  const message = (error as { message?: string })?.message;
  return message && message.length < 300 ? message : fallback;
}

export function getErrorCode(error: unknown): string | null {
  return getProblem(error)?.code ?? null;
}

export function getRequestId(error: unknown): string | null {
  return getProblem(error)?.request_id ?? null;
}

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const errorPath = (error.config?.url ?? '').split('?')[0].replace(/^\/+/, '');
    if (
      error.response?.status === 401 &&
      (errorPath === 'ingestion/refresh' ||
        /^integrations\/[^/]+\/(?:test|diagnose|refresh)$/.test(errorPath))
    ) {
      clearAdminSessionToken();
    }
    const problem = parseProblem(error?.response?.data);
    if (problem) {
      (error as AxiosError & { problem?: ProblemDetails }).problem = problem;
    }
    return Promise.reject(error);
  },
);

export const newsApi = {
  // Administration
  createAdminSession: async (adminKey: string) => {
    const res = await api.post<APIResponse<import('../types/api').AdminSessionResponse>>(
      '/admin/session',
      {},
      { headers: { 'X-Admin-Key': adminKey } },
    );
    return res.data.data;
  },

  revokeAdminSession: async () => {
    const token = hasAdminSessionToken() ? adminSessionToken : null;
    const res = await api.delete<APIResponse<{ revoked: boolean }>>('/admin/session', {
      headers: token ? { 'X-Admin-Session': token } : {},
    });
    return res.data.data;
  },

  // Health (dedicated 75s timeout accommodates Render Free cold starts; 503 carries structured readiness JSON)
  getHealth: async (signal?: AbortSignal): Promise<ReadinessStatus> => {
    const res = await api.get<APIResponse<ReadinessStatus>>('/health/ready', {
      signal,
      timeout: 75000,
      validateStatus: (status) => (status >= 200 && status < 300) || status === 503,
    });
    if (!res.data?.data) {
      throw new Error('Readiness endpoint returned no diagnostic payload.');
    }
    return res.data.data;
  },

  // Dashboard
  getDashboardSummary: async () => {
    const res = await api.get<APIResponse<DashboardSummary>>('/dashboard/summary');
    return res.data.data;
  },

  // Articles
  getArticles: async (params?: {
    query?: string;
    source_type?: string;
    sort_order?: string;
    page?: number;
    page_size?: number;
    discovery_profile?: string;
    search_mode?: string;
    highlight?: boolean;
  }) => {
    const res = await api.get<APIResponse<PaginatedResponse<Article>>>('/articles', { params });
    return res.data.data;
  },

  getSearchHealth: async () => {
    const res = await api.get<APIResponse<import('../types/api').SearchHealthResponse>>('/articles/search/health');
    return res.data.data;
  },

  getArticleDetail: async (id: string) => {
    const res = await api.get<APIResponse<Article>>(`/articles/${id}`);
    return res.data.data;
  },

  submitManualArticle: async (payload: { title: string; publisher?: string; summary?: string; url?: string }) => {
    const res = await api.post<APIResponse<Article>>('/articles', payload);
    return res.data.data;
  },

  // Analysis
  analyzeArticle: async (payload: { text: string; title?: string }) => {
    const res = await api.post<APIResponse<AnalysisResponse>>('/analysis', payload);
    return res.data.data;
  },

  // Evidence
  searchEvidence: async (payload: { query: string; top_k?: number }) => {
    const res = await api.post<APIResponse<EvidenceSearchResponse>>('/evidence/search', payload);
    return res.data.data;
  },

  // Coverage
  getCoverageClusters: async (limit: number = 30) => {
    const res = await api.get<APIResponse<import('../types/api').CoverageCluster[]>>('/coverage/clusters', {
      params: { limit },
    });
    return res.data.data;
  },

  getCoverageGraph: async (limit: number = 40) => {
    const res = await api.get<APIResponse<CoverageGraphResponse>>('/coverage/graph', { params: { limit } });
    return res.data.data;
  },

  getCoverageInvestigation: async (articleId?: string) => {
    const res = await api.get<APIResponse<import('../types/api').CoverageInvestigationResponse>>('/coverage/investigation', {
      params: articleId ? { article_id: articleId } : {},
    });
    return res.data.data;
  },

  getInvestigationDossier: async (articleId?: string) => {
    const res = await api.get<APIResponse<import('../types/api').InvestigationDossier>>('/coverage/dossier', {
      params: articleId ? { article_id: articleId } : {},
    });
    return res.data.data;
  },

  getStoryIntelligence: async (params?: {
    limit?: number;
    cluster_id?: string;
    relationship?: string;
    publisher?: string;
    page?: number;
    page_size?: number;
  }) => {
    const res = await api.get<APIResponse<import('../types/api').StoryIntelligenceResponse>>('/coverage/stories', {
      params,
    });
    return res.data.data;
  },

  getTopicIntelligence: async (params?: {
    limit?: number;
    recent_days?: number;
    baseline_days?: number;
    status?: string;
    page?: number;
    page_size?: number;
  }) => {
    const res = await api.get<APIResponse<import('../types/api').TopicIntelligenceResponse>>('/coverage/topics', {
      params,
    });
    return res.data.data;
  },

  getTopicDetail: async (topicId: string) => {
    const res = await api.get<APIResponse<import('../types/api').TopicProfile>>(`/coverage/topics/${encodeURIComponent(topicId)}`);
    return res.data.data;
  },

  createInvestigation: async (payload: import('../types/api').CreateInvestigationRequest) => {
    const res = await api.post<APIResponse<import('../types/api').AdvancedInvestigationDossier>>('/coverage/investigations', payload);
    return res.data.data;
  },

  getInvestigationById: async (investigationId: string) => {
    const res = await api.get<APIResponse<import('../types/api').AdvancedInvestigationDossier>>(
      `/coverage/investigations/${encodeURIComponent(investigationId)}`,
    );
    return res.data.data;
  },

  exportInvestigationFile: async (investigationId: string, format: 'json' | 'csv' | 'pdf') => {
    const res = await api.get(`/coverage/investigations/${encodeURIComponent(investigationId)}/export`, {
      params: { format },
      responseType: 'blob',
    });
    return res.data as Blob;
  },

  // Ingestion
  triggerRefresh: async (params?: IngestionRefreshParams) => {
    const res = await api.post<APIResponse<IngestionRefreshResponse>>('/ingestion/refresh', params || {}, {
      timeout: 60000,
    });
    return res.data.data;
  },

  getIngestionStatus: async () => {
    const res = await api.get<APIResponse<IngestionStatusResponse>>('/ingestion/status');
    return res.data.data;
  },

  // Methodology
  getMethodology: async () => {
    const res = await api.get<APIResponse<MethodologyResponse>>('/methodology');
    return res.data.data;
  },

  // Integrations Management
  getIntegrationsOverview: async () => {
    const res = await api.get<APIResponse<import('../types/api').IntegrationsOverview>>('/integrations');
    return res.data.data;
  },

  testProviderConnection: async (providerId: string) => {
    const res = await api.post<APIResponse<import('../types/api').ConnectionTestResult>>(`/integrations/${providerId}/test`);
    return res.data.data;
  },

  diagnoseProvider: async (providerId: string, fullIngestionTest: boolean = false) => {
    const res = await api.post<APIResponse<import('../types/api').ProviderDiagnosticReportResponse>>(
      `/integrations/${providerId}/diagnose${fullIngestionTest ? '?full_ingestion_test=true' : ''}`,
      {},
      { timeout: 60000 }
    );
    return res.data.data;
  },

  refreshProvider: async (providerId: string, params?: { profile?: string; query?: string; max_pages?: number }) => {
    const res = await api.post<APIResponse<import('../types/api').IntegrationRefreshResult>>(`/integrations/${providerId}/refresh`, params || {}, {
      timeout: 60000,
    });
    return res.data.data;
  },
};

export default api;
