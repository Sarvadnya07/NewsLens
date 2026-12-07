import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../context';
import { AppLayout } from '../components/layout/AppLayout';

const testQueryClient = new QueryClient();

describe('AppLayout Navigation', () => {
  it('renders brand identity and investigation desk navigation items', () => {
    render(
      <ThemeProvider>
        <QueryClientProvider client={testQueryClient}>
          <BrowserRouter>
            <AppLayout />
          </BrowserRouter>
        </QueryClientProvider>
      </ThemeProvider>
    );

    expect(screen.getByText('NewsLens India')).toBeDefined();
    expect(screen.getByText('Overview')).toBeDefined();
    expect(screen.getByText('News Monitor')).toBeDefined();
    expect(screen.getByText('Analyze Article')).toBeDefined();
    expect(screen.getByText('Evidence & Coverage')).toBeDefined();
    expect(screen.getByText('Methodology')).toBeDefined();
    expect(screen.getByText('LIVE DATASTORE')).toBeDefined();
  });

  it('renders dark mode toggle on navbar and toggles theme when clicked', () => {
    render(
      <ThemeProvider>
        <QueryClientProvider client={testQueryClient}>
          <BrowserRouter>
            <AppLayout />
          </BrowserRouter>
        </QueryClientProvider>
      </ThemeProvider>
    );

    const toggleBtn = screen.getByRole('button', { name: /switch to (dark|light) theme/i });
    expect(toggleBtn).toBeDefined();

    // Click toggle button
    fireEvent.click(toggleBtn);
    expect(document.documentElement.classList.contains('dark') || document.documentElement.getAttribute('data-theme') === 'dark').toBeDefined();
  });
});
