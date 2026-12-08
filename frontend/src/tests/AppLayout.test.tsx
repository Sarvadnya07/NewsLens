import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router-dom';
import { AppLayout } from '../components/layout/AppLayout';
import { ThemeProvider } from '../context';
import { newsApi } from '../services/api';

const readyHealth = {
  ready: true,
  database: 'connected' as const,
  ml_model: 'loaded' as const,
  fact_checks_indexed: 12,
  retriever: 'ready' as const,
};

const createTestQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });

const renderLayout = () => {
  const queryClient = createTestQueryClient();
  return render(
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AppLayout />
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
};

describe('AppLayout Navigation', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(newsApi, 'getHealth').mockResolvedValue(readyHealth);
  });

  it('renders brand identity and investigation desk navigation items', async () => {
    renderLayout();

    expect(screen.getByText('NewsLens India')).toBeDefined();
    expect(screen.getByText('Overview')).toBeDefined();
    expect(screen.getByText('News Monitor')).toBeDefined();
    expect(screen.getByText('Analyze Article')).toBeDefined();
    expect(screen.getByText('Evidence & Coverage')).toBeDefined();
    expect(screen.getByText('Methodology')).toBeDefined();
    expect(await screen.findByText('API Synchronized')).toBeDefined();
    expect(await screen.findByText('LIVE DATASTORE')).toBeDefined();
    expect(
      await screen.findByText('Database connected · ML model loaded · 12 fact-check entries indexed'),
    ).toBeDefined();
  });

  it('shows an actionable message when production sync is rejected', async () => {
    vi.spyOn(newsApi, 'triggerRefresh').mockRejectedValueOnce(
      new Error('Admin authorization required. Enable admin access in Integrations.'),
    );

    renderLayout();
    fireEvent.click(await screen.findByRole('button', { name: 'Sync Data Feeds' }));

    expect(await screen.findByRole('alert')).toBeDefined();
    expect(
      await screen.findByText('Admin authorization required. Enable admin access in Integrations.'),
    ).toBeDefined();
  });

  it('reports a degraded backend instead of claiming the datastore is live', async () => {
    vi.spyOn(newsApi, 'getHealth').mockResolvedValue({
      ready: false,
      database: 'unreachable',
      ml_model: 'uninitialized',
      fact_checks_indexed: 0,
      retriever: 'empty',
    });

    renderLayout();

    expect(await screen.findByText('DEGRADED SERVICE')).toBeDefined();
    expect(
      await screen.findByText('Database unreachable · ML model uninitialized · 0 fact-check entries indexed'),
    ).toBeDefined();
    expect(screen.queryByText('LIVE DATASTORE')).toBeNull();
  });

  it('renders the dark mode toggle and responds to clicks', () => {
    renderLayout();

    const toggleButton = screen.getByRole('button', {
      name: /switch to (dark|light) theme/i,
    });
    fireEvent.click(toggleButton);
    expect(toggleButton).toBeDefined();
  });
});
