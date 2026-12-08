import { Page } from '@playwright/test';

export const mockArticles = {
  success: true,
  data: {
    items: [
      {
        id: 'art-001',
        title: 'India Boosts Renewable Grid Capacity by 25 GW in Northern Corridor',
        url: 'https://thehindu.com/news/national/india-renewable-grid-2026',
        publisher: 'The Hindu',
        published_at: '2026-11-14T10:00:00Z',
        ingested_at: '2026-11-14T10:05:00Z',
        source_type: 'rss',
        summary: 'Major high-voltage grid upgrades integrate massive solar and wind corridors.',
        language: 'en',
        country: 'IN',
        query: 'renewable energy',
        discovery_profile: 'national_wire',
      },
      {
        id: 'art-002',
        title: 'PIB Fact Check Debunks Viral Claim of Mandatory Power Cuts',
        url: 'https://pib.gov.in/factcheck/viral-power-cut-notice-debunked',
        publisher: 'PIB Fact Check',
        published_at: '2026-11-14T09:15:00Z',
        ingested_at: '2026-11-14T09:20:00Z',
        source_type: 'rss',
        summary: 'Official clarification confirms viral circular regarding scheduled state blackouts is counterfeit.',
        language: 'en',
        country: 'IN',
        query: 'factcheck',
        discovery_profile: 'fact_check_official',
      },
    ],
    pagination: {
      page: 1,
      page_size: 20,
      total_items: 2,
      total_pages: 1,
    },
  },
};

export const mockSummary = {
  success: true,
  data: {
    total_articles: 1420,
    active_sources_count: 3,
    total_configured_sources: 3,
    coverage_clusters_count: 5,
    fact_check_matches_count: 12,
    recent_articles: mockArticles.data.items,
    top_stories_limit: 10,
    top_stories_count: 2,
    source_statuses: [
      {
        source_name: 'The Hindu',
        source_type: 'rss',
        status: 'healthy',
        items_fetched: 340,
        last_refresh_at: '2026-11-14T12:00:00Z',
      },
      {
        source_name: 'GDELT India',
        source_type: 'gdelt',
        status: 'healthy',
        items_fetched: 512,
        last_refresh_at: '2026-11-14T11:45:00Z',
      },
      {
        source_name: 'NewsData.io',
        source_type: 'newsdata',
        status: 'healthy',
        items_fetched: 120,
        last_refresh_at: '2026-11-14T11:30:00Z',
      },
    ],
    sources_distribution: { rss: 800, gdelt: 500, newsdata: 120 },
    publishers_distribution: { 'The Hindu': 450, 'Indian Express': 380, 'PIB': 120 },
    risk_distribution: { low: 1100, medium: 260, high: 60 },
    clusters: [
      {
        primary_article: mockArticles.data.items[0],
        related_articles: [
          {
            article: mockArticles.data.items[1],
            similarity: 0.78,
            relationship: 'similar_coverage',
          },
        ],
        publishers: ['The Hindu', 'PIB Fact Check'],
        total_coverage_count: 2,
      },
    ],
  },
};

export const mockArticleDetail = {
  success: true,
  data: {
    id: 'art-001',
    title: 'India Boosts Renewable Grid Capacity by 25 GW in Northern Corridor',
    url: 'https://thehindu.com/news/national/india-renewable-grid-2026',
    publisher: 'The Hindu',
    published_at: '2026-11-14T10:00:00Z',
    ingested_at: '2026-11-14T10:05:00Z',
    source_type: 'rss',
    summary: 'Major high-voltage grid upgrades integrate massive solar and wind corridors.',
    language: 'en',
    country: 'IN',
    raw_metadata: { feed_id: 'the_hindu_national' },
    origin: 'rss',
  },
};

