import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AppLayout } from '../components/layout/AppLayout';

const { mockGetHealth, mockTriggerRefresh, mockGetErrorMessage } = vi.hoisted(() => ({
  mockGetHealth: vi.fn(),
  mockTriggerRefresh: vi.fn(),
  mockGetErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

vi.mock('../services/api', () => ({
  newsApi: {
    getHealth: mockGetHealth,
    triggerRefresh: mockTriggerRefresh,
  },
  getErrorMessage: mockGetErrorMessage,
}));

const renderLayout = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppLayout />
      </BrowserRouter>
    </QueryClientProvider>,
  );
};

describe('AppLayout Navigation and Runtime Status', () => {
  beforeEach(() => {
    mockGetHealth.mockReset();
    mockTriggerRefresh.mockReset();
  });

  it('renders the navigation and reports live backend readiness', async () => {
    mockGetHealth.mockResolvedValue({
      ready: true,
      database: 'connected',
      ml_model: 'loaded',
      fact_checks_indexed: 12,
      retriever: 'ready',
    });

    renderLayout();

    expect(screen.getByText('NewsLens India')).toBeDefined();
    expect(screen.getByText('Overview')).toBeDefined();
    expect(screen.getByText('News Monitor')).toBeDefined();
    expect(screen.getByText('Analyze Article')).toBeDefined();
    expect(screen.getByText('Evidence & Coverage')).toBeDefined();
    expect(screen.getByText('Methodology')).toBeDefined();
    expect(screen.getByText('LIVE HEALTH')).toBeDefined();
    expect(await screen.findByText('SYSTEM READY')).toBeDefined();
    expect(
      screen.getByText('Database connected · ML model loaded · 12 fact-check entries indexed'),
    ).toBeDefined();
  });

  it('shows an actionable message when production sync is rejected', async () => {
    mockGetHealth.mockResolvedValue({
      ready: true,
      database: 'connected',
      ml_model: 'loaded',
      fact_checks_indexed: 12,
      retriever: 'ready',
    });
    mockTriggerRefresh.mockRejectedValueOnce(new Error('Admin authorization required'));
    mockGetErrorMessage.mockReturnValue('Admin authorization required. Enable admin access in Integrations.');

    renderLayout();
    fireEvent.click(await screen.findByRole('button', { name: 'Sync Data Feeds' }));

    expect(await screen.findByRole('alert')).toBeDefined();
    expect(
      screen.getByText('Admin authorization required. Enable admin access in Integrations.'),
    ).toBeDefined();
  });

  it('reports a degraded backend instead of claiming the datastore is live', async () => {
    mockGetHealth.mockResolvedValue({
      ready: false,
      database: 'unreachable',
      ml_model: 'uninitialized',
      fact_checks_indexed: 0,
      retriever: 'empty',
    });

    renderLayout();

    expect(await screen.findByText('DEGRADED SERVICE')).toBeDefined();
    expect(
      screen.getByText('Database unreachable · ML model uninitialized · 0 fact-check entries indexed'),
    ).toBeDefined();
    expect(screen.queryByText('LIVE DATASTORE')).toBeNull();
  });
});
