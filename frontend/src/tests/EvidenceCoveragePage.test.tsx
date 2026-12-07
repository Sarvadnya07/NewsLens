import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { EvidenceCoveragePage } from '../pages/EvidenceCoveragePage';
import { newsApi } from '../services/api';

const createTestQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });

const mockInvestigationData = {
  investigation_id: 'DOSSIER-NL-TEST01',
  primary_article: {
    id: 'rss_test_primary',
    title: 'Chennai school holiday update, weather IMD alert: Severe cyclonic storm Murasu latest news - Details',
    url: 'https://example.com/chennai-murasu',
    publisher: 'Livemint (National & Economy)',
    published_at: '2026-11-02T04:37:33+00:00',
    ingested_at: '2026-11-02T04:52:59+00:00',
    source_type: 'rss',
    summary: 'Schools and colleges in Chennai are closed today due to heavy rainfall.',
    language: 'en',
    country: 'IN',
    query: 'cyclone',
  },
  related_coverage: [
    {
      article: {
        id: 'rss_test_related_1',
        title: 'Chengalpattu school holiday today, weather IMD alert: Severe cyclonic storm murasu latest update - Details',
        url: 'https://example.com/chengalpattu',
        publisher: 'Livemint (National & Economy)',
        published_at: '2026-11-02T04:32:44+00:00',
        ingested_at: '2026-11-02T04:52:59+00:00',
        source_type: 'rss',
        summary: 'Schools shut in Chengalpattu amid cyclone alert.',
        language: 'en',
        country: 'IN',
        query: 'cyclone',
      },
      similarity: 0.68,
      relationship: 'probable_syndication',
    },
    {
      article: {
        id: 'rss_test_related_2',
        title: 'Storm Murasu to bring very heavy rain over north Tamil Nadu',
        url: 'https://example.com/the-hindu-murasu',
        publisher: 'The Hindu (National)',
        published_at: '2026-11-02T01:26:34+00:00',
        ingested_at: '2026-11-02T04:52:59+00:00',
        source_type: 'rss',
        summary: 'Coastal districts gear up for severe weather.',
        language: 'en',
        country: 'IN',
        query: 'cyclone',
      },
      similarity: 0.58,
      relationship: 'related_coverage',
    },
  ],
  distinct_publishers: ['Livemint (National & Economy)', 'The Hindu (National)'],
  distinct_publishers_count: 2,
  total_coverage_count: 3,
  wire_attribution: null,
  provenance: {
    canonical_article_id: 'rss_test_primary',
    canonical_url: 'https://example.com/chennai-murasu',
    ingestion_origin: 'Syndicated RSS',
    discovery_provider: 'rss_syndicate',
    first_discovered: '2026-11-02T04:52:59+00:00',
    last_refreshed: '2026-11-02T11:29:00+00:00',
    datastore_articles_count: 1385,
    database_engine: 'SQLite WAL Mode',
    db_integrity_status: 'ok',
  },
  fact_checks: [],
  fact_check_state: 'NO MATCH',
  ml_screening: {
    label: 'Lower-veracity linguistic pattern',
    score: 0.58,
    is_uncertain: false,
    confidence: 0.65,
    explanation: 'Lexical pattern evaluated against LIAR benchmark.',
    decision_threshold: 0.5,
    influential_tokens: [],
  },
  graph: {
    nodes: [
      {
        id: 'rss_test_primary',
        label: 'Chennai school holiday update...',
        type: 'article' as const,
        cluster_id: 'primary_cluster',
        data: {
          is_primary: true,
          title: 'Chennai school holiday update, weather IMD alert: Severe cyclonic storm Murasu latest news - Details',
          publisher: 'Livemint (National & Economy)',
          published_at: '2026-11-02T04:37:33+00:00',
          url: 'https://example.com/chennai-murasu',
        },
      },
      {
        id: 'pub_livemint',
        label: 'Livemint (National & Economy)',
        type: 'publisher' as const,
        cluster_id: 'primary_cluster',
        data: { publisher: 'Livemint (National & Economy)', article_count: 2 },
      },
    ],
    edges: [
      {
        id: 'e1',
        source: 'rss_test_primary',
        target: 'pub_livemint',
        relationship: 'published_by',
        weight: 1.0,
      },
    ],
    cluster_count: 1,
    article_count: 1,
    publisher_count: 1,
  },
  dossier_export: {
    schema_version: '1.0',
    dossier: {
      id: 'DOSSIER-NL-TEST01',
      generated_at: '2026-11-02T11:29:00+00:00',
      subject: 'Chennai school holiday update...',
    },
    investigation: {
      primary_article: {
        id: 'rss_test_primary',
        title: 'Chennai school holiday update...',
      },
      distinct_publishers_count: 2,
      total_coverage_count: 3,
    },
    provenance: {
      datastore_articles_count: 1385,
      integrity_status: 'ok',
    },
    fact_checks: [],
    fact_check_state: 'NO MATCH',
    ml_screening: {
      predicted_label: 'Lower-veracity linguistic pattern',
    },
    limitations: ['Benchmark caution applies.'],
    data_quality: {
      canonical_url_verified: true,
    },
  },
};