export const mockAnalysis = {
  success: true,
  data: {
    input_text: 'India announces major expansion of solar energy parks.',
    screening: {
      label: 'credible',
      score: 0.15,
      confidence: 0.88,
      is_uncertain: false,
      explanation: 'Text contains high density of verifiable factual markers and official attribution.',
      decision_threshold: 0.5,
    },
    related_coverage: [],
    fact_check_matches: [
      {
        claim_id: 'fc-001',
        claim: 'Claim matches existing verified government energy statements.',
        verdict: 'Supported',
        claimant: 'Ministry of New & Renewable Energy',
        fact_checker: 'PIB Fact Check',
        review_date: '2026-11-14',
        source_url: 'https://pib.gov.in/factcheck/power-grid',
        explanation: 'Verified through official press releases and parliamentary records.',
        similarity_score: 0.89,
      },
    ],
    analysis_timestamp: '2026-11-14T12:30:00Z',
  },
};

export const mockGraph = {
  success: true,
  data: {
    nodes: [
      {
        data: {
          id: 'art-001',
          label: 'India Boosts Renewable Grid Capacity',
          type: 'primary',
          publisher: 'The Hindu',
        },
      },
      {
        data: {
          id: 'art-002',
          label: 'PIB Fact Check Debunks Viral Claim',
          type: 'fact_check',
          publisher: 'PIB Fact Check',
        },
      },
    ],
    edges: [
      {
        data: {
          id: 'e1',
          source: 'art-001',
          target: 'art-002',
          label: 'contextual_reference',
          weight: 0.85,
        },
      },
    ],
  },
};

export const mockIntegrations = {
  success: true,
  data: {
    total_registered: 3,
    configured_count: 3,
    operational_count: 3,
    disabled_count: 0,
    awaiting_credentials_count: 0,
    providers: [
      {
        id: 'rss_feeds',
        name: 'National RSS Feeds',
        category: 'wire',
        source_type: 'rss',
        domain: 'thehindu.com',
        is_active: true,
        requires_api_key: false,
        is_configured: true,
        is_enabled: true,
        status_label: 'operational',
        items_count: 340,
        new_items_inserted: 12,
        supported_profiles: ['national_wire'],
        quota: {
          provider_id: 'rss_feeds',
          quota_supported: false,
          window: 'unlimited',
          unit: 'requests',
          source: 'rss',
        },
      },
      {
        id: 'gdelt_doc_api',
        name: 'GDELT 2.0 Doc API',
        category: 'event_database',
        source_type: 'gdelt',
        domain: 'gdeltproject.org',
        is_active: true,
        requires_api_key: false,
        is_configured: true,
        is_enabled: true,
        status_label: 'operational',
        items_count: 512,
        new_items_inserted: 44,
        supported_profiles: ['india_national'],
        quota: {
          provider_id: 'gdelt_doc_api',
          quota_supported: true,
          limit: 500,
          used: 44,
          remaining: 456,
          window: 'daily',
          unit: 'requests',
          source: 'database',
        },
      },
      {
        id: 'newsdata_io',
        name: 'NewsData.io API',
        category: 'commercial_aggregator',
        source_type: 'newsdata',
        domain: 'newsdata.io',
        is_active: true,
        requires_api_key: true,
        is_configured: true,
        is_enabled: true,
        status_label: 'operational',
        items_count: 120,
        new_items_inserted: 18,
        supported_profiles: ['india_breaking'],
        quota: {
          provider_id: 'newsdata_io',
          quota_supported: true,
          limit: 50,
          used: 18,
          remaining: 32,
          window: 'daily',
          unit: 'credits',
          source: 'database',
        },
      },
    ],
  },
};

