import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { newsApi } from '../services/api';
import type { Article, IngestionRefreshParams, IngestionRefreshResponse } from '../types/api';
import {
  Search,
  RotateCw,
  ExternalLink,
  Cpu,
  AlertCircle,
  CheckCircle,
  Clock,
  Zap,
  Layers,
  Building2,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { PageHeader } from '../components/ui/PageHeader';
import { FilterChip } from '../components/ui/FilterChip';
import { ArticleDetailModal } from '../components/ui/ArticleDetailModal';
import { LoadingSkeleton } from '../components/ui/LoadingSkeleton';
import { ErrorState } from '../components/ui/ErrorState';
import { EmptyState } from '../components/ui/EmptyState';
import { sanitizeUrl } from '../utils/security';

function SafeSnippet({ snippet }: { snippet: string }) {
  const parts = snippet.split(/(<mark[^>]*>.*?<\/mark>)/g);
  return (
    <div className="p-2.5 bg-amber-50/60 dark:bg-amber-950/20 border border-amber-200/60 dark:border-amber-900/40 rounded-lg text-xs text-slate-700 dark:text-slate-300 font-sans leading-relaxed">
      {parts.map((part, i) => {
        const match = part.match(/^<mark[^>]*>(.*?)<\/mark>$/);
        if (match) {
          return (
            <mark
              key={i}
              className="bg-amber-200/80 dark:bg-amber-900/70 text-slate-900 dark:text-slate-100 font-semibold px-0.5 rounded"
            >
              {match[1]}
            </mark>
          );
        }
        return <span key={i}>{part}</span>;
      })}
    </div>
  );
}

export const NewsMonitorPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const query = searchParams.get('q') || '';
  const sourceType = searchParams.get('source') || 'all';
  const sortOrder = searchParams.get('sort') || 'Recency';
  const page = parseInt(searchParams.get('page') || '1', 10);

  const [inputSearch, setInputSearch] = useState(query);
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);

  // Ingestion control state (independent from article filter state)
  const [selectedIngestTarget, setSelectedIngestTarget] = useState<
    'newsdata_india' | 'newsdata_global' | 'newsdata_intl_india' | 'rss' | 'gdelt' | 'all'
  >('newsdata_india');
  const [syncResult, setSyncResult] = useState<IngestionRefreshResponse | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  // Status & Quota Telemetry Query
  const { data: statusData } = useQuery({
    queryKey: ['ingestionStatus'],
    queryFn: () => newsApi.getIngestionStatus(),
    refetchInterval: 30000,
  });

  // Profile-specific Ingestion Mutation
  const syncMutation = useMutation({
    mutationFn: async () => {
      setSyncError(null);
      let payload: IngestionRefreshParams = { max_pages: 1 };
      if (selectedIngestTarget === 'newsdata_india') {
        payload = { source_type: 'newsdata', profile: 'india_publishers', max_pages: 1 };
      } else if (selectedIngestTarget === 'newsdata_global') {
        payload = { source_type: 'newsdata', profile: 'global_latest', max_pages: 1 };
      } else if (selectedIngestTarget === 'newsdata_intl_india') {
        payload = { source_type: 'newsdata', profile: 'india_global_coverage', max_pages: 1 };
      } else if (selectedIngestTarget === 'rss') {
        payload = { source_type: 'rss' };
      } else if (selectedIngestTarget === 'gdelt') {
        payload = { source_type: 'gdelt' };
      } else if (selectedIngestTarget === 'all') {
        payload = { source_type: 'all' };
      }
      return await newsApi.triggerRefresh(payload);
    },
    onSuccess: (res) => {
      setSyncResult(res);
      queryClient.invalidateQueries({ queryKey: ['articles'] });
      queryClient.invalidateQueries({ queryKey: ['ingestionStatus'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (err: any) => {
      if (err?.code === 'ECONNABORTED' || err?.message?.includes('timeout')) {
        setSyncError(
          'Synchronization request timed out after 60 seconds. Upstream ingestion tasks may still be continuing in the background; refresh the feed view shortly to inspect updated articles.'
        );
      } else {
        setSyncError(err?.response?.data?.detail || err?.message || 'Sync failed.');
      }
    },
  });

  const getFilterParams = () => {
    if (sourceType === 'newsdata_india') {
      return { source_type: 'newsdata', discovery_profile: 'india_publishers' };
    }
    if (sourceType === 'newsdata_global') {
      return { source_type: 'newsdata', discovery_profile: 'global_latest' };
    }
    if (sourceType === 'newsdata_intl_india') {
      return { source_type: 'newsdata', discovery_profile: 'india_global_coverage' };
    }
    if (sourceType === 'newsdata') {
      return { source_type: 'newsdata', discovery_profile: undefined };
    }
    return {
      source_type: sourceType !== 'all' ? sourceType : undefined,
      discovery_profile: undefined,
    };
  };

  const { data, isLoading, error } = useQuery({
    queryKey: ['articles', { query, sourceType, sortOrder, page }],
    queryFn: () => {
      const filters = getFilterParams();
      return newsApi.getArticles({
        query: query || undefined,
        source_type: filters.source_type,
        discovery_profile: filters.discovery_profile,
        sort_order: sortOrder,
        page,
        page_size: 10,
      });
    },
  });

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSearchParams({
      q: inputSearch,
      source: sourceType,
      sort: sortOrder,
      page: '1',
    });
  };

  const handleFilterChange = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value === 'all' && key === 'source') {
      next.delete('source');
    } else {
      next.set(key, value);
    }
    next.set('page', '1');
    setSearchParams(next);
  };

  const removeSearchFilter = () => {
    setInputSearch('');
    const next = new URLSearchParams(searchParams);
    next.delete('q');
    next.set('page', '1');
    setSearchParams(next);
  };

  const removeSourceFilter = () => {
    const next = new URLSearchParams(searchParams);
    next.delete('source');
    next.set('page', '1');
    setSearchParams(next);
  };

  const quota = statusData?.quota;
  const isNewsDataTarget = selectedIngestTarget.startsWith('newsdata');
  const providerHealth = statusData?.providers ?? [];
  const newsDataHealth = providerHealth.find((p) => p.provider_id === 'newsdata_io');
  const newsDataDisabled = isNewsDataTarget && newsDataHealth?.credential_configured === false;
  const rssFeedCount = providerHealth.filter((p) => p.source_type === 'rss').length;
  const recentExecutions = statusData?.recent_executions ?? [];
  const syncInFlight = syncMutation.isPending || Boolean(statusData?.is_syncing);

  const runStatusMeta: Record<string, { label: string; tone: string }> = {
    success: { label: 'Success', tone: 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-300' },
    success_empty: {
      label: 'Success — no new articles',
      tone: 'bg-sky-50 dark:bg-sky-950/40 border-sky-200 dark:border-sky-800 text-sky-800 dark:text-sky-300',
    },
    partial_success: { label: 'Partial success', tone: 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300' },
    failed: { label: 'Failed', tone: 'bg-red-50 dark:bg-red-950/40 border-red-200 dark:border-red-800 text-red-800 dark:text-red-300' },
    cancelled: { label: 'Cancelled', tone: 'bg-slate-50 dark:bg-slate-800 border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300' },
    interrupted: { label: 'Interrupted', tone: 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300' },
    running: { label: 'Running', tone: 'bg-sky-50 dark:bg-sky-950/40 border-sky-200 dark:border-sky-800 text-sky-800 dark:text-sky-300' },
    queued: { label: 'Queued', tone: 'bg-slate-50 dark:bg-slate-800 border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300' },
  };

  const syncStatusMeta =
    runStatusMeta[String(syncResult?.status ?? (syncResult?.success ? 'success' : 'failed'))] ??
    runStatusMeta.failed;

  return (
    <div className="space-y-6">
      {/* Article Detail Inspection Modal */}
      <ArticleDetailModal
        article={selectedArticle}
        isOpen={Boolean(selectedArticle)}
        onClose={() => setSelectedArticle(null)}
      />

      {/* Page Header */}
      <PageHeader
        badgeText="CONTINUOUS NEWS STREAM LEDGER"
        badgeDotColor="bg-teal-500"
        title="News Monitor"
        subtitle="Discover, audit, and cross-reference recent coverage across the Indian news ecosystem. Includes upstream synchronization controls and server-side filtering."
        actions={
          <button
            onClick={() => queryClient.invalidateQueries({ queryKey: ['articles'] })}
            className="flex items-center gap-1.5 px-3.5 py-2 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded-lg text-xs font-semibold text-slate-800 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-slate-800/80 shadow-xs cursor-pointer transition-colors"
          >
            <RotateCw className="w-3.5 h-3.5" />
            Refresh Feed View
          </button>
        }
      />

      {/* Upstream Ingestion & Quota Governance Trigger Panel */}
      <div className="bg-slate-50 dark:bg-[#101C2C] border border-slate-200 dark:border-slate-800 rounded-xl p-5 space-y-3.5 shadow-xs">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Zap className="w-4 h-4 text-teal-600 dark:text-teal-400" />
            <h3 className="text-xs font-bold text-slate-900 dark:text-slate-100 uppercase tracking-wide">
              Live Ingestion & Profile Synchronization
            </h3>
          </div>

          <div className="flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
            <Clock className="w-3.5 h-3.5 text-slate-400" />
            <span>
              Last Sync:{' '}
              {statusData?.last_sync_timestamp
                ? new Date(statusData.last_sync_timestamp).toLocaleTimeString()
                : 'Awaiting initial trigger'}
            </span>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 pt-1">
          <div className="flex-1">
            <label className="block text-[11px] font-medium text-slate-700 dark:text-slate-300 mb-1">
              Select Ingestion Channel / Discovery Profile:
            </label>
            <select
              value={selectedIngestTarget}
              onChange={(e) => {
                setSelectedIngestTarget(e.target.value as any);
                setSyncResult(null);
                setSyncError(null);
              }}
              disabled={syncMutation.isPending}
              className="w-full px-3 py-2 bg-white dark:bg-[#0D1826] border border-slate-300 dark:border-slate-700 rounded-lg text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus:border-teal-500 font-sans"
            >
              <option value="newsdata_india">NewsData.io — Indian Publishers (country='in')</option>
              <option value="newsdata_global">NewsData.io — Global Latest (international)</option>
              <option value="newsdata_intl_india">
                NewsData.io — Intl Coverage on India (excludecountry='in', q='India')
              </option>
              <option value="rss">
                Curated Indian RSS Feeds ({rssFeedCount > 0 ? rssFeedCount : 'national + regional'})
              </option>
              <option value="gdelt">GDELT 2.0 DOC API (Global Monitored)</option>
              <option value="all">All Channels (Parallel Sync)</option>
            </select>
          </div>

          <div className="sm:self-end">
            <button
              onClick={() => syncMutation.mutate()}
              disabled={syncInFlight}
              aria-busy={syncInFlight}
              className={`w-full sm:w-auto flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg text-xs font-semibold text-white transition-all shadow-md hover:shadow-lg cursor-pointer ${
                syncInFlight
                  ? 'bg-slate-400 dark:bg-slate-700 cursor-not-allowed'
                  : 'bg-gradient-to-r from-teal-600 via-teal-700 to-emerald-700 hover:from-teal-500 hover:to-emerald-600'
              }`}
            >
              <RotateCw className={`w-3.5 h-3.5 ${syncInFlight ? 'animate-spin' : ''}`} />
              {syncInFlight
                ? statusData?.is_syncing
                  ? 'Ingestion running…'
                  : 'Synchronizing...'
                : 'Trigger Ingestion'}
            </button>
          </div>
        </div>

        {/* Live Quota Governance Display for NewsData.io */}
        {isNewsDataTarget && quota && (
          <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-slate-200 dark:border-slate-800 text-[11px] text-slate-600 dark:text-slate-400">
            <span className="font-semibold text-slate-900 dark:text-slate-100">Application Safety Budget:</span>
            <span>
              Daily Used:{' '}
              <strong className={quota.daily_requests_used >= quota.daily_requests_budget ? 'text-red-600' : 'text-slate-900 dark:text-slate-100'}>
                {quota.daily_requests_used} / {quota.daily_requests_budget}
              </strong>
            </span>
            <span>•</span>
            <span>
              Rolling 15m:{' '}
              <strong className={quota.rolling_15m_used >= quota.rolling_15m_budget ? 'text-red-600' : 'text-slate-900 dark:text-slate-100'}>
                {quota.rolling_15m_used} / {quota.rolling_15m_budget}
              </strong>
            </span>
            <span>•</span>
            <span>
              Budget Remaining:{' '}
              <strong className="text-teal-600 dark:text-teal-400">
                {Math.max(0, quota.daily_requests_budget - quota.daily_requests_used)} requests
              </strong>
            </span>
            {quota.is_exhausted && (
              <span className="ml-auto inline-flex items-center gap-1 text-red-600 font-bold">
                <AlertCircle className="w-3.5 h-3.5" /> Budget Exhausted
              </span>
            )}
          </div>
        )}

        {/* Configuration Notice when NewsData.io Key is Unset */}
        {newsDataDisabled && (
          <div className="p-2.5 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/60 rounded text-[11px] text-amber-800 dark:text-amber-200 flex items-center gap-2">
            <AlertCircle className="w-3.5 h-3.5 shrink-0 text-amber-600" />
            <span>
              <strong>Provider Key Pending:</strong> <code>NEWSDATA_API_KEY</code> is not yet configured. Live upstream calls will cleanly degrade to disabled status until an API key is provided.
            </span>
          </div>
        )}

        {/* Sync Execution Outcome Banner */}
        {syncResult && (
          <div className={`p-3 rounded-lg text-xs border space-y-2 ${syncStatusMeta.tone}`}>
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {syncResult.status === 'success' || syncResult.status === 'success_empty' ? (
                  <CheckCircle className="w-4 h-4 shrink-0 text-emerald-600" />
                ) : (
                  <AlertCircle className="w-4 h-4 shrink-0 text-amber-600" />
                )}
                <span>
                  <strong>Execution Result:</strong>{' '}
                  <span className="font-bold">{syncStatusMeta.label}</span> • Profile{' '}
                  <code>{syncResult.discovery_profile || selectedIngestTarget}</code> executed in{' '}
                  {syncResult.duration_ms.toFixed(0)}ms • Received{' '}
                  <strong>{syncResult.total_fetched}</strong> • Inserted{' '}
                  <strong>{syncResult.new_stored}</strong> new articles • Updated{' '}
                  <strong>{syncResult.updated_stored ?? 0}</strong> • Duplicates{' '}
                  <strong>{syncResult.duplicates_seen ?? 0}</strong>
                  {syncResult.execution_id && (
                    <span className="block text-[10px] opacity-70 mt-0.5">
                      Execution <code>{syncResult.execution_id}</code>
                    </span>
                  )}
                </span>
              </div>

              {syncResult.quota_telemetry && (
                <span className="text-[11px] font-medium bg-white/60 dark:bg-slate-800 px-2 py-0.5 rounded shrink-0">
                  App budget left:{' '}
                  {syncResult.quota_telemetry.daily_requests_budget -
                    syncResult.quota_telemetry.daily_requests_used}
                </span>
              )}
            </div>

            {syncResult.message && <p className="text-[11px] opacity-90">{syncResult.message}</p>}

            {(syncResult.providers ?? []).filter(
              (p) => p.status !== 'success' && p.status !== 'no_results'
            ).length > 0 && (
              <ul className="space-y-0.5 text-[11px] border-t border-amber-200/60 dark:border-amber-800/60 pt-1.5">
                {syncResult.providers
                  .filter((p) => p.status !== 'success' && p.status !== 'no_results')
                  .map((p) => (
                    <li key={`${p.provider_id}-${p.status}`}>
                      <strong>{p.provider_name}</strong>: {p.status}
                      {p.error_category !== 'none' && ` (${p.error_category})`}
                      {p.failed_pages > 0 && ` — ${p.failed_pages} page(s) failed`}
                      {p.cooldown_remaining_seconds > 0 &&
                        ` — cooldown ${Math.round(p.cooldown_remaining_seconds)}s`}
                      {p.error_message ? ` — ${p.error_message}` : ''}
                    </li>
                  ))}
              </ul>
            )}
          </div>
        )}

        {/* Persisted execution history */}
        {recentExecutions.length > 0 && (
          <div className="pt-2 border-t border-slate-200 dark:border-slate-800">
            <h4 className="text-[11px] font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wide mb-1.5">
              Recent Ingestion Executions
            </h4>
            <div className="overflow-x-auto">
              <table className="w-full text-[11px] text-slate-600 dark:text-slate-400">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <th className="py-1 pr-3 font-semibold">Started</th>
                    <th className="py-1 pr-3 font-semibold">Scope</th>
                    <th className="py-1 pr-3 font-semibold">Status</th>
                    <th className="py-1 pr-3 font-semibold">Duration</th>
                    <th className="py-1 pr-3 font-semibold">Received</th>
                    <th className="py-1 pr-3 font-semibold">Inserted</th>
                    <th className="py-1 pr-3 font-semibold">Dupes</th>
                    <th className="py-1 font-semibold">Failed providers</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {recentExecutions.slice(0, 5).map((run) => (
                    <tr key={run.execution_id} className="hover:bg-slate-100/50 dark:hover:bg-slate-800/50">
                      <td className="py-1 pr-3 whitespace-nowrap">
                        {run.started_at ? new Date(run.started_at).toLocaleString() : '—'}
                      </td>
                      <td className="py-1 pr-3">{run.scope}</td>
                      <td className="py-1 pr-3">
                        {runStatusMeta[String(run.status)]?.label ?? run.status}
                      </td>
                      <td className="py-1 pr-3">{Math.round(run.duration_ms)}ms</td>
                      <td className="py-1 pr-3">{run.articles_received}</td>
                      <td className="py-1 pr-3">{run.articles_inserted}</td>
                      <td className="py-1 pr-3">{run.articles_duplicate}</td>
                      <td className="py-1">
                        {run.providers_failed > 0 ? run.providers_failed : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {syncError && (
          <div className="p-2.5 bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900 rounded text-xs text-red-700 dark:text-red-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-600" />
            <span>
              <strong>Ingestion Error:</strong> {syncError}
            </span>
          </div>
        )}
      </div>

      {/* Multi-Axis Filter Toolbar */}
      <div className="bg-white dark:bg-[#101C2C] p-5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-3.5">
        <form onSubmit={handleSearchSubmit} className="flex gap-2.5">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={inputSearch}
              onChange={(e) => setInputSearch(e.target.value)}
              placeholder="Search headline keywords across ingested Indian news archive..."
              className="w-full pl-10 pr-4 py-2 text-xs bg-slate-50 dark:bg-[#0D1826] border border-slate-300 dark:border-slate-700 rounded-lg text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:border-teal-500 font-sans"
            />
          </div>
          <button
            type="submit"
            className="px-5 py-2 bg-gradient-to-r from-slate-900 to-slate-800 dark:from-teal-600 dark:to-emerald-600 hover:from-slate-800 dark:hover:from-teal-500 text-white rounded-lg text-xs font-semibold transition-all shadow-xs cursor-pointer"
          >
            Search Coverage
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-4 pt-2.5 border-t border-slate-100 dark:border-slate-800 text-xs">
          <div className="flex items-center gap-2">
            <span className="text-slate-500 dark:text-slate-400 font-medium">Ingestion Pipe:</span>
            <select
              value={sourceType}
              onChange={(e) => handleFilterChange('source', e.target.value)}
              className="px-3 py-1.5 bg-slate-50 dark:bg-[#0D1826] border border-slate-300 dark:border-slate-700 rounded-lg text-xs text-slate-800 dark:text-slate-200 focus:outline-none focus:border-teal-500 font-sans"
            >
              <option value="all">Source: All (GDELT + RSS + NewsData)</option>
              <option value="rss">Source: Syndicated RSS Only</option>
              <option value="gdelt">Source: GDELT v2 Discovered</option>
              <option value="newsdata">Source: NewsData.io (All Profiles)</option>
              <option value="newsdata_india">Source: NewsData.io (Indian Publishers)</option>
              <option value="newsdata_global">Source: NewsData.io (Global Latest)</option>
              <option value="newsdata_intl_india">Source: NewsData.io (Intl on India)</option>
              <option value="manual">Source: User Submitted</option>
            </select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-slate-500 dark:text-slate-400 font-medium">Ranking Metric:</span>
            <select
              value={sortOrder}
              onChange={(e) => handleFilterChange('sort', e.target.value)}
              className="px-3 py-1.5 bg-slate-50 dark:bg-[#0D1826] border border-slate-300 dark:border-slate-700 rounded-lg text-xs text-slate-800 dark:text-slate-200 focus:outline-none focus:border-teal-500 font-sans"
            >
              <option value="Recency">Sort: Recency (Newest First)</option>
              <option value="Relevance">Sort: Relevance (FTS5 BM25)</option>
              <option value="Oldest">Sort: Chronological (Oldest First)</option>
            </select>
          </div>

          {/* Active Filter Chips */}
          <div className="flex items-center gap-2 ml-auto">
            {query && (
              <FilterChip label="Query" value={query} onRemove={removeSearchFilter} />
            )}
            {sourceType !== 'all' && (
              <FilterChip label="Source" value={sourceType} onRemove={removeSourceFilter} />
            )}
          </div>
        </div>
      </div>

      {/* Methodological Alert Banner */}
      <div className="p-3.5 bg-sky-50 dark:bg-sky-950/30 border border-sky-200 dark:border-sky-900/60 rounded-xl text-xs text-sky-800 dark:text-sky-300 flex items-center justify-between shadow-xs">
        <div>
          <strong>ℹ️ Methodological Note:</strong> Results aggregate open syndicated feeds and GDELT open-data endpoints. Duplicate reports frequently represent wire distribution (PTI/ANI) rather than independent corroboration.
        </div>
        <Link to="/methodology" className="font-bold underline text-[11px] whitespace-nowrap ml-4">
          Review pipeline specs →
        </Link>
      </div>

      {/* Article Results Ledger */}
      {isLoading ? (
        <div className="space-y-4">
          <LoadingSkeleton count={3} className="h-28 rounded-xl" />
        </div>
      ) : error || !data ? (
        <ErrorState
          title="Error Retrieving Articles"
          message="Failed to scan database and retrieve matching article records. Ensure backend is available."
          onRetry={() => queryClient.invalidateQueries({ queryKey: ['articles'] })}
        />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={Search}
          title="No Articles Found"
          description={
            query
              ? `No articles match the keyword "${query}" under the selected filters.`
              : 'No articles currently exist under the selected filters. Try changing or clearing filters.'
          }
          action={
            query || sourceType !== 'all'
              ? {
                  label: 'Clear All Filters',
                  onClick: () => {
                    setInputSearch('');
                    setSearchParams({ page: '1' });
                  },
                }
              : undefined
          }
        />
      ) : (
        <div className="space-y-4">
          <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 px-1">
            <span>
              <strong>{data.pagination.total_items}</strong> records identified • Page {data.pagination.page} of {data.pagination.total_pages}
            </span>
          </div>

          <div className="space-y-3.5">
            {data.items.map((art: Article) => (
              <article
                key={art.id}
                className="bg-white dark:bg-[#101C2C] p-5 sm:p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs hover:shadow-md hover:border-slate-300 dark:hover:border-slate-700 transition-all space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span
                      className={`px-2.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                        art.source_type.toLowerCase() === 'rss'
                          ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                          : art.source_type.toLowerCase() === 'newsdata'
                          ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800'
                          : 'bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800'
                      }`}
                    >
                      {art.source_type}
                    </span>
                    <span className="font-semibold text-slate-800 dark:text-slate-200 flex items-center gap-1">
                      <Building2 className="w-3.5 h-3.5 text-slate-400" />
                      {art.publisher}
                    </span>
                    <span className="text-slate-400">
                      • {new Date(art.published_at).toLocaleString()}
                    </span>
                  </div>

                  {art.relevance_score && art.relevance_score > 0 ? (
                    <span
                      title="Query-relative BM25 lexical match signal; indicates term occurrence in title/summary, not a factual confidence score."
                      className="text-[10px] px-2.5 py-0.5 bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800 font-bold rounded-full cursor-help"
                    >
                      Relevance Match
                    </span>
                  ) : (
                    <span className="text-[10px] px-2.5 py-0.5 bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800 font-bold rounded-full">
                      Archived Still
                    </span>
                  )}
                </div>

                <h3 className="text-lg font-bold font-serif text-[#101C2C] dark:text-[#F7F9FC] leading-snug">
                  {art.title}
                </h3>

                {art.matching_snippet && <SafeSnippet snippet={art.matching_snippet} />}

                {art.summary && !art.matching_snippet && (
                  <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400 leading-relaxed line-clamp-2">
                    {art.summary}
                  </p>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100 dark:border-slate-800 text-xs">
                  <div className="flex items-center gap-2.5">
                    <Link
                      to={`/analyze?text=${encodeURIComponent(art.title)}`}
                      className="px-3 py-1.5 bg-gradient-to-r from-teal-600 to-emerald-600 hover:from-teal-500 hover:to-emerald-500 text-white rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all shadow-xs"
                    >
                      <Cpu className="w-3.5 h-3.5" /> Analyze in Model
                    </Link>

                    <Link
                      to={`/evidence?article_id=${art.id}`}
                      className="px-3 py-1.5 bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                    >
                      <Layers className="w-3.5 h-3.5" /> Trace Provenance & Coverage
                    </Link>

                    <button
                      onClick={() => setSelectedArticle(art)}
                      className="px-3 py-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 rounded-lg text-xs font-semibold cursor-pointer"
                    >
                      Examine Details
                    </button>
                  </div>

                  <a
                    href={sanitizeUrl(art.url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1 text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 font-medium"
                  >
                    Open Source <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              </article>
            ))}
          </div>

          {/* Pagination Controls */}
          {data.pagination.total_pages > 1 && (
            <div className="flex items-center justify-between pt-4 border-t border-slate-200 dark:border-slate-800 text-xs">
              <button
                disabled={page <= 1}
                onClick={() => handleFilterChange('page', String(page - 1))}
                className="px-3.5 py-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-200 font-semibold disabled:opacity-40 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              >
                Previous
              </button>
              <span className="text-slate-600 dark:text-slate-400 font-medium">
                Page {page} of {data.pagination.total_pages}
              </span>
              <button
                disabled={page >= data.pagination.total_pages}
                onClick={() => handleFilterChange('page', String(page + 1))}
                className="px-3.5 py-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-200 font-semibold disabled:opacity-40 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              >
                Next
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