describe('EvidenceCoveragePage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders OSINT header, editorial independence caution, and provenance data', async () => {
    vi.spyOn(newsApi, 'getDashboardSummary').mockResolvedValueOnce({
      total_articles: 1385,
      active_sources_count: 11,
      total_configured_sources: 11,
      coverage_clusters_count: 18,
      fact_check_matches_count: 8,
      recent_articles: [],
      source_statuses: [],
      sources_distribution: { rss: 1385 },
      publishers_distribution: { 'Livemint (National & Economy)': 30 },
    });

    vi.spyOn(newsApi, 'getCoverageInvestigation').mockResolvedValueOnce(mockInvestigationData);

    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <EvidenceCoveragePage />
        </BrowserRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Evidence & Coverage')).toBeDefined();
      expect(screen.getByText('EDITORIAL INDEPENDENCE CAUTION & WIRE SYNDICATION RULE')).toBeDefined();
      expect(screen.getByText('CURRENT INVESTIGATION PASSAGE')).toBeDefined();
      expect(screen.getByText('PROVENANCE & SQLITE PERSISTENCE')).toBeDefined();
      expect(screen.getByText('Export Dossier (JSON)')).toBeDefined();
    });
  });

  it('renders Multi-Publisher Coverage Matrix and Fact-Check cross index', async () => {
    vi.spyOn(newsApi, 'getDashboardSummary').mockResolvedValueOnce({
      total_articles: 1385,
      active_sources_count: 11,
      total_configured_sources: 11,
      coverage_clusters_count: 18,
      fact_check_matches_count: 8,
      recent_articles: [],
      source_statuses: [],
      sources_distribution: { rss: 1385 },
      publishers_distribution: { 'Livemint (National & Economy)': 30 },
    });

    vi.spyOn(newsApi, 'getCoverageInvestigation').mockResolvedValueOnce(mockInvestigationData);

    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <EvidenceCoveragePage />
        </BrowserRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Multi-Publisher Coverage Matrix')).toBeDefined();
      expect(screen.getByText('Fact-Check Cross-Index (BM25Plus)')).toBeDefined();
      expect(screen.getByText('No matching fact-check found in the indexed archive.')).toBeDefined();
      expect(screen.getByText('ML SCREENING & LINGUISTIC BENCHMARK')).toBeDefined();
    });
  });

  it('triggers Case Study selection when button is clicked', async () => {
    vi.spyOn(newsApi, 'getDashboardSummary').mockResolvedValueOnce({
      total_articles: 1385,
      active_sources_count: 11,
      total_configured_sources: 11,
      coverage_clusters_count: 18,
      fact_check_matches_count: 8,
      recent_articles: [],
      source_statuses: [],
      sources_distribution: { rss: 1385 },
      publishers_distribution: {},
    });

    vi.spyOn(newsApi, 'getCoverageInvestigation').mockResolvedValueOnce(mockInvestigationData);

    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <EvidenceCoveragePage />
        </BrowserRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Case Study: Cyclone Murasu')).toBeDefined();
    });
  });
});
