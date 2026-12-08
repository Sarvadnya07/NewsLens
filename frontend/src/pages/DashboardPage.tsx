import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { newsApi, getErrorMessage } from '../services/api';
import type { Article } from '../types/api';
import { sanitizeUrl } from '../utils/security';
import {
  RefreshCw,
  ExternalLink,
  Cpu,
  Activity,
  ArrowRight,
  Sparkles,
  Newspaper,
  Image as ImageIcon,
  AlertTriangle,
  Layers,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageHeader } from '../components/ui/PageHeader';
import { KPIStatCard } from '../components/ui/KPIStatCard';
import { ArticleDetailModal } from '../components/ui/ArticleDetailModal';
import { ErrorState } from '../components/ui/ErrorState';
import { EmptyState } from '../components/ui/EmptyState';

export const DashboardPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [quickText, setQuickText] = useState('');
  const [activeTab, setActiveTab] = useState<'all' | 'gdelt' | 'rss' | 'newsdata'>('all');
  const [failedImages, setFailedImages] = useState<Record<string, boolean>>({});
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);

  const {
    data: summary,
    isLoading: isSummaryLoading,
    error: summaryError,
    refetch: refetchSummary,
  } = useQuery({
    queryKey: ['dashboard'],
    queryFn: () => newsApi.getDashboardSummary(),
  });

  const { data: ingestionStatus } = useQuery({
    queryKey: ['ingestionStatus'],
    queryFn: () => newsApi.getIngestionStatus(),
    refetchInterval: 30000,
  });

  const { data: clusters } = useQuery({
    queryKey: ['coverage', 'clusters'],
    queryFn: () => newsApi.getCoverageClusters(5).catch(() => []),
  });

  const screenMutation = useMutation({
    mutationFn: (text: string) => newsApi.analyzeArticle({ text }),
  });

  const refreshMutation = useMutation({
    mutationFn: () => newsApi.triggerRefresh({ source_type: 'all' }),
    onMutate: () => {
      setRefreshError(null);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['ingestionStatus'] });
      void queryClient.invalidateQueries({ queryKey: ['coverage'] });
      void queryClient.invalidateQueries({ queryKey: ['integrations-overview'] });
      void queryClient.invalidateQueries({ queryKey: ['articles'] });
    },
    onError: (err) => {
      setRefreshError(getErrorMessage(err, 'Unable to refresh sources.'));
    },
  });

  const handleImageError = (articleId: string) => {
    setFailedImages((prev) => ({ ...prev, [articleId]: true }));
  };

  if (isSummaryLoading) {
    return (
      <div className="space-y-6">
        <div className="h-16 bg-slate-200 dark:bg-slate-800 rounded-xl animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-32 bg-white dark:bg-[#101C2C] rounded-xl border border-slate-200 dark:border-slate-800 p-5 animate-pulse" />
          ))}
        </div>
        <div className="h-96 bg-white dark:bg-[#101C2C] rounded-xl border border-slate-200 dark:border-slate-800 p-6 animate-pulse" />
      </div>
    );
  }

  if (summaryError || !summary) {
    const syncMessage = getErrorMessage(
      summaryError,
      'Unable to reach the FastAPI intelligence service. If the backend just spun up from idle sleep, retry in a few seconds.',
    );
    return (
      <ErrorState
        title="Observatory Synchronization Failure"
        message={syncMessage}
        onRetry={() => {
          void queryClient.invalidateQueries({ queryKey: ['health-ready'] });
          void refetchSummary();
        }}
      />
    );
  }

  const filteredArticles = summary.recent_articles.filter((art: Article) => {
    if (activeTab === 'gdelt') return art.source_type.toLowerCase() === 'gdelt';
    if (activeTab === 'rss') return art.source_type.toLowerCase() === 'rss';
    if (activeTab === 'newsdata') return art.source_type.toLowerCase() === 'newsdata';
    return true;
  });

  // Strict hard limit enforcement: max 10 stories on Dashboard
  const top10Articles = filteredArticles.slice(0, 10);
  const featuredArticle = top10Articles.length > 0 ? top10Articles[0] : null;
  const compactArticles = top10Articles.slice(1);

  // Check for any operational notices
  const providers = ingestionStatus?.providers || [];
  const rateLimitedProviders = providers.filter((p) => p.status === 'rate_limited');
  const needsCredentialProviders = providers.filter((p) => p.credential_configured === false && p.enabled);

  return (
    <div className="space-y-8">
      {/* Article Detail Modal */}
      <ArticleDetailModal
        article={selectedArticle}
        isOpen={Boolean(selectedArticle)}
        onClose={() => setSelectedArticle(null)}
      />

      {/* Page Header */}
      <PageHeader
        badgeText="REAL-TIME INDIAN MEDIA OBSERVABILITY"
        badgeDotColor="bg-emerald-500"
        title="Overview"
        subtitle="Finite, curated intelligence observatory. Bounded strictly to 10 top stories with verified recency, publisher diversity guarantees, and provenance tracing."
        actions={
          <button
            onClick={() => refreshMutation.mutate()}
            disabled={refreshMutation.isPending}
            className="flex items-center gap-1.5 px-3.5 py-2 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded-lg text-xs font-semibold text-slate-800 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-slate-800/80 disabled:opacity-60 shadow-xs cursor-pointer transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshMutation.isPending ? 'animate-spin' : ''}`} />
            {refreshMutation.isPending ? 'Refreshing...' : 'Refresh Sources'}
          </button>
        }
      />

      {refreshError && (
        <div
          role="alert"
          className="p-3.5 bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900 rounded-xl text-xs text-red-800 dark:text-red-200 flex items-center justify-between gap-3 shadow-xs"
        >
          <div className="flex items-center gap-2 min-w-0">
            <AlertTriangle className="w-4 h-4 text-red-600 dark:text-red-400 shrink-0" />
            <span className="truncate">{refreshError}</span>
          </div>
          <button
            type="button"
            onClick={() => setRefreshError(null)}
            className="px-2.5 py-1 rounded-md border border-red-300 dark:border-red-800 bg-white dark:bg-red-950/50 text-red-700 dark:text-red-200 hover:bg-red-100 dark:hover:bg-red-900/50 font-semibold shrink-0 cursor-pointer transition-colors"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Operational Notices (Derived from real provider telemetry) */}
      {(rateLimitedProviders.length > 0 || needsCredentialProviders.length > 0) && (
        <div className="p-3.5 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/60 rounded-xl text-xs text-amber-900 dark:text-amber-200 flex items-start gap-3 shadow-xs">
          <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="space-y-1.5">
            <span className="font-bold">Operational Notice:</span>
            {rateLimitedProviders.map((p) => {
              const remaining = Math.max(0, Math.round(p.cooldown_remaining_seconds ?? 0));
              const lastAttempt = p.last_attempt_at
                ? new Date(p.last_attempt_at).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                  })
                : 'Unknown';
              return (
                <p key={p.provider_id}>
                  <strong>{p.provider_name}</strong> ({p.error_category || 'rate_limited'}) &mdash; Last failure: {lastAttempt}.{' '}
                  {remaining > 0
                    ? `Cooldown active (${remaining}s remaining; retry deferred until cooldown expires).`
                    : 'Cooldown elapsed (eligible for retry).'}
                </p>
              );
            })}
            {needsCredentialProviders.length > 0 && (
              <p>
                <strong>Configuration required</strong> for: {needsCredentialProviders.map((p) => p.provider_name).join(', ')}. Set{' '}
                <code>NEWSDATA_API_KEY</code> in the backend hosting environment (e.g., Render) to enable full upstream streams.
              </p>
            )}
          </div>
        </div>
      )}

      {/* 4-Box Key Metrics Layout */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <KPIStatCard
          label="ARTICLES RETRIEVED"
          value={summary.total_articles}
          badge="LIVE SYNC"
          badgeColor="bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800"
          accentGradient="bg-gradient-to-r from-blue-600 via-indigo-600 to-sky-400"
          description="Distinct stored records across GDELT v2, configured Indian RSS feeds, and NewsData.io."
          statusText="Active"
        />

        <KPIStatCard
          label="ACTIVE SOURCES"
          value={summary.active_sources_count}
          subValue={`/ ${summary.total_configured_sources} configured`}
          badge="MONITORED"
          badgeColor="bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800"
          accentGradient="bg-gradient-to-r from-emerald-600 via-teal-600 to-cyan-500"
          description="GDELT 2.0 Doc API + verified English & Hindi national news syndicates."
        />

        <KPIStatCard
          label="COVERAGE CLUSTERS"
          value={summary.coverage_clusters_count}
          subValue="stories"
          badge="DENSE NODES"
          badgeColor="bg-purple-50 dark:bg-purple-950/40 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800"
          accentGradient="bg-gradient-to-r from-purple-600 via-violet-600 to-fuchsia-500"
          description="Cross-publisher story groupings with pairwise similarity cosine ≥ 0.55."
        />

        <KPIStatCard
          label="FACT-CHECK MATCHES"
          value={summary.fact_check_matches_count}
          subValue="archived claims"
          badge="INDEXED"
          badgeColor="bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800"
          accentGradient="bg-gradient-to-r from-amber-500 via-orange-500 to-yellow-500"
          description="Indexed ClaimReview fact-check records available for BM25Plus retrieval."
        />
      </div>

      {/* Main Grid: Editorial Top 10 Layout (Left) & Right-Rail Widgets */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-8">
        {/* Left Column: Top 10 Editorial Experience */}
        <div className="xl:col-span-8 space-y-6">
          {/* Header & Source Filter Tabs */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 pb-3.5">
            <div className="flex items-center gap-2">
              <span className="px-3 py-1.5 bg-gradient-to-r from-slate-900 to-slate-800 dark:from-slate-800 dark:to-slate-700 text-white text-xs font-bold rounded-lg flex items-center gap-2 shadow-sm border border-slate-700">
                <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                <span>Curated Top Stories</span>
              </span>
              <span className="text-xs text-slate-600 dark:text-slate-400 font-medium bg-slate-100 dark:bg-slate-800 px-2.5 py-1 rounded-md border border-slate-200 dark:border-slate-700">
                Showing {top10Articles.length} of {Math.min(10, summary.top_stories_limit || 10)} max
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-slate-800/80 p-1 rounded-lg border border-slate-200 dark:border-slate-700">
              <button
                onClick={() => setActiveTab('all')}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === 'all'
                    ? 'bg-slate-900 dark:bg-teal-600 text-white shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                All Sources
              </button>
              <button
                onClick={() => setActiveTab('gdelt')}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === 'gdelt'
                    ? 'bg-blue-600 text-white shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-blue-600'
                }`}
              >
                GDELT
              </button>
              <button
                onClick={() => setActiveTab('rss')}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === 'rss'
                    ? 'bg-emerald-600 text-white shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-emerald-600'
                }`}
              >
                RSS
              </button>
              <button
                onClick={() => setActiveTab('newsdata')}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === 'newsdata'
                    ? 'bg-amber-600 text-white shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-amber-600'
                }`}
              >
                NewsData
              </button>
            </div>
          </div>

          {top10Articles.length === 0 ? (
            <EmptyState
              icon={Newspaper}
              title="No Top Stories Available"
              description="No articles found matching the current source filter. Try selecting 'All Sources' or syncing data feeds."
              action={{
                label: 'Reset Filter',
                onClick: () => setActiveTab('all'),
              }}
            />
          ) : (
            <div className="space-y-6">
              {/* FEATURED STORY (1 Story with Prominent Layout) */}
              {featuredArticle && (
                <article
                  data-testid="featured-story"
                  className="bg-white dark:bg-[#101C2C] rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm hover:shadow-md hover:border-slate-300 dark:hover:border-slate-700 transition-all overflow-hidden"
                >
                  <div className="relative">
                    {featuredArticle.image_url && !failedImages[featuredArticle.id] ? (
                      <div className="relative h-72 sm:h-80 xl:h-96 w-full bg-slate-900 overflow-hidden">
                        <img
                          src={featuredArticle.image_url}
                          alt={featuredArticle.title}
                          onError={() => handleImageError(featuredArticle.id)}
                          className="w-full h-full object-cover transition-transform duration-700 hover:scale-105"
                        />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/30 to-transparent" />
                        <div className="absolute top-4 left-4 flex items-center gap-2">
                          <span className="px-3 py-1 rounded-md bg-amber-500 text-black text-[10px] font-black uppercase tracking-wider shadow">
                            ★ FEATURED LEAD STORY
                          </span>
                          <span className="px-2.5 py-1 rounded-md bg-black/60 backdrop-blur-xs text-white text-[10px] font-bold uppercase tracking-wider">
                            {featuredArticle.source_type}
                          </span>
                        </div>
                        <div className="absolute bottom-4 left-5 right-5 flex items-center justify-between text-xs text-white/95">
                          <span className="font-semibold text-sm">{featuredArticle.publisher}</span>
                          <span className="text-xs text-white/80 font-mono">
                            {new Date(featuredArticle.published_at).toLocaleString()}
                          </span>
                        </div>
                      </div>
                    ) : (
                      <div className="h-56 sm:h-64 w-full bg-gradient-to-br from-[#08121E] via-[#0E2034] to-[#060E18] p-6 sm:p-8 flex flex-col justify-between text-white relative overflow-hidden">
                        <div className="absolute inset-0 opacity-10 bg-[radial-gradient(#20C7B7_1px,transparent_1px)] [background-size:16px_16px] pointer-events-none" />
                        <div className="absolute -right-8 -bottom-8 opacity-10 pointer-events-none">
                          <Newspaper className="w-64 h-64 text-white" />
                        </div>
                        <div className="flex items-center justify-between relative z-10">
                          <div className="flex items-center gap-2">
                            <span className="px-3 py-1 rounded-md bg-gradient-to-r from-amber-400 to-orange-500 text-black text-[10px] font-black uppercase tracking-wider shadow">
                              ★ FEATURED LEAD STORY
                            </span>
                            <span className="px-2.5 py-1 rounded-md bg-white/15 backdrop-blur-xs text-white text-[10px] font-bold uppercase tracking-wider border border-white/10">
                              {featuredArticle.source_type}
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5 text-slate-300 text-xs font-medium">
                            <ImageIcon className="w-4 h-4 text-teal-400" />
                            <span>Editorial Archival View</span>
                          </div>
                        </div>
                        <div className="flex items-center justify-between text-xs text-white/90 border-t border-white/15 pt-3 relative z-10">
                          <span className="font-bold tracking-wide text-amber-300 text-sm">
                            {featuredArticle.publisher}
                          </span>
                          <span className="text-xs text-slate-300 font-mono">
                            {new Date(featuredArticle.published_at).toLocaleString()}
                          </span>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Featured Content Details */}
                  <div className="p-6 sm:p-7 space-y-3.5">
                    <h3 className="text-xl sm:text-2xl xl:text-3xl font-bold font-serif text-[#101C2C] dark:text-[#F7F9FC] leading-snug">
                      {featuredArticle.title}
                    </h3>

                    {featuredArticle.summary && (
                      <p className="text-sm xl:text-base text-slate-600 dark:text-slate-300 leading-relaxed line-clamp-3 font-normal">
                        {featuredArticle.summary}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center justify-between pt-4 border-t border-slate-100 dark:border-slate-800 gap-4 text-xs">
                      <div className="flex items-center gap-4">
                        <Link
                          to={`/evidence?article_id=${featuredArticle.id}`}
                          className="text-teal-600 dark:text-teal-400 hover:text-teal-700 font-bold flex items-center gap-1"
                        >
                          Examine Coverage <ArrowRight className="w-3.5 h-3.5" />
                        </Link>
                        <Link
                          to={`/analyze?text=${encodeURIComponent(featuredArticle.title)}`}
                          className="text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white font-medium"
                        >
                          Screen in ML Analyzer
                        </Link>
                        <button
                          onClick={() => setSelectedArticle(featuredArticle)}
                          className="text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 font-medium cursor-pointer"
                        >
                          Quick Inspect
                        </button>
                      </div>

                      <a
                        href={sanitizeUrl(featuredArticle.url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex items-center gap-1.5 text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 font-semibold"
                      >
                        Read Source Article <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    </div>
                  </div>
                </article>
              )}

              {/* COMPACT STORIES (Up to 9 stories in a responsive grid) */}
              {compactArticles.length > 0 && (
                <div className="space-y-3.5">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider px-1">
                    <span>Selected Briefings ({compactArticles.length})</span>
                    <span>Finite Curated Feed (3×3 Grid)</span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4.5" data-testid="compact-stories-grid">
                    {compactArticles.map((article: Article) => (
                      <article
                        key={article.id}
                        data-testid="compact-story-card"
                        className="bg-white dark:bg-[#101C2C] p-4.5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs hover:shadow-md hover:border-slate-300 dark:hover:border-slate-700 transition-all flex flex-col justify-between space-y-3 group"
                      >
                        <div className="space-y-2.5">
                          <div className="flex items-center justify-between text-xs">
                            <div className="flex items-center gap-1.5 overflow-hidden">
                              <span
                                className={`px-2 py-0.5 rounded text-[9px] font-bold uppercase tracking-wider shrink-0 ${
                                  article.source_type.toLowerCase() === 'rss'
                                    ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                                    : article.source_type.toLowerCase() === 'newsdata'
                                    ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800'
                                    : 'bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800'
                                }`}
                              >
                                {article.source_type}
                              </span>
                              <span className="font-semibold text-slate-800 dark:text-slate-200 truncate max-w-[130px]">
                                {article.publisher}
                              </span>
                            </div>
                            <span className="text-[10px] text-slate-400 font-mono shrink-0">
                              {new Date(article.published_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                            </span>
                          </div>

                          {article.image_url && !failedImages[article.id] && (
                            <div className="w-full h-32 bg-slate-100 dark:bg-slate-800 rounded-lg overflow-hidden">
                              <img
                                src={article.image_url}
                                alt={article.title}
                                onError={() => handleImageError(article.id)}
                                className="w-full h-full object-cover transition-transform duration-500 hover:scale-105"
                              />
                            </div>
                          )}

                          <h4 className="text-sm font-bold text-[#101C2C] dark:text-[#F7F9FC] font-serif leading-snug line-clamp-2">
                            {article.title}
                          </h4>

                          {article.summary && (
                            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed line-clamp-2">
                              {article.summary}
                            </p>
                          )}
                        </div>

                        <div className="flex items-center justify-between pt-2.5 border-t border-slate-100 dark:border-slate-800 text-xs">
                          <Link
                            to={`/evidence?article_id=${article.id}`}
                            className="text-teal-600 dark:text-teal-400 hover:text-teal-700 font-semibold text-[11px] flex items-center gap-0.5"
                          >
                            Examine <ArrowRight className="w-3 h-3" />
                          </Link>

                          <button
                            onClick={() => setSelectedArticle(article)}
                            className="text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 text-[11px] cursor-pointer"
                          >
                            Inspect
                          </button>
                        </div>
                      </article>
                    ))}
                  </div>
                </div>
              )}

              {/* Emerging Coverage Story Clusters Section */}
              {clusters && clusters.length > 0 && (
                <div className="p-5 bg-white dark:bg-[#101C2C] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-3.5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Layers className="w-4 h-4 text-purple-600 dark:text-purple-400" />
                      <h4 className="font-bold text-sm text-slate-900 dark:text-slate-100">
                        Emerging Story Clusters & Multi-Publisher Coverage
                      </h4>
                    </div>
                    <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">
                      Threshold Cosine ≥ 0.55
                    </span>
                  </div>

                  <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                    Automated story clusters group articles reporting on related developments. Note: Multiple publisher counts reflect syndicate distribution as well as independent reporting.
                  </p>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                    {clusters.slice(0, 4).map((cluster, idx: number) => {
                      const clusterTitle =
                        cluster.primary_article?.title || `Cluster #${idx + 1}`;
                      const articleCount =
                        cluster.total_coverage_count ??
                        1 + (cluster.related_articles?.length ?? 0);
                      const publisherCount = cluster.publishers?.length ?? 1;
                      const evidenceHref = cluster.primary_article?.id
                        ? `/evidence?article_id=${encodeURIComponent(cluster.primary_article.id)}`
                        : '/evidence';

                      return (
                        <div
                          key={cluster.primary_article?.id || idx}
                          className="p-3 bg-slate-50 dark:bg-slate-900/60 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2 text-xs">
                            <span className="font-semibold text-slate-800 dark:text-slate-200 truncate max-w-[200px]">
                              {clusterTitle}
                            </span>
                            <span className="text-[10px] px-2 py-0.5 rounded bg-purple-50 dark:bg-purple-950 text-purple-700 dark:text-purple-300 font-bold border border-purple-200 dark:border-purple-800 shrink-0">
                              {articleCount} {articleCount === 1 ? 'article' : 'articles'}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400 flex items-center justify-between">
                            <span>
                              {publisherCount} distinct {publisherCount === 1 ? 'publisher' : 'publishers'}
                            </span>
                            <Link
                              to={evidenceHref}
                              className="text-teal-600 dark:text-teal-400 font-medium hover:underline"
                            >
                              Graph View →
                            </Link>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right Column: Quick Article Screening, Ingestion Health & Publisher Density */}
        <div className="xl:col-span-4 space-y-6">
          {/* Quick Screening Widget */}
          <div className="bg-white dark:bg-[#101C2C] p-5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Cpu className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                <h4 className="font-bold text-sm text-slate-900 dark:text-slate-100">Quick Article Screening</h4>
              </div>
              <span className="text-[10px] font-bold text-slate-500 uppercase bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded">
                Fast Inference
              </span>
            </div>

            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Evaluate claim syntax or unverified headlines against trained linguistic distortion benchmarks.
            </p>

            <textarea
              rows={4}
              value={quickText}
              onChange={(e) => setQuickText(e.target.value)}
              placeholder="Paste headline or text excerpt to screen for linguistic framing anomalies..."
              className="w-full p-3 text-xs bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg focus:outline-none focus:border-teal-500 font-sans text-slate-800 dark:text-slate-200 placeholder-slate-400"
            />

            <div className="flex items-center justify-between">
              <button
                onClick={() => setQuickText('')}
                className="text-xs text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
              >
                Clear input
              </button>
              <button
                onClick={() => quickText.trim() && screenMutation.mutate(quickText)}
                disabled={screenMutation.isPending || !quickText.trim()}
                className="px-4 py-2 bg-gradient-to-r from-teal-600 to-emerald-600 hover:from-teal-500 hover:to-emerald-500 text-white rounded-lg text-xs font-semibold transition-all disabled:opacity-50 shadow-sm cursor-pointer"
              >
                {screenMutation.isPending ? 'Screening...' : 'Run Screening'}
              </button>
            </div>

            {/* Screening Result if executed */}
            {screenMutation.data && (
              <div className="p-3 bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg text-xs space-y-2 mt-3">
                <div className="flex items-center justify-between font-semibold">
                  <span className="text-slate-800 dark:text-slate-200">Predicted Signal:</span>
                  <span className="px-2 py-0.5 rounded bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300 font-bold border border-amber-200 dark:border-amber-800">
                    {screenMutation.data.screening.label}
                  </span>
                </div>
                <div className="text-[11px] text-slate-500 font-mono">
                  Confidence: {(screenMutation.data.screening.confidence * 100).toFixed(1)}%
                </div>
                <p className="text-[11px] text-slate-600 dark:text-slate-400 border-t border-slate-200 dark:border-slate-800 pt-1 leading-relaxed">
                  {screenMutation.data.screening.explanation}
                </p>
              </div>
            )}

            <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-900/60 rounded-lg text-[11px] text-emerald-800 dark:text-emerald-300 leading-relaxed">
              <strong>ℹ️ Probabilistic ML signal:</strong> Does not establish empirical validity or factual truth. Requires editorial cross-referencing.
            </div>
          </div>

          {/* Publisher Density Visualizer */}
          {summary.publishers_distribution && Object.keys(summary.publishers_distribution).length > 0 && (
            <div className="bg-white dark:bg-[#101C2C] p-5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-3.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Newspaper className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                  <h4 className="font-bold text-sm text-slate-900 dark:text-slate-100">Top Publisher Density</h4>
                </div>
                <span className="text-[10px] text-slate-500 font-mono">Diversity Metric</span>
              </div>
              <div className="space-y-2.5">
                {Object.entries(summary.publishers_distribution)
                  .sort((a, b) => b[1] - a[1])
                  .slice(0, 4)
                  .map(([pub, count], idx) => {
                    const pct = Math.min(Math.round((count / (summary.total_articles || 1)) * 100), 100);
                    return (
                      <div key={idx} className="space-y-1">
                        <div className="flex justify-between text-xs">
                          <span className="font-semibold text-slate-800 dark:text-slate-200 truncate max-w-[190px]">
                            {pub}
                          </span>
                          <span className="text-slate-500 text-[11px] font-mono tabular-nums">
                            {count} ({pct}%)
                          </span>
                        </div>
                        <div className="w-full h-1.5 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-gradient-to-r from-teal-500 to-emerald-500 rounded-full"
                            style={{ width: `${Math.max(pct, 5)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
              </div>
            </div>
          )}

          {/* Source Ingestion Health */}
          <div className="bg-white dark:bg-[#101C2C] p-5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                <h4 className="font-bold text-sm text-slate-900 dark:text-slate-100">Source Ingestion Health</h4>
              </div>
              <span className="text-[10px] font-bold text-emerald-700 dark:text-emerald-300 flex items-center gap-1 bg-emerald-50 dark:bg-emerald-950 px-2 py-0.5 rounded border border-emerald-200 dark:border-emerald-800">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                {summary.active_sources_count} / {summary.total_configured_sources} Active
              </span>
            </div>

            <div className="space-y-2.5 text-xs">
              {summary.source_statuses.slice(0, 4).map((src: any, i: number) => (
                <div
                  key={i}
                  className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800"
                >
                  <div>
                    <div className="font-semibold text-slate-800 dark:text-slate-200">{src.source_name}</div>
                    <div className="text-[10px] text-slate-400">
                      Fetched: {src.items_fetched} articles • {src.last_fetched_at ? new Date(src.last_fetched_at).toLocaleDateString() : 'Active'}
                    </div>
                  </div>
                  <span
                    className={`text-[10px] px-2 py-0.5 font-bold rounded ${
                      src.last_status === 'success' || src.last_status === 'active' || src.status === 'healthy'
                        ? 'bg-emerald-50 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                        : 'bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800'
                    }`}
                  >
                    {(src.last_status || src.status || 'active').toUpperCase()}
                  </span>
                </div>
              ))}
            </div>

            <div className="pt-2 border-t border-slate-100 dark:border-slate-800">
              <Link
                to="/integrations"
                className="text-xs font-semibold text-teal-600 dark:text-teal-400 hover:underline flex items-center justify-between"
              >
                <span>Manage All Providers & Quotas</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
