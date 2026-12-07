import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { NewsMonitorPage } from '../pages/NewsMonitorPage';
import { newsApi } from '../services/api';

const createTestQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });

describe('NewsMonitorPage', () => {
  beforeEach(() => {
    vi.spyOn(newsApi, 'getIngestionStatus').mockResolvedValue({
      is_syncing: false,
      last_sync_timestamp: null,
      total_articles: 10,
      source_statuses: [],
      quota: null,
      providers: [],
      recent_executions: [],
      quotas: [],
      supported_profiles: [],
    });
  });
  it('renders search input, filter toolbar, and paginated article items', async () => {
    vi.spyOn(newsApi, 'getArticles').mockResolvedValueOnce({
      items: [
        {
          id: 'test_1',
          title: 'Reserve Bank of India Issues Directives on Lending',
          publisher: 'The Financial Express',
          url: 'https://example.com/article1',
          published_at: new Date().toISOString(),
          ingested_at: new Date().toISOString(),
          source_type: 'rss',
          summary: 'Central bank guidelines on lending apps.',
        },
      ],
      pagination: {
        page: 1,
        page_size: 10,
        total_items: 824,
        total_pages: 83,
      },
    });

    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <NewsMonitorPage />
        </BrowserRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('News Monitor')).toBeDefined();
      expect(screen.getByText('Reserve Bank of India Issues Directives on Lending')).toBeDefined();
      expect(screen.getByText('824')).toBeDefined();
    });
  });

  it('updates search query when form is submitted', async () => {
    vi.spyOn(newsApi, 'getArticles').mockResolvedValue({
      items: [],
      pagination: {
        page: 1,
        page_size: 10,
        total_items: 0,
        total_pages: 0,
      },
    });

    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <NewsMonitorPage />
        </BrowserRouter>
      </QueryClientProvider>
    );

    const input = screen.getByPlaceholderText(/Search headline keywords/i);
    fireEvent.change(input, { target: { value: 'Cyclone' } });
    const searchBtn = screen.getByText('Search Coverage');
    fireEvent.click(searchBtn);

    await waitFor(() => {
      expect((input as HTMLInputElement).value).toBe('Cyclone');
    });
  });

  it('triggers profile-specific ingestion sync and displays execution outcome', async () => {
    vi.spyOn(newsApi, 'getArticles').mockResolvedValue({
      items: [],
      pagination: { page: 1, page_size: 10, total_items: 0, total_pages: 0 },
    });
    vi.spyOn(newsApi, 'getIngestionStatus').mockResolvedValue({
      is_syncing: false,
      last_sync_timestamp: '2026-11-01T12:00:00Z',
      total_articles: 100,
      source_statuses: [],
      supported_profiles: ['india_publishers', 'global_latest', 'india_global_coverage'],
      providers: [],
      recent_executions: [],
      quotas: [],
      quota: {
        provider_id: 'newsdata_io',
        daily_requests_used: 5,
        daily_requests_budget: 50,
        rolling_15m_used: 1,
        rolling_15m_budget: 10,
        is_exhausted: false,
      },
    });
    const triggerSpy = vi.spyOn(newsApi, 'triggerRefresh').mockResolvedValue({
      success: true,
      total_fetched: 10,
      new_stored: 4,
      duration_ms: 350,
      all_succeeded: true,
      all_failed: false,
      summary: { 'NewsData.io': 'Status: success, Count: 10' },
      discovery_profile: 'india_publishers',
      status: 'success',
      execution_id: 'exec-test-1',
      message: 'Stored 4 new and 0 updated articles.',
      updated_stored: 0,
      duplicates_seen: 2,
      providers: [],
      quota_telemetry: {
        provider_id: 'newsdata_io',
        daily_requests_used: 6,
        daily_requests_budget: 50,
        rolling_15m_used: 2,
        rolling_15m_budget: 10,
        is_exhausted: false,
      },
    });

    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <NewsMonitorPage />
        </BrowserRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Trigger Ingestion')).toBeDefined();
    });

    const triggerBtn = screen.getByText('Trigger Ingestion');
    fireEvent.click(triggerBtn);

    await waitFor(() => {
      expect(triggerSpy).toHaveBeenCalledWith({
        source_type: 'newsdata',
        profile: 'india_publishers',
        max_pages: 1,
      });
      expect(screen.getByText(/Execution Result:/i)).toBeDefined();
      expect(screen.getByText(/Inserted/i)).toBeDefined();
      expect(screen.getByText(/new articles/i)).toBeDefined();
    });
  });

  it('shows a partial success with the failing provider and its cooldown', async () => {
    vi.spyOn(newsApi, 'getArticles').mockResolvedValue({
      items: [],
      pagination: { page: 1, page_size: 10, total_items: 0, total_pages: 0 },
    });
    vi.spyOn(newsApi, 'getIngestionStatus').mockResolvedValue({
      is_syncing: false,
      last_sync_timestamp: null,
      total_articles: 0,
      source_statuses: [],
      supported_profiles: ['india_publishers'],
      providers: [],
      recent_executions: [],
      quotas: [],
      quota: null,
    });
    vi.spyOn(newsApi, 'triggerRefresh').mockResolvedValue({
      success: false,
      total_fetched: 12,
      new_stored: 7,
      duration_ms: 900,
      all_succeeded: false,
      all_failed: false,
      summary: { 'GDELT 2.0 Doc API': 'Status: rate_limited, Count: 0' },
      status: 'partial_success',
      execution_id: 'exec-partial',
      message: '1 of 2 providers answered; failed: GDELT 2.0 Doc API.',
      updated_stored: 1,
      duplicates_seen: 4,
      providers: [
        {
          provider_name: 'GDELT 2.0 Doc API',
          provider_id: 'gdelt_doc_api',
          source_type: 'gdelt',
          status: 'rate_limited',
          error_category: 'rate_limited',
          error_message: 'GDELT cooldown active (60s remaining).',
          http_status: 429,
          items_count: 0,
          inserted: 0,
          updated: 0,
          duplicates: 0,
          invalid: 0,
          requests_issued: 1,
          retries: 0,
          pages_completed: 0,
          failed_pages: 1,
          partial: false,
          cooldown_remaining_seconds: 60,
        },
      ],
      quota_telemetry: null,
    });

    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <NewsMonitorPage />
        </BrowserRouter>
      </QueryClientProvider>
    );

    fireEvent.click(await screen.findByText('Trigger Ingestion'));

    await waitFor(() => {
      expect(screen.getByText(/Partial success/i)).toBeDefined();
      // The failing provider line is a single <li>; match on its text content so
      // the assertion does not depend on how React splits the nodes.
      const failureLine = screen.getByText(
        (_content, element) =>
          element?.tagName === 'LI' &&
          /GDELT 2\.0 Doc API/i.test(element.textContent ?? '') &&
          /rate_limited/i.test(element.textContent ?? '') &&
          /cooldown 60s/i.test(element.textContent ?? '')
      );
      expect(failureLine).toBeDefined();
    });
  });
});
