import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Clock,
  KeyRound,
  RefreshCw,
  RotateCw,
  ExternalLink,
  Copy,
  Check,
  Globe,
  Radio,
  ShieldCheck,
  Building2,
  Search,
  Activity,
  ChevronDown,
  ChevronUp,
  Flame,
  CheckCheck,
} from 'lucide-react';
import {
  clearAdminSessionToken,
  getErrorMessage,
  hasAdminSessionToken,
  newsApi,
  setAdminSessionToken,
} from '../services/api';
import type { ProviderStatusItem, DiagnosticStageItem } from '../types/api';
import { PageHeader } from '../components/ui/PageHeader';
import { LoadingSkeleton } from '../components/ui/LoadingSkeleton';
import { ErrorState } from '../components/ui/ErrorState';
import { sanitizeUrl } from '../utils/security';

interface DiagnosticState {
  status: string;
  message: string;
  success: boolean;
  failure_category?: string | null;
  latency_ms?: number | null;
  stages?: DiagnosticStageItem[] | null;
  isFullIngestion?: boolean;
}

export const IntegrationsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [copied, setCopied] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [testResults, setTestResults] = useState<Record<string, DiagnosticState>>({});
  const [expandedDiagnostics, setExpandedDiagnostics] = useState<Record<string, boolean>>({});
  const [activeRefreshProvider, setActiveRefreshProvider] = useState<string | null>(null);
  const [adminKeyInput, setAdminKeyInput] = useState('');
  const [adminSessionActive, setAdminSessionActive] = useState(() => hasAdminSessionToken());
  const [adminFeedback, setAdminFeedback] = useState(() =>
    hasAdminSessionToken()
      ? 'A short-lived admin session is active in this tab.'
      : 'Admin controls are locked. Enter the server ADMIN_API_KEY to enable protected actions.',
  );
  const [actionError, setActionError] = useState<string | null>(null);

  const { data: overview, isLoading, error, refetch } = useQuery({
    queryKey: ['integrations-overview'],
    queryFn: newsApi.getIntegrationsOverview,
    refetchInterval: 15000,
  });

  const testMutation = useMutation({
    mutationFn: (providerId: string) => newsApi.testProviderConnection(providerId),
    onSuccess: (data, providerId) => {
      setTestResults((prev) => ({
        ...prev,
        [providerId]: {
          status: data.status,
          message: data.message,
          success: data.success,
          failure_category: data.failure_category,
          latency_ms: data.latency_ms,
          stages: (data.diagnostic_stages as unknown as DiagnosticStageItem[]) || null,
          isFullIngestion: false,
        },
      }));
      setExpandedDiagnostics((prev) => ({ ...prev, [providerId]: true }));
      queryClient.invalidateQueries({ queryKey: ['integrations-overview'] });
    },
    onError: (err: unknown, providerId) => {
      const message = getErrorMessage(err, 'Connection test failed.');
      setTestResults((prev) => ({
        ...prev,
        [providerId]: {
          status: 'error',
          message,
          success: false,
          failure_category: 'connection_error',
        },
      }));
    },
  });

  const diagnoseMutation = useMutation({
    mutationFn: ({ providerId, fullIngestion }: { providerId: string; fullIngestion: boolean }) =>
      newsApi.diagnoseProvider(providerId, fullIngestion),
    onSuccess: (data, { providerId, fullIngestion }) => {
      setTestResults((prev) => ({
        ...prev,
        [providerId]: {
          status: data.overall_status,
          message: data.sanitized_message,
          success: data.can_ingest || data.overall_status === 'healthy',
          failure_category: data.failure_category,
          latency_ms: data.latency_ms,
          stages: data.stages,
          isFullIngestion: fullIngestion,
        },
      }));
      setExpandedDiagnostics((prev) => ({ ...prev, [providerId]: true }));
      queryClient.invalidateQueries({ queryKey: ['integrations-overview'] });
    },
    onError: (err: any, { providerId }) => {
      setTestResults((prev) => ({
        ...prev,
        [providerId]: {
          status: 'error',
          message: err?.response?.data?.message || err?.message || 'Diagnostic execution failed',
          success: false,
        },
      }));
    },
  });

  const refreshMutation = useMutation({
    mutationFn: ({ providerId, profile }: { providerId: string; profile?: string }) =>
      newsApi.refreshProvider(providerId, { profile, max_pages: 1 }),
    onMutate: ({ providerId }) => {
      setActiveRefreshProvider(providerId);
      setActionError(null);
    },
    onError: (error: unknown) => {
      setActionError(getErrorMessage(error, 'Provider refresh failed.'));
    },
    onSettled: () => {
      setActiveRefreshProvider(null);
      queryClient.invalidateQueries({ queryKey: ['integrations-overview'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      queryClient.invalidateQueries({ queryKey: ['articles'] });
    },
  });

  const handleUnlockAdminActions = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const adminKey = adminKeyInput.trim();
    if (!adminKey) return;

    setActionError(null);
    try {
      const session = await newsApi.createAdminSession(adminKey);
      setAdminSessionToken(session.access_token, session.expires_in_seconds);
      setAdminSessionActive(true);
      setAdminFeedback('Temporary admin session active for 15 minutes.');
      setAdminKeyInput('');
    } catch (error: unknown) {
      setActionError(getErrorMessage(error, 'Unable to enable admin actions.'));
    }
  };

  const handleLockAdminActions = async () => {
    setActionError(null);
    let revoked = false;
    try {
      await newsApi.revokeAdminSession();
      revoked = true;
    } catch (error: unknown) {
      setActionError(getErrorMessage(error, 'Unable to confirm server-side session revocation.'));
    } finally {
      // Clear the browser-held token even if the revocation request fails.
      // In that case the server-side token remains time-limited by its TTL.
      clearAdminSessionToken();
      setAdminSessionActive(false);
      setAdminKeyInput('');
      setAdminFeedback(
        revoked
          ? 'Temporary admin session revoked and cleared from this tab.'
          : 'Admin token cleared locally. Server-side revocation could not be confirmed; the token will expire automatically.',
      );
    }
  };

  const handleCopyEnvTemplate = () => {
    const template = `# NewsLens India server configuration
APP_ENV=production
ADMIN_API_KEY=replace_with_a_random_secret_of_at_least_32_characters
REQUIRE_ADMIN_AUTH_FOR_INGESTION=false

# Provider credentials
NEWSDATA_ENABLED=true
NEWSDATA_API_KEY=your_newsdata_key_here

GDELT_ENABLED=true

CURRENTS_ENABLED=true
CURRENTS_API_KEY=your_currents_key_here

GOOGLE_FACTCHECK_ENABLED=true
GOOGLE_FACTCHECK_API_KEY=your_google_cloud_key_here

GUARDIAN_ENABLED=true
GUARDIAN_API_KEY=your_guardian_key_here

PIB_ENABLED=true
ABP_RSS_ENABLED=true
AMAR_UJALA_RSS_ENABLED=true`;

    navigator.clipboard.writeText(template);
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  };

  const toggleDiagnosticDrawer = (providerId: string) => {
    setExpandedDiagnostics((prev) => ({ ...prev, [providerId]: !prev[providerId] }));
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <LoadingSkeleton count={3} className="h-28 rounded-xl" />
      </div>
    );
  }

  if (error || !overview) {
    return (
      <ErrorState
        title="Failed to Load Integrations"
        message="Unable to communicate with the central integration manager. Please check server status."
        onRetry={() => refetch()}
      />
    );
  }

  const providers = overview.providers || [];
  const categories = ['all', ...Array.from(new Set(providers.map((p) => p.category)))];
  const filteredProviders =
    selectedCategory === 'all' ? providers : providers.filter((p) => p.category === selectedCategory);

  const getStatusBadge = (provider: ProviderStatusItem) => {
    switch (provider.status_label) {
      case 'operational':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
            <CheckCircle2 className="w-3 h-3 text-emerald-600" /> Operational
          </span>
        );
      case 'degraded':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
            <Clock className="w-3 h-3 text-amber-600" /> Degraded (Stale)
          </span>
        );
      case 'configured_not_tested':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800">
            <Check className="w-3 h-3 text-blue-600" /> Ready to Test
          </span>
        );
      case 'not_configured':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
            <KeyRound className="w-3 h-3 text-amber-600" /> Missing Credentials
          </span>
        );
      case 'rate_limited':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-orange-50 dark:bg-orange-950/40 text-orange-700 dark:text-orange-300 border border-orange-200 dark:border-orange-800">
            <Clock className="w-3 h-3 text-orange-600" /> Rate Limited (429)
          </span>
        );
      case 'disabled':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
            Disabled
          </span>
        );
      case 'retired':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-500 border border-slate-200 dark:border-slate-700">
            Retired
          </span>
        );
      case 'backlog':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-purple-50 dark:bg-purple-950/40 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800">
            Backlog
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-800">
            <XCircle className="w-3 h-3 text-red-600" /> Unavailable
          </span>
        );
    }
  };

  const getCategoryIcon = (category: string) => {
    switch (category) {
      case 'Global Aggregator':
        return <Globe className="w-4 h-4 text-teal-600 dark:text-teal-400" />;
      case 'Fact-Check Evidence':
        return <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />;
      case 'Official Government':
        return <Building2 className="w-4 h-4 text-amber-600 dark:text-amber-400" />;
      case 'Search/Discovery':
        return <Search className="w-4 h-4 text-purple-600 dark:text-purple-400" />;
      default:
        return <Radio className="w-4 h-4 text-sky-500 dark:text-sky-400" />;
    }
  };

  return (
    <div className="space-y-8">
      {/* Page Header */}
      <PageHeader
        badgeText="CENTRALIZED PROVIDER REGISTRY & MULTI-STAGE DIAGNOSTICS"
        badgeDotColor="bg-teal-500"
        title="API Integration Manager"
        subtitle="13-stage diagnostic pipeline, reachability verification, request-budget telemetry, and truthful provider failure isolation."
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={() => refetch()}
              className="inline-flex items-center gap-2 px-3.5 py-2 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-800 dark:text-slate-100 rounded-lg text-xs font-semibold shadow-xs transition-colors cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5 text-slate-500" />
              Refresh Telemetry
            </button>
            <button
              onClick={handleCopyEnvTemplate}
              className="inline-flex items-center gap-2 px-3.5 py-2 bg-slate-900 dark:bg-teal-600 hover:bg-slate-800 dark:hover:bg-teal-500 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors cursor-pointer"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              {copied ? 'Template Copied!' : 'Copy .env Template'}
            </button>
          </div>
        }
      />

      {/* Summary KPI Overview Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <div className="bg-white dark:bg-[#101C2C] p-4 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Registered Providers</div>
          <div className="text-2xl font-bold text-slate-900 dark:text-slate-100 mt-1 font-serif tabular-nums">
            {overview.total_registered}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">
            {overview.active_count ?? providers.filter((p) => p.is_active).length} active ·{' '}
            {(overview.backlog_count ?? 0) + (overview.retired_count ?? 0)} backlog/retired
          </div>
        </div>

        <div className="bg-white dark:bg-[#101C2C] p-4 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Configured &amp; Active</div>
          <div className="text-2xl font-bold text-teal-600 dark:text-teal-400 mt-1 font-serif tabular-nums">
            {overview.configured_count}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">
            {overview.enabled_count ?? overview.configured_count} enabled · {overview.configured_not_tested_count ?? 0} untested
          </div>
        </div>

        <div className="bg-white dark:bg-[#101C2C] p-4 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Operational</div>
          <div className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1 font-serif tabular-nums">
            {overview.operational_count}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">
            Fresh ingestion verified · {overview.degraded_or_failed_count ?? 0} degraded/failed
          </div>
        </div>

        <div className="bg-white dark:bg-[#101C2C] p-4 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Awaiting Credentials</div>
          <div className="text-2xl font-bold text-amber-600 dark:text-amber-400 mt-1 font-serif tabular-nums">
            {overview.awaiting_credentials_count}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Enabled, missing API key</div>
        </div>

        <div className="bg-white dark:bg-[#101C2C] p-4 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Disabled</div>
          <div className="text-2xl font-bold text-slate-400 mt-1 font-serif tabular-nums">
            {overview.disabled_count}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Active providers turned off</div>
        </div>
      </div>

      {/* Central Credentials Notice Banner */}
      <div className="bg-teal-50 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-900/60 rounded-xl p-5 text-sm text-teal-900 dark:text-teal-200 flex flex-col md:flex-row md:items-center justify-between gap-4 shadow-xs">
        <div className="flex items-start gap-3">
          <KeyRound className="w-5 h-5 text-teal-600 dark:text-teal-400 shrink-0 mt-0.5" />
          <div>
            <h4 className="font-semibold text-slate-900 dark:text-slate-100">Centralized Credentials &amp; Diagnostics</h4>
            <p className="text-xs text-teal-800 dark:text-teal-300 mt-0.5 leading-relaxed">
              NewsLens runs 13-stage diagnostic pipelines for all news providers. Use <strong>Reachability Diagnostic</strong> for a safe network check (DNS &amp; TLS; 0 NewsData.io API credits consumed, or a shared rate-gated probe for keyless GDELT), or <strong>Ingestion Test</strong> to verify authenticated API access (1 NewsData.io credit), normalization, and SQLite persistence.
            </p>
          </div>
        </div>
        <div className="shrink-0 text-right">
          <button
            onClick={handleCopyEnvTemplate}
            className="text-xs font-semibold text-teal-700 dark:text-teal-300 hover:underline cursor-pointer"
          >
            Copy example .env format
          </button>
        </div>
      </div>

      {/* Session-only credential for operator actions. Never persisted to browser storage. */}
      <section
        aria-labelledby="admin-access-heading"
        className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3"
      >
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div>
            <h2 id="admin-access-heading" className="text-sm font-semibold text-[#142B4A]">
              Administrative access
            </h2>
            <p className="text-xs text-[#64748B] mt-1">
              Provider tests and ingestion refreshes require the server ADMIN_API_KEY in production.
              Exchange it for a temporary session only from a trusted HTTPS session.
            </p>
          </div>
          <span
            className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-medium ${
              adminSessionActive
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : 'bg-slate-100 text-slate-600 border border-slate-200'
            }`}
          >
            {adminSessionActive ? 'Session active' : 'Locked'}
          </span>
        </div>
        <form onSubmit={handleUnlockAdminActions} className="flex flex-col sm:flex-row gap-2">
          <label htmlFor="admin-session-password" className="sr-only">
            Admin API key for this tab
          </label>
          <input
            id="admin-session-password"
            type="password"
            autoComplete="off"
            value={adminKeyInput}
            onChange={(event) => setAdminKeyInput(event.target.value)}
            placeholder="Enter server ADMIN_API_KEY"
            className="flex-1 min-w-0 px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
          />
          <button
            type="submit"
            disabled={!adminKeyInput.trim()}
            className="px-4 py-2 rounded-lg bg-[#142B4A] hover:bg-[#1E3A5F] text-white text-xs font-semibold disabled:opacity-50"
          >
            Enable admin actions
          </button>
          <button
            type="button"
            onClick={handleLockAdminActions}
            disabled={!adminSessionActive}
            className="px-4 py-2 rounded-lg border border-slate-300 text-slate-700 text-xs font-semibold hover:bg-slate-50 disabled:opacity-50"
          >
            Lock
          </button>
        </form>
        <p role="status" className="text-[11px] text-[#64748B]">
          {adminFeedback} The permanent key is sent once to the session endpoint and is not retained. A short-lived
          session token is kept in memory, sent only with protected actions, and revoked when you
          select Lock. It is never stored in localStorage or the frontend build.
        </p>
      </section>

      {actionError && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800 flex items-center justify-between gap-3"
        >
          <span>{actionError}</span>
          <button
            type="button"
            onClick={() => setActionError(null)}
            className="px-2 py-1 rounded border border-rose-300 bg-white text-rose-700 hover:bg-rose-100 font-semibold shrink-0 cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Category Filter Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200 dark:border-slate-800 pb-3 overflow-x-auto text-xs">
        {categories.map((cat) => (
          <button
            key={cat}
            onClick={() => setSelectedCategory(cat)}
            className={`px-3 py-1.5 rounded-lg font-medium transition-colors shrink-0 cursor-pointer ${
              selectedCategory === cat
                ? 'bg-slate-900 dark:bg-teal-600 text-white shadow-xs'
                : 'bg-white dark:bg-[#101C2C] border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-800'
            }`}
          >
            {cat === 'all' ? 'All Providers' : cat}
          </button>
        ))}
      </div>

      {/* Providers Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        {filteredProviders.map((provider) => {
          const testRes = testResults[provider.id];
          const isTesting = testMutation.isPending && testMutation.variables === provider.id;
          const isDiagnosing = diagnoseMutation.isPending && diagnoseMutation.variables?.providerId === provider.id;
          const isRefreshing = activeRefreshProvider === provider.id;
          const isDrawerOpen = !!expandedDiagnostics[provider.id];

          return (
            <div
              key={provider.id}
              className="bg-white dark:bg-[#101C2C] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs hover:shadow-md transition flex flex-col justify-between overflow-hidden"
            >
              <div className="p-5 space-y-4">
                {/* Header & Badges */}
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800 border border-slate-100 dark:border-slate-700">
                      {getCategoryIcon(provider.category)}
                    </div>
                    <div>
                      <h3 className="font-semibold text-sm text-slate-900 dark:text-slate-100 leading-tight">
                        {provider.name}
                      </h3>
                      <p className="text-[11px] text-slate-400 mt-0.5">{provider.domain}</p>
                    </div>
                  </div>
                  <div>{getStatusBadge(provider)}</div>
                </div>

                {/* Status Badges Row (Cooldown, Failures) */}
                <div className="flex flex-wrap items-center gap-1.5">
                  {(provider.cooldown_remaining_seconds ?? 0) > 0 && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-orange-100 dark:bg-orange-950/60 text-orange-800 dark:text-orange-300 border border-orange-300 dark:border-orange-800 animate-pulse">
                      <Flame className="w-3 h-3 text-orange-600" />
                      Cooldown: {Math.round(provider.cooldown_remaining_seconds ?? 0)}s
                    </span>
                  )}
                  {(provider.consecutive_failures ?? 0) > 0 && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-red-100 dark:bg-red-950/60 text-red-800 dark:text-red-300 border border-red-300 dark:border-red-800">
                      <AlertTriangle className="w-3 h-3 text-red-600" />
                      {provider.consecutive_failures} Failures
                    </span>
                  )}
                </div>

                {/* Metadata Details */}
                <div className="space-y-1.5 pt-2 border-t border-slate-100 dark:border-slate-800 text-xs">
                  <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                    <span>Category:</span>
                    <span className="font-medium text-slate-800 dark:text-slate-200">{provider.category}</span>
                  </div>
                  <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                    <span>Ingestion Type:</span>
                    <span className="font-mono text-[11px] uppercase bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded text-slate-700 dark:text-slate-300">
                      {provider.source_type}
                    </span>
                  </div>
                  {provider.requires_api_key ? (
                    <>
                      <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                        <span>Key Variable:</span>
                        <code className="text-[11px] text-teal-600 dark:text-teal-400 font-mono bg-teal-50 dark:bg-teal-950/40 px-1 py-0.5 rounded border border-teal-200 dark:border-teal-900">
                          {provider.env_key_name || 'N/A'}
                        </code>
                      </div>
                      {!provider.is_configured && (
                        <div className="p-2 rounded-md bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-900/60 text-[11px] text-amber-900 dark:text-amber-200 leading-snug">
                          Configure <code>{provider.env_key_name || 'NEWSDATA_API_KEY'}</code> in your backend server environment (e.g., Render Dashboard &rarr; Environment) and redeploy. Never place API keys in frontend config.
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                      <span>Access Mode:</span>
                      <span className="font-medium text-slate-700 dark:text-slate-300">
                        Keyless (Rate-Limited)
                      </span>
                    </div>
                  )}
                  {provider.last_attempt_at && (
                    <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                      <span>Last Attempt:</span>
                      <span className="font-medium text-slate-800 dark:text-slate-200">
                        {new Date(provider.last_attempt_at).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                        {provider.last_attempt_status ? ` · ${provider.last_attempt_status}` : ''}
                      </span>
                    </div>
                  )}
                  <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                    <span>Last Success:</span>
                    <span className="font-medium text-slate-800 dark:text-slate-200">
                      {provider.last_success_at
                        ? new Date(provider.last_success_at).toLocaleString([], {
                            month: 'short',
                            day: 'numeric',
                            hour: '2-digit',
                            minute: '2-digit',
                          })
                        : 'Never'}
                    </span>
                  </div>
                  {provider.error_category && provider.error_category !== 'none' && (
                    <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                      <span>Failure Category:</span>
                      <span className="font-semibold text-red-600 dark:text-red-400 uppercase text-[10px] tracking-wider">
                        {provider.error_category}
                      </span>
                    </div>
                  )}
                  {provider.items_count > 0 && (
                    <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                      <span>Articles Indexed:</span>
                      <span className="font-medium text-emerald-600 dark:text-emerald-400">{provider.items_count} items</span>
                    </div>
                  )}
                  {provider.quota && (
                    <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                      <span>App Request Budget:</span>
                      <span className="font-medium text-slate-800 dark:text-slate-200">
                        {provider.quota.used ?? '—'} / {provider.quota.limit ?? '∞'} used
                      </span>
                    </div>
                  )}
                </div>

                {/* Recent History Mini-Timeline */}
                {provider.recent_history && provider.recent_history.length > 0 && (
                  <div className="pt-2 border-t border-slate-100 dark:border-slate-800">
                    <div className="text-[10px] uppercase font-semibold text-slate-400 mb-1.5 tracking-wider">
                      Recent Request Outcomes
                    </div>
                    <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
                      {provider.recent_history.slice(0, 5).map((run: any, idx: number) => {
                        const isSuccess = run.status === 'success';
                        return (
                          <div
                            key={idx}
                            title={`${run.status} · ${run.http_status ?? 'N/A'} · ${run.latency_ms ? `${Math.round(run.latency_ms)}ms` : ''}`}
                            className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-medium border ${
                              isSuccess
                                ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                                : 'bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 border-red-200 dark:border-red-800'
                            }`}
                          >
                            {run.http_status || (isSuccess ? '200' : 'ERR')}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Connection Test / Diagnostic Feedback Banner */}
                {testRes && (
                  <div
                    className={`p-3 rounded-lg text-xs border ${
                      testRes.success
                        ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-300'
                        : testRes.status === 'rate_limited'
                        ? 'bg-orange-50 dark:bg-orange-950/40 border-orange-200 dark:border-orange-800 text-orange-800 dark:text-orange-300'
                        : 'bg-red-50 dark:bg-red-950/40 border-red-200 dark:border-red-800 text-red-800 dark:text-red-300'
                    }`}
                  >
                    <div className="font-semibold flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        {testRes.success ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                        ) : testRes.status === 'rate_limited' ? (
                          <Clock className="w-3.5 h-3.5 text-orange-600" />
                        ) : (
                          <XCircle className="w-3.5 h-3.5 text-red-600" />
                        )}
                        {testRes.success
                          ? testRes.isFullIngestion
                            ? 'Full Ingestion Verified'
                            : 'Reachability Verified'
                          : testRes.status === 'rate_limited'
                          ? 'Rate Limited (HTTP 429)'
                          : 'Diagnostic Failed'}
                      </div>
                      {testRes.latency_ms && (
                        <span className="text-[10px] font-mono font-normal">
                          {Math.round(testRes.latency_ms)}ms
                        </span>
                      )}
                    </div>
                    <div className="mt-1 text-[11px] leading-relaxed">{testRes.message}</div>

                    {/* Stepper Drawer Toggle */}
                    {testRes.stages && testRes.stages.length > 0 && (
                      <button
                        onClick={() => toggleDiagnosticDrawer(provider.id)}
                        className="mt-2 text-[11px] font-semibold text-teal-700 dark:text-teal-300 hover:underline flex items-center gap-1 cursor-pointer"
                      >
                        {isDrawerOpen ? (
                          <>
                            <ChevronUp className="w-3 h-3" /> Hide 13-Stage Diagnostic Stepper
                          </>
                        ) : (
                          <>
                            <ChevronDown className="w-3 h-3" /> View 13-Stage Diagnostic Pipeline (
                            {testRes.stages.filter((s) => s.status === 'passed').length}/13 Passed)
                          </>
                        )}
                      </button>
                    )}
                  </div>
                )}

                {/* 13-Stage Diagnostic Stepper Breakdown */}
                {testRes?.stages && isDrawerOpen && (
                  <div className="space-y-1.5 p-3 bg-slate-50 dark:bg-slate-900/80 rounded-lg border border-slate-200 dark:border-slate-800 text-xs">
                    <div className="font-semibold text-slate-700 dark:text-slate-300 text-[11px] mb-2 flex items-center justify-between">
                      <span>13-STAGE DIAGNOSTIC PIPELINE</span>
                      <span className="text-[10px] font-mono text-slate-400">
                        {testRes.stages.filter((s) => s.status === 'passed').length} / 13 passed
                      </span>
                    </div>
                    {testRes.stages.map((stage) => {
                      const isPassed = stage.status === 'passed';
                      const isSkipped = stage.status === 'skipped';
                      return (
                        <div
                          key={stage.stage_number}
                          className="flex items-start gap-2 py-1 border-b border-slate-100 dark:border-slate-800/60 last:border-0"
                        >
                          <div className="shrink-0 mt-0.5">
                            {isPassed ? (
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
                            ) : isSkipped ? (
                              <Clock className="w-3.5 h-3.5 text-slate-400" />
                            ) : (
                              <XCircle className="w-3.5 h-3.5 text-red-500" />
                            )}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="font-medium text-slate-800 dark:text-slate-200">
                                {stage.stage_number}. {stage.stage_name.replace(/_/g, ' ')}
                              </span>
                              {stage.latency_ms > 0 && (
                                <span className="text-[10px] font-mono text-slate-400">
                                  {Math.round(stage.latency_ms)}ms
                                </span>
                              )}
                            </div>
                            <p className="text-[10px] text-slate-500 dark:text-slate-400 leading-tight">
                              {stage.message}
                            </p>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Action Footer */}
              <div className="p-4 bg-slate-50 dark:bg-slate-900/60 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {provider.documentation_url && (
                    <a
                      href={sanitizeUrl(provider.documentation_url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-slate-400 hover:text-teal-600 p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                      title="Documentation & Terms"
                    >
                      <ExternalLink className="w-4 h-4" />
                    </a>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {provider.is_active && (
                    <>
                      {/* Reachability Diagnostic */}
                      <button
                        onClick={() => testMutation.mutate(provider.id)}
                        disabled={isTesting || isDiagnosing || !provider.is_configured}
                        className="px-2 py-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50 text-slate-800 dark:text-slate-200 rounded text-xs font-semibold shadow-xs transition-colors flex items-center gap-1 cursor-pointer"
                        title="Run safe network reachability check (0 NewsData.io credits consumed)"
                      >
                        {isTesting ? (
                          <RefreshCw className="w-3 h-3 animate-spin text-teal-600" />
                        ) : (
                          <Activity className="w-3 h-3 text-slate-500" />
                        )}
                        Probe
                      </button>

                      {/* Full Diagnostic (13-stage) */}
                      <button
                        onClick={() =>
                          diagnoseMutation.mutate({ providerId: provider.id, fullIngestion: true })
                        }
                        disabled={isDiagnosing || isTesting || !provider.is_configured}
                        className="px-2 py-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50 text-slate-800 dark:text-slate-200 rounded text-xs font-semibold shadow-xs transition-colors flex items-center gap-1 cursor-pointer"
                        title="Run full 13-stage diagnostic including article extraction and DB persistence"
                      >
                        {isDiagnosing ? (
                          <RefreshCw className="w-3 h-3 animate-spin text-teal-600" />
                        ) : (
                          <CheckCheck className="w-3 h-3 text-teal-600" />
                        )}
                        Diagnose
                      </button>

                      {/* Sync Now */}
                      <button
                        onClick={() =>
                          refreshMutation.mutate({
                            providerId: provider.id,
                            profile: provider.supported_profiles?.[0] || 'default',
                          })
                        }
                        disabled={isRefreshing || !provider.is_configured}
                        className="px-2.5 py-1.5 bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white rounded text-xs font-semibold shadow-xs transition-colors flex items-center gap-1 cursor-pointer"
                        title="Trigger live news ingestion"
                      >
                        <RotateCw className={`w-3 h-3 ${isRefreshing ? 'animate-spin' : ''}`} />
                        Sync
                      </button>
                    </>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default IntegrationsPage;
