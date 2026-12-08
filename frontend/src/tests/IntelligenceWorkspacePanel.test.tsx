import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { newsApi } from '../services/api';
import { IntelligenceWorkspacePanel } from '../components/intelligence/IntelligenceWorkspacePanel';

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <IntelligenceWorkspacePanel activeArticleId="art-1" />
    </QueryClientProvider>,
  );
}

describe('IntelligenceWorkspacePanel', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(newsApi, 'getStoryIntelligence').mockResolvedValue({
      total: 1,
      page: 1,
      page_size: 12,
      items: [
        {
          cluster_id: 'story_abc123',
          canonical_title: 'RBI keeps repo rate steady at 6.5%',
          summary: 'Monetary policy committee held rates.',
          primary_article: {
            id: 'art-1',
            title: 'RBI keeps repo rate steady at 6.5%',
            publisher: 'The Hindu',
            url: 'https://example.com/1',
            published_at: '2026-12-07T10:00:00Z',
            ingested_at: '2026-12-07T10:05:00Z',
            source_type: 'rss',
            summary: 'Monetary policy committee held rates.',
          },
          members: [
            {
              article: {
                id: 'art-1',
                title: 'RBI keeps repo rate steady at 6.5%',
                publisher: 'The Hindu',
                url: 'https://example.com/1',
                published_at: '2026-12-07T10:00:00Z',
                ingested_at: '2026-12-07T10:05:00Z',
                source_type: 'rss',
                summary: 'Monetary policy committee held rates.',
              },
              is_primary: true,
              similarity: 1.0,
              title_similarity: 1.0,
              description_similarity: 1.0,
              keyword_overlap: 1.0,
              relationship: 'confirmed_duplicate',
              relationship_confidence: 1.0,
              is_deterministic_fact: true,
              evidence: ['Canonical representative'],
            },
          ],
          publishers: ['The Hindu'],
          total_article_count: 1,
          distinct_publisher_count: 1,
          identifiable_origin_count: 1,
          unknown_publisher_count: 0,
          suspected_syndicated_groups: [],
          timeline: [
            {
              article_id: 'art-1',
              title: 'RBI keeps repo rate steady at 6.5%',
              publisher: 'The Hindu',
              event_type: 'first_observed',
              timestamp: '2026-12-07T10:00:00Z',
            },
          ],
          publisher_participation: [],
          explanation: 'Grouped 1 article across 1 publisher.',
        },
      ],
    });

    vi.spyOn(newsApi, 'getTopicIntelligence').mockResolvedValue({
      total: 1,
      page: 1,
      page_size: 15,
      spikes: [],
      emerging_candidates: [],
      methodology: 'Deduplicated topic extraction.',
      items: [
        {
          topic_id: 'top_rbi',
          name: 'RBI',
          normalized_slug: 'rbi',
          keywords: ['repo', 'inflation'],
          entities: ['RBI'],
          article_ids: ['art-1'],
          story_cluster_ids: ['story_abc123'],
          publishers: ['The Hindu'],
          total_articles: 1,
          unique_story_count: 1,
          distinct_publishers: 1,
          activity_timeline: [
            {
              date: '2026-12-07',
              raw_article_count: 1,
              unique_story_count: 1,
              distinct_publishers: 1,
            },
          ],
          publisher_timeline: [],
          spike_analysis: { is_spike: false, explanation: 'Single day observed.' },
          emerging_status: 'insufficient_data',
          related_topics: [],
        },
      ],
    });

    vi.spyOn(newsApi, 'createInvestigation').mockResolvedValue({
      schema_version: '2.0',
      investigation_id: 'INV-STR-ABC123',
      source_type: 'story',
      source_id: 'story_abc123',
      created_at: '2026-12-08T10:00:00Z',
      generated_at: '2026-12-08T10:00:00Z',
      executive_overview: {
        title: 'RBI keeps repo rate steady at 6.5%',
        concise_overview: 'Traceable story investigation.',
      },
      story_context: { total_articles: 1, distinct_publishers: 1, identifiable_origin_count: 1 },
      chronological_timeline: [],
      publisher_analysis: { independence_note: 'Publisher count is not independent corroboration.' },
      evidence_and_fact_checks: { fact_check_state: 'NO MATCH', matches: [] },
      source_provenance: {},
      topic_context: {},
      ml_screening: {},
      methodology_and_limitations: { limitations: ['Lexical inference only.'] },
    });
  });

  it('switches between Story V2, Topics, and generates a Dossier with export buttons', async () => {
    renderPanel();

    expect((await screen.findAllByText('RBI keeps repo rate steady at 6.5%')).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: /Topics & Spikes/ }));
    expect((await screen.findAllByText('RBI')).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: 'Investigate Topic' }));
    expect(await screen.findByText(/INV-STR-ABC123/)).toBeDefined();
    expect(screen.getByRole('button', { name: /JSON/ })).toBeDefined();
    expect(screen.getByRole('button', { name: /CSV/ })).toBeDefined();
    expect(screen.getByRole('button', { name: /PDF/ })).toBeDefined();
  });
});
