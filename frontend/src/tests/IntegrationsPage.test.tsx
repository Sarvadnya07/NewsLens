import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { IntegrationsPage } from '../pages/IntegrationsPage';
import { newsApi } from '../services/api';

const {
  mockSetAdminSessionToken,
  mockClearAdminSessionToken,
  mockHasAdminSessionToken,
  mockGetErrorMessage,
  mockCreateAdminSession,
  mockRevokeAdminSession,
} = vi.hoisted(() => ({
  mockSetAdminSessionToken: vi.fn(),
  mockClearAdminSessionToken: vi.fn(),
  mockHasAdminSessionToken: vi.fn(() => false),
  mockGetErrorMessage: vi.fn((_error: unknown, fallback = 'Something went wrong.') => fallback),
  mockCreateAdminSession: vi.fn(),
  mockRevokeAdminSession: vi.fn(),
}));

vi.mock('../services/api', () => ({
  newsApi: {
    getIntegrationsOverview: vi.fn(),
    testProviderConnection: vi.fn(),
    refreshProvider: vi.fn(),
    createAdminSession: mockCreateAdminSession,
    revokeAdminSession: mockRevokeAdminSession,
  },
  setAdminSessionToken: mockSetAdminSessionToken,
  clearAdminSessionToken: mockClearAdminSessionToken,
  hasAdminSessionToken: mockHasAdminSessionToken,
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
    mockSetAdminSessionToken.mockReset();
    mockClearAdminSessionToken.mockReset();
    mockHasAdminSessionToken.mockReset();
    mockHasAdminSessionToken.mockReturnValue(false);
    mockCreateAdminSession.mockReset();
    mockRevokeAdminSession.mockReset();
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

  it('exchanges the permanent key for a temporary session and revokes it when locked', async () => {
    vi.mocked(newsApi.getIntegrationsOverview).mockResolvedValueOnce({
      total_registered: 0,
      configured_count: 0,
      operational_count: 0,
      disabled_count: 0,
      awaiting_credentials_count: 0,
      providers: [],
    });
    mockCreateAdminSession.mockResolvedValue({
      access_token: 'temporary-session-token',
      token_type: 'admin-session',
      expires_in_seconds: 900,
    });
    mockRevokeAdminSession.mockResolvedValue({ revoked: true });

    renderPage();

    await screen.findByText('API Integration Manager');
    const keyInput = screen.getByLabelText('Admin API key for this tab');
    fireEvent.change(keyInput, { target: { value: 'test-admin-secret-value' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enable admin actions' }));

    expect(mockCreateAdminSession).toHaveBeenCalledWith('test-admin-secret-value');
    await screen.findByText(/Temporary admin session active for 15 minutes/);
    expect(mockSetAdminSessionToken).toHaveBeenCalledWith('temporary-session-token', 900);
    expect((keyInput as HTMLInputElement).value).toBe('');
    expect(await screen.findByText(/Temporary admin session active for 15 minutes/)).toBeDefined();
    expect(
      screen.getByText(/permanent key is sent once to the session endpoint and is not retained/i),
    ).toBeDefined();

    fireEvent.click(screen.getByRole('button', { name: 'Lock' }));
    await screen.findByText(/Temporary admin session revoked and cleared from this tab/);
    expect(mockRevokeAdminSession).toHaveBeenCalledTimes(1);
    expect(mockClearAdminSessionToken).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Locked')).toBeDefined();
    expect(screen.getByText(/Temporary admin session revoked and cleared from this tab\./)).toBeDefined();
  });
});
