import React, { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  Activity,
  Clock,
  Download,
  FileSpreadsheet,
  FileText,
  Layers,
  TrendingUp,
} from 'lucide-react';
import { newsApi, getErrorMessage } from '../../services/api';
import type {
  AdvancedInvestigationDossier,
  StoryClusterV2,
  TopicProfile,
} from '../../types/api';

interface Props {
  activeArticleId?: string;
}

export const IntelligenceWorkspacePanel: React.FC<Props> = ({ activeArticleId }) => {
  const [activeTab, setActiveTab] = useState<'stories' | 'topics' | 'dossier'>('stories');
  const [selectedStory, setSelectedStory] = useState<StoryClusterV2 | null>(null);
  const [selectedTopic, setSelectedTopic] = useState<TopicProfile | null>(null);
  const [activeDossier, setActiveDossier] = useState<AdvancedInvestigationDossier | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const storiesQuery = useQuery({
    queryKey: ['coverage', 'stories'],
    queryFn: () => newsApi.getStoryIntelligence({ limit: 60, page: 1, page_size: 12 }),
  });

  const topicsQuery = useQuery({
    queryKey: ['coverage', 'topics'],
    queryFn: () => newsApi.getTopicIntelligence({ limit: 100, page: 1, page_size: 15 }),
  });

  const investigateMutation = useMutation({
    mutationFn: (payload: { source_type: 'article' | 'story' | 'topic'; source_id?: string }) =>
      newsApi.createInvestigation(payload),
    onSuccess: (dossier) => {
      setActiveDossier(dossier);
      setActiveTab('dossier');
      setExportError(null);
    },
  });

  const stories = storiesQuery.data?.items ?? [];
  const effectiveStory = selectedStory ?? stories[0] ?? null;

  const topics = topicsQuery.data?.items ?? [];
  const effectiveTopic = selectedTopic ?? topics[0] ?? null;
  const spikes = topicsQuery.data?.spikes ?? [];
  const emerging = topicsQuery.data?.emerging_candidates ?? [];

  const handleDownloadExport = async (format: 'json' | 'csv' | 'pdf') => {
    if (!activeDossier) return;
    setExportError(null);
    try {
      const blob = await newsApi.exportInvestigationFile(activeDossier.investigation_id, format);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${activeDossier.investigation_id}.${format}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(getErrorMessage(err, `Failed to export ${format.toUpperCase()} dossier.`));
    }
  };

  return (
    <section
      aria-label="Story, Topic, and Dossier Intelligence Workspace"
      className="bg-white dark:bg-[#101C2C] rounded-xl border border-[#CBD5E1]/90 dark:border-slate-800 shadow-xs p-5 space-y-5"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 pb-3">
        <div>
          <h3 className="text-sm font-bold text-[#101C2C] dark:text-slate-100 flex items-center gap-2">
            <Layers className="w-4 h-4 text-teal-600 dark:text-teal-400" />
            Story, Topic & Dossier Intelligence
          </h3>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            Inspect story clusters, deduplicated topic spikes, and traceable 8-section dossiers.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setActiveTab('stories')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              activeTab === 'stories'
                ? 'bg-[#101C2C] text-white dark:bg-teal-600'
                : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            Story Intelligence V2 ({stories.length})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('topics')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              activeTab === 'topics'
                ? 'bg-[#101C2C] text-white dark:bg-teal-600'
                : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            Topics & Spikes ({topics.length})
          </button>
          <button
            type="button"
            onClick={() => {
              if (!activeDossier) {
                investigateMutation.mutate({
                  source_type: 'article',
                  source_id: activeArticleId,
                });
              } else {
                setActiveTab('dossier');
              }
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              activeTab === 'dossier'
                ? 'bg-[#101C2C] text-white dark:bg-teal-600'
                : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            Dossier V2 & Exports
          </button>
        </div>
      </div>

      {activeTab === 'stories' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-5 space-y-2 max-h-96 overflow-y-auto pr-1">
            {storiesQuery.isLoading ? (
              <p className="text-xs text-slate-500">Loading story clusters...</p>
            ) : storiesQuery.isError ? (
              <p className="text-xs text-red-600">
                {getErrorMessage(storiesQuery.error, 'Unable to load story intelligence.')}
              </p>
            ) : stories.length === 0 ? (
              <p className="text-xs text-slate-500">No story clusters found in current window.</p>
            ) : (
              stories.map((story) => (
                <button
                  key={story.cluster_id}
                  type="button"
                  onClick={() => setSelectedStory(story)}
                  className={`w-full text-left p-3 rounded-lg border transition-colors cursor-pointer ${
                    effectiveStory?.cluster_id === story.cluster_id
                      ? 'border-teal-500 bg-teal-50/60 dark:bg-teal-950/30'
                      : 'border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/60'
                  }`}
                >
                  <div className="text-xs font-semibold text-slate-900 dark:text-slate-100 line-clamp-2">
                    {story.canonical_title}
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-2 text-[10px] font-mono text-slate-500 dark:text-slate-400">
                    <span>{story.total_article_count} articles</span>
                    <span>• {story.distinct_publisher_count} publishers</span>
                    <span>• ~{story.identifiable_origin_count} origin(s)</span>
                  </div>
                </button>
              ))
            )}
          </div>

          <div className="lg:col-span-7 space-y-4">
            {effectiveStory && (
              <>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <span className="text-[10px] font-mono text-teal-700 dark:text-teal-300">
                      {effectiveStory.cluster_id}
                    </span>
                    <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                      {effectiveStory.canonical_title}
                    </h4>
                    <p className="text-[11px] text-slate-600 dark:text-slate-300 mt-1">
                      {effectiveStory.explanation}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      investigateMutation.mutate({
                        source_type: 'story',
                        source_id: effectiveStory.cluster_id,
                      })
                    }
                    disabled={investigateMutation.isPending}
                    className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
                  >
                    {investigateMutation.isPending ? 'Generating...' : 'Investigate Story'}
                  </button>
                </div>

                <div className="space-y-2">
                  <div className="text-[11px] font-bold uppercase text-slate-500">
                    Members & Source Relationship Classifications
                  </div>
                  <div className="space-y-1.5 max-h-48 overflow-y-auto">
                    {effectiveStory.members.map((m) => (
                      <div
                        key={m.article.id}
                        className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-800 dark:text-slate-200 truncate">
                            {m.article.publisher}
                          </span>
                          <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                            {m.relationship} ({Math.round(m.similarity * 100)}%)
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-600 dark:text-slate-400 truncate mt-0.5">
                          {m.article.title}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="text-[11px] font-bold uppercase text-slate-500 flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" /> Chronological Timeline
                  </div>
                  <div className="space-y-1 max-h-36 overflow-y-auto">
                    {effectiveStory.timeline.map((evt, i) => (
                      <div
                        key={`${evt.article_id}-${i}`}
                        className="text-[11px] text-slate-600 dark:text-slate-300 flex items-center justify-between gap-2"
                      >
                        <span className="truncate">
                          [{evt.event_type}] {evt.publisher}: {evt.title}
                        </span>
                        <span className="font-mono text-[10px] text-slate-400 shrink-0">
                          {evt.timestamp || 'Undated'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {activeTab === 'topics' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800">
              <div className="text-[10px] font-bold uppercase text-slate-500">Extracted Topics</div>
              <div className="text-lg font-bold mt-0.5">{topics.length}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800">
              <div className="text-[10px] font-bold uppercase text-slate-500">Coverage Spikes</div>
              <div className="text-lg font-bold text-amber-600 mt-0.5">{spikes.length}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800">
              <div className="text-[10px] font-bold uppercase text-slate-500">
                Emerging Candidates
              </div>
              <div className="text-lg font-bold text-teal-600 mt-0.5">{emerging.length}</div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-5 space-y-2 max-h-80 overflow-y-auto pr-1">
              {topicsQuery.isLoading ? (
                <p className="text-xs text-slate-500">Extracting topic profiles...</p>
              ) : topics.length === 0 ? (
                <p className="text-xs text-slate-500">No topics extracted from current datastore.</p>
              ) : (
                topics.map((t) => (
                  <button
                    key={t.topic_id}
                    type="button"
                    onClick={() => setSelectedTopic(t)}
                    className={`w-full text-left p-3 rounded-lg border cursor-pointer ${
                      effectiveTopic?.topic_id === t.topic_id
                        ? 'border-teal-500 bg-teal-50/60 dark:bg-teal-950/30'
                        : 'border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/60'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900 dark:text-slate-100">
                        {t.name}
                      </span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800">
                        {t.emerging_status}
                      </span>
                    </div>
                    <div className="text-[10px] text-slate-500 mt-1 font-mono">
                      {t.unique_story_count} unique stories • {t.total_articles} articles •{' '}
                      {t.distinct_publishers} publishers
                    </div>
                  </button>
                ))
              )}
            </div>

            <div className="lg:col-span-7 space-y-3">
              {effectiveTopic && (
                <>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
                        <TrendingUp className="w-4 h-4 text-teal-600" /> {effectiveTopic.name}
                      </h4>
                      <p className="text-[11px] text-slate-600 dark:text-slate-300 mt-1">
                        {String(effectiveTopic.spike_analysis?.explanation || '')}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        investigateMutation.mutate({
                          source_type: 'topic',
                          source_id: effectiveTopic.topic_id,
                        })
                      }
                      disabled={investigateMutation.isPending}
                      className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
                    >
                      {investigateMutation.isPending ? 'Generating...' : 'Investigate Topic'}
                    </button>
                  </div>

                  <div className="text-xs space-y-1">
                    <span className="font-semibold text-slate-700 dark:text-slate-300">
                      Keywords:{' '}
                    </span>
                    <span className="text-slate-600 dark:text-slate-400">
                      {effectiveTopic.keywords.join(', ') || 'None'}
                    </span>
                  </div>
                  <div className="text-xs space-y-1">
                    <span className="font-semibold text-slate-700 dark:text-slate-300">
                      Entities:{' '}
                    </span>
                    <span className="text-slate-600 dark:text-slate-400">
                      {effectiveTopic.entities.join(', ') || 'None detected'}
                    </span>
                  </div>
                  <div className="space-y-1">
                    <div className="text-[11px] font-bold uppercase text-slate-500 flex items-center gap-1">
                      <Activity className="w-3.5 h-3.5" /> Daily Activity Timeline
                    </div>
                    <div className="space-y-1 max-h-36 overflow-y-auto">
                      {effectiveTopic.activity_timeline.map((bucket) => (
                        <div
                          key={bucket.date}
                          className="text-[11px] font-mono text-slate-600 dark:text-slate-300 flex justify-between"
                        >
                          <span>{bucket.date}</span>
                          <span>
                            {bucket.unique_story_count} stories / {bucket.raw_article_count} articles
                            ({bucket.distinct_publishers} publishers)
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'dossier' && (
        <div className="space-y-4">
          {investigateMutation.isPending ? (
            <p className="text-xs text-slate-500">Generating traceable 8-section dossier...</p>
          ) : !activeDossier ? (
            <div className="text-xs text-slate-500">
              Select a story or topic, or generate an article investigation dossier.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-teal-100 dark:bg-teal-950 text-teal-800 dark:text-teal-300">
                    {activeDossier.investigation_id} ({activeDossier.source_type})
                  </span>
                  <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100 mt-1">
                    {activeDossier.executive_overview?.title}
                  </h4>
                  <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                    {activeDossier.executive_overview?.concise_overview}
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => void handleDownloadExport('json')}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" /> JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDownloadExport('csv')}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-teal-700 text-white text-xs font-semibold cursor-pointer"
                  >
                    <FileSpreadsheet className="w-3.5 h-3.5" /> CSV
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDownloadExport('pdf')}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-700 text-white text-xs font-semibold cursor-pointer"
                  >
                    <FileText className="w-3.5 h-3.5" /> PDF
                  </button>
                </div>
              </div>

              {exportError && (
                <p role="alert" className="text-xs text-red-600">
                  {exportError}
                </p>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 space-y-1">
                  <div className="font-bold text-slate-800 dark:text-slate-200">
                    B. Story & D. Publisher Context
                  </div>
                  <div>
                    Articles: {activeDossier.story_context?.total_articles ?? 0} | Publishers:{' '}
                    {activeDossier.story_context?.distinct_publishers ?? 0} | Est. Origins:{' '}
                    {activeDossier.story_context?.identifiable_origin_count ?? 0}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {activeDossier.publisher_analysis?.independence_note}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 space-y-1">
                  <div className="font-bold text-slate-800 dark:text-slate-200">
                    E. Fact-Checks & H. Limitations
                  </div>
                  <div>
                    Fact-Check State: {activeDossier.evidence_and_fact_checks?.fact_check_state} (
                    {activeDossier.evidence_and_fact_checks?.matches?.length ?? 0} matches)
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {(activeDossier.methodology_and_limitations?.limitations ?? [])[0]}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
};
