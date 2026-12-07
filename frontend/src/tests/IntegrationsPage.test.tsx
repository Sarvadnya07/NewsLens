import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { IntegrationsPage } from '../pages/IntegrationsPage';
import { newsApi } from '../services/api';

const {
  mockSetSessionAdminKey,
  mockClearSessionAdminKey,
  mockHasSessionAdminKey,
  mockGetErrorMessage,
} = vi.hoisted(() => ({
  mockSetSessionAdminKey: vi.fn(),
  mockClearSessionAdminKey: vi.fn(),
  mockHasSessionAdminKey: vi.fn(() => false),
  mockGetErrorMessage: vi.fn((_error: unknown, fallback = 'Something went wrong.') => fallback),
}));

vi.mock('../services/api', () => ({
  newsApi: {
    getIntegrationsOverview: vi.fn(),
    testProviderConnection: vi.fn(),
    refreshProvider: vi.fn(),
  },
  setSessionAdminKey: mockSetSessionAdminKey,
  clearSessionAdminKey: mockClearSessionAdminKey,
  hasSessionAdminKey: mockHasSessionAdminKey,
  getErrorMessage: mockGetErrorMessage,
}));

const renderPage = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <IntegrationsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('IntegrationsPage', () => {
  beforeEach(() => {
    vi.mocked(newsApi.getIntegrationsOverview).mockReset();
    vi.mocked(newsApi.testProviderConnection).mockReset();
    vi.mocked(newsApi.refreshProvider).mockReset();
    mockSetSessionAdminKey.mockReset();
    mockClearSessionAdminKey.mockReset();
    mockHasSessionAdminKey.mockReset();
    mockHasSessionAdminKey.mockReturnValue(false);
    mockGetErrorMessage.mockReset();
    mockGetErrorMessage.mockImplementation(
      (_error: unknown, fallback = 'Something went wrong.') => fallback,
    );
  });

  it('renders overview metrics and provider cards without exposing secrets', async () => {
    vi.mocked(newsApi.getIntegrationsOverview).mockResolvedValueOnce({
      total_registered: 3,
      configured_count: 2,
      operational_count: 1,
      disabled_count: 0,
      awaiting_credentials_count: 1,
      providers: [
        {
          id: 'toi_national',
          name: 'The Times of India (National)',
          category: 'National',
          source_type: 'rss',
          domain: 'timesofindia.indiatimes.com',
          is_active: true,
          requires_api_key: false,
          is_configured: true,
          is_enabled: true,
          status_label: 'operational',
          items_count: 25,
          new_items_inserted: 5,
          supported_profiles: ['default'],
        },
        {
          id: 'newsdata_io',
          name: 'NewsData.io',
          category: 'Global Aggregator',
          source_type: 'newsdata',
          domain: 'newsdata.io',
          is_active: true,
          requires_api_key: true,
          env_key_name: 'NEWSDATA_API_KEY',
          is_configured: false,
          is_enabled: false,
          status_label: 'not_configured',
          items_count: 0,
          new_items_inserted: 0,
          supported_profiles: ['india_publishers', 'global_latest'],
        },
      ],
    });

    renderPage();

    expect(await screen.findByText('API Integration Manager')).toBeDefined();
    expect(screen.getByText('Registered Providers')).toBeDefined();
    expect(screen.getByText('The Times of India (National)')).toBeDefined();
    expect(screen.getByText('NewsData.io')).toBeDefined();
    expect(screen.getByText('NEWSDATA_API_KEY')).toBeDefined();
    expect(screen.getByText('Locked')).toBeDefined();
    expect(screen.queryByText(/sk_live_/i)).toBeNull();
    expect(screen.queryByText(/Bearer [a-zA-Z0-9]/i)).toBeNull();
  });

  it('keeps the admin key in the tab session and supports explicitly locking it', async () => {
    vi.mocked(newsApi.getIntegrationsOverview).mockResolvedValueOnce({
      total_registered: 0,
      configured_count: 0,
      operational_count: 0,
      disabled_count: 0,
      awaiting_credentials_count: 0,
      providers: [],
    });

    renderPage();

    await screen.findByText('API Integration Manager');
    const keyInput = screen.getByLabelText('Admin API key for this tab');
    fireEvent.change(keyInput, { target: { value: 'test-admin-secret-value' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enable admin actions' }));

    expect(mockSetSessionAdminKey).toHaveBeenCalledWith('test-admin-secret-value');
    expect((keyInput as HTMLInputElement).value).toBe('');
    expect(screen.getByText('Session key loaded')).toBeDefined();
    expect(
      screen.getByText(/kept only in JavaScript memory, sent only with protected POST requests/i),
    ).toBeDefined();

    fireEvent.click(screen.getByRole('button', { name: 'Lock' }));
    expect(mockClearSessionAdminKey).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Locked')).toBeDefined();
    expect(screen.getByText(/Admin key cleared from this tab session\./)).toBeDefined();
  });
});