export const mockTelemetry = {
  success: true,
  data: [
    {
      provider_id: 'rss_feeds',
      provider_name: 'National RSS Feeds',
      source_type: 'rss',
      status: 'healthy',
      daily_requests_used: 12,
      daily_requests_budget: 1000,
      rolling_15m_used: 1,
      rolling_15m_budget: 50,
      is_exhausted: false,
      last_request_at: '2026-11-14T12:00:00Z',
      last_outcome: 'success',
    },
    {
      provider_id: 'gdelt_doc_api',
      provider_name: 'GDELT 2.0 Doc API',
      source_type: 'gdelt',
      status: 'healthy',
      daily_requests_used: 44,
      daily_requests_budget: 500,
      rolling_15m_used: 3,
      rolling_15m_budget: 30,
      is_exhausted: false,
      last_request_at: '2026-11-14T11:45:00Z',
      last_outcome: 'success',
    },
    {
      provider_id: 'newsdata_io',
      provider_name: 'NewsData.io API',
      source_type: 'newsdata',
      status: 'healthy',
      daily_requests_used: 18,
      daily_requests_budget: 50,
      rolling_15m_used: 2,
      rolling_15m_budget: 10,
      is_exhausted: false,
      last_request_at: '2026-11-14T11:30:00Z',
      last_outcome: 'success',
    },
  ],
};

export const mockRuns = {
  success: true,
  data: {
    items: [
      {
        id: 'run-901',
        provider_name: 'National RSS Feeds',
        provider_id: 'rss_feeds',
        source_type: 'rss',
        status: 'completed',
        items_count: 24,
        error_category: 'none',
        started_at: '2026-11-14T11:00:00Z',
        duration_ms: 1240,
      },
    ],
    pagination: {
      page: 1,
      page_size: 10,
      total_items: 1,
      total_pages: 1,
    },
  },
};

export async function setupMockApi(page: Page) {
  await page.route('**/api/v1/health*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ success: true, data: { status: 'healthy', database: 'connected' } }),
    });
  });

  await page.route('**/api/v1/dashboard/summary', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockSummary),
    });
  });

  await page.route('**/api/v1/summary', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockSummary),
    });
  });

  await page.route('**/api/v1/coverage/clusters*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ success: true, data: mockSummary.data.clusters }),
    });
  });

  await page.route('**/api/v1/ingestion/status', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        success: true,
        data: {
          providers: mockSummary.data.source_statuses.map((s) => ({
            provider_id: s.source_name,
            provider_name: s.source_name,
            source_type: s.source_type,
            status: s.status,
            enabled: true,
            credential_configured: true,
            items_count: s.items_fetched,
            last_refresh_at: s.last_refresh_at,
          })),
        },
      }),
    });
  });

  await page.route('**/api/v1/integrations*', async (route) => {
    if (route.request().url().includes('/test') || route.request().url().includes('/refresh')) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          success: true,
          data: { status: 'connected', message: 'Connection verified', success: true },
        }),
      });
    } else {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(mockIntegrations),
      });
    }
  });

  await page.route('**/api/v1/articles/art-001', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockArticleDetail),
    });
  });

  await page.route('**/api/v1/articles*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockArticles),
    });
  });

  await page.route('**/api/v1/analysis*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockAnalysis),
    });
  });

  await page.route('**/api/v1/coverage/graph*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockGraph),
    });
  });

  await page.route('**/api/v1/coverage/dossier*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        success: true,
        data: {
          schema_version: '1.0',
          dossier: { id: 'DOSSIER-TEST-001', generated_at: new Date().toISOString() },
          investigation: { primary_article: mockArticleDetail.data },
          provenance: { canonical_url: mockArticleDetail.data.url },
        },
      }),
    });
  });

  await page.route('**/api/v1/ingestion/telemetry', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockTelemetry),
    });
  });

  await page.route('**/api/v1/ingestion/runs*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(mockRuns),
    });
  });

  await page.route('**/api/v1/methodology', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        success: true,
        data: {
          model_name: 'NewsLens India Linguistic Screener v2',
          version: '2.4.0',
          evaluation_metrics: { f1_score: 0.912, accuracy: 0.924, precision: 0.895, recall: 0.931 },
          dataset: { source: 'Fact-checked Indian News Claims 2024-2026', total_samples: 18500 },
        },
      }),
    });
  });
}
