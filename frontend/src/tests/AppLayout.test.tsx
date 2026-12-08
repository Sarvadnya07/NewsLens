import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router-dom';
import { AppLayout } from '../components/layout/AppLayout';
import { ThemeProvider } from '../context';
import { newsApi } from '../services/api';

const readyStatus = {
  ready: true,
  database: 'connected' as const,
  ml_model: 'loaded' as const,
  fact_checks_indexed: 12,
  retriever: 'ready' as const,
};

function renderLayout() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AppLayout />
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe('AppLayout', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(newsApi, 'getHealth').mockResolvedValue(readyStatus);
    vi.spyOn(newsApi, 'triggerRefresh').mockRejectedValue(new Error('Admin authorization required'));
  });

  it('renders the brand, navigation, and live readiness details', async () => {
    renderLayout();

    expect(screen.getByText('NewsLens India')).toBeDefined();
    expect(screen.getByRole('link', { name: /Overview/ })).toBeDefined();
    expect(screen.getByRole('link', { name: /News Monitor/ })).toBeDefined();
    expect(screen.getByRole('link', { name: /Analyze Article/ })).toBeDefined();
    expect(screen.getByRole('link', { name: /Evidence & Coverage/ })).toBeDefined();
    expect(screen.getByRole('link', { name: /Integrations/ })).toBeDefined();
    expect(screen.getByRole('link', { name: /Methodology/ })).toBeDefined();

    expect(
      await screen.findByText(
        'Database connected · ML model loaded · 12 fact-check entries indexed',
      ),
    ).toBeDefined();
    expect(screen.getByText('API Synchronized')).toBeDefined();
  });

  it('shows the safe backend error when a feed refresh is rejected', async () => {
    renderLayout();

    fireEvent.click(await screen.findByRole('button', { name: /Sync Data Feeds/ }));

    expect(await screen.findByRole('alert')).toBeDefined();
    expect(screen.getByText('Admin authorization required')).toBeDefined();
  });

  it('toggles the theme from the header control', () => {
    renderLayout();

    const toggle = screen.getByRole('button', {
      name: /switch to (dark|light) theme/i,
    });
    fireEvent.click(toggle);

    expect(
      document.documentElement.classList.contains('dark') ||
        document.documentElement.getAttribute('data-theme') === 'dark',
    ).toBe(true);
  });

  it('distinguishes database unavailable and ml model unavailable readiness states', async () => {
    vi.spyOn(newsApi, 'getHealth').mockResolvedValueOnce({
      ready: false,
      database: 'unreachable',
      ml_model: 'loaded',
      fact_checks_indexed: 0,
      retriever: 'empty',
    });

    renderLayout();
    expect(await screen.findByText('Database unavailable')).toBeDefined();

    vi.spyOn(newsApi, 'getHealth').mockResolvedValueOnce({
      ready: false,
      database: 'connected',
      ml_model: 'uninitialized',
      fact_checks_indexed: 8,
      retriever: 'ready',
    });

    renderLayout();
    expect(await screen.findByText('ML model unavailable')).toBeDefined();
  });

  it('shows Backend offline on error and Connection restored after explicit retry succeeds', async () => {
    const healthSpy = vi
      .spyOn(newsApi, 'getHealth')
      .mockRejectedValueOnce(new Error('Network Error'))
      .mockResolvedValueOnce(readyStatus);

    renderLayout();

    const offlineBtn = await screen.findByRole('button', { name: /Backend offline/ });
    fireEvent.click(offlineBtn);

    expect(await screen.findByText('Connection restored')).toBeDefined();
    expect(healthSpy).toHaveBeenCalledTimes(2);
  });
});
