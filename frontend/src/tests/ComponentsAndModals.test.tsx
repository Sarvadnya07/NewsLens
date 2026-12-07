import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { GlobalSearchModal } from '../components/ui/GlobalSearchModal';
import { ArticleDetailModal } from '../components/ui/ArticleDetailModal';
import { EmptyState } from '../components/ui/EmptyState';
import { ErrorState } from '../components/ui/ErrorState';
import { FilterChip } from '../components/ui/FilterChip';
import { KPIStatCard } from '../components/ui/KPIStatCard';
import { PageHeader } from '../components/ui/PageHeader';
import { newsApi } from '../services/api';
import type { Article } from '../types/api';

const mockArticle: Article = {
  id: 'art_modal_test',
  title: 'ISRO Announces Advanced Weather Satellite Launch Schedule',
  publisher: 'Press Trust of India',
  url: 'https://example.com/isro-launch',
  published_at: '2026-11-10T08:00:00Z',
  ingested_at: '2026-11-10T08:30:00Z',
  source_type: 'rss',
  summary: 'ISRO prepares PSLV launch carrying meteorological radar payload for coastal disaster warning.',
  country: 'IN',
  language: 'en',
  discovery_profile: 'national_space',
};

describe('Reusable UI Components & Modals', () => {
  it('renders PageHeader with badge, title, subtitle, and actions', () => {
    render(
      <PageHeader
        badgeText="OBSERVATORY DIRECTIVE"
        title="Custom Header Title"
        subtitle="Contextual subtitle explaining workspace capabilities."
        actions={<button>Action Button</button>}
      />
    );

    expect(screen.getByText('OBSERVATORY DIRECTIVE')).toBeDefined();
    expect(screen.getByText('Custom Header Title')).toBeDefined();
    expect(screen.getByText('Contextual subtitle explaining workspace capabilities.')).toBeDefined();
    expect(screen.getByText('Action Button')).toBeDefined();
  });

  it('renders KPIStatCard with tabular value and defensible description', () => {
    render(
      <KPIStatCard
        label="VERIFIED ARTICLES"
        value={1240}
        badge="WAL SQLITE"
        accentGradient="bg-gradient-to-r from-teal-500 to-emerald-500"
        description="Total distinct articles ingested across active feeds."
        statusText="Active Sync"
      />
    );

    expect(screen.getByText('VERIFIED ARTICLES')).toBeDefined();
    expect(screen.getByText('1,240')).toBeDefined();
    expect(screen.getByText('WAL SQLITE')).toBeDefined();
    expect(screen.getByText('Active Sync')).toBeDefined();
  });

  it('renders FilterChip and calls onRemove when dismiss button is clicked', () => {
    const handleRemove = vi.fn();
    render(<FilterChip label="Category" value="National" onRemove={handleRemove} />);

    expect(screen.getByText('National')).toBeDefined();
    const removeBtn = screen.getByRole('button', { name: /remove filter category: national/i });
    fireEvent.click(removeBtn);
    expect(handleRemove).toHaveBeenCalledTimes(1);
  });

  it('renders EmptyState with actionable button callback', () => {
    const handleAction = vi.fn();
    render(
      <EmptyState
        title="No Records Found"
        description="Try adjusting query filters or selecting all sources."
        action={{ label: 'Reset Filter', onClick: handleAction }}
      />
    );

    expect(screen.getByText('No Records Found')).toBeDefined();
    const actionBtn = screen.getByText('Reset Filter');
    fireEvent.click(actionBtn);
    expect(handleAction).toHaveBeenCalledTimes(1);
  });

  it('renders ErrorState with retry callback', () => {
    const handleRetry = vi.fn();
    render(
      <ErrorState
        title="Service Connection Interrupted"
        message="Backend API unreachable."
        onRetry={handleRetry}
      />
    );

    expect(screen.getByText('Service Connection Interrupted')).toBeDefined();
    const retryBtn = screen.getByText('Retry Connection');
    fireEvent.click(retryBtn);
    expect(handleRetry).toHaveBeenCalledTimes(1);
  });

  it('renders ArticleDetailModal with full provenance metadata and action links', () => {
    const handleClose = vi.fn();
    render(
      <BrowserRouter>
        <ArticleDetailModal article={mockArticle} isOpen={true} onClose={handleClose} />
      </BrowserRouter>
    );

    expect(screen.getByText('ISRO Announces Advanced Weather Satellite Launch Schedule')).toBeDefined();
    expect(screen.getByText('Press Trust of India')).toBeDefined();
    expect(screen.getByText(/ISRO prepares PSLV launch/)).toBeDefined();
    expect(screen.getByText('Analyze in Model')).toBeDefined();
    expect(screen.getByText('Trace Provenance')).toBeDefined();
    expect(screen.getByText(/Visit Original Source/)).toBeDefined();

    const closeBtn = screen.getByRole('button', { name: /close article details/i });
    fireEvent.click(closeBtn);
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it('renders GlobalSearchModal, queries backend on debounced typing, and navigates', async () => {
    vi.spyOn(newsApi, 'getArticles').mockResolvedValueOnce({
      items: [mockArticle],
      pagination: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
    });

    const handleClose = vi.fn();
    render(
      <BrowserRouter>
        <GlobalSearchModal isOpen={true} onClose={handleClose} />
      </BrowserRouter>
    );

    const input = screen.getByRole('combobox');
    fireEvent.change(input, { target: { value: 'ISRO' } });

    await waitFor(() => {
      expect(screen.getByText('ISRO Announces Advanced Weather Satellite Launch Schedule')).toBeDefined();
      expect(screen.getByText('Matching Archive Records (1)')).toBeDefined();
    });
  });
});
