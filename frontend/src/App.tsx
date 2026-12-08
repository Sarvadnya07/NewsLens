import React, { Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from './context';
import { AppLayout } from './components/layout/AppLayout';
import { LoadingSkeleton } from './components/ui/LoadingSkeleton';

// Code-split pages for performance optimization
const DashboardPage = React.lazy(() =>
  import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage }))
);
const NewsMonitorPage = React.lazy(() =>
  import('./pages/NewsMonitorPage').then((m) => ({ default: m.NewsMonitorPage }))
);
const AnalyzeArticlePage = React.lazy(() =>
  import('./pages/AnalyzeArticlePage').then((m) => ({ default: m.AnalyzeArticlePage }))
);
const EvidenceCoveragePage = React.lazy(() =>
  import('./pages/EvidenceCoveragePage').then((m) => ({ default: m.EvidenceCoveragePage }))
);
const IntegrationsPage = React.lazy(() =>
  import('./pages/IntegrationsPage').then((m) => ({ default: m.IntegrationsPage }))
);
const MethodologyPage = React.lazy(() =>
  import('./pages/MethodologyPage').then((m) => ({ default: m.MethodologyPage }))
);

const PageLoader: React.FC = () => (
  <div className="space-y-6 p-4">
    <div className="h-10 w-48 bg-slate-200 dark:bg-slate-800 rounded-lg animate-pulse" />
    <LoadingSkeleton count={3} className="h-28 rounded-xl" />
  </div>
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      staleTime: 1000 * 60 * 2, // 2 minutes
      retry: 1,
    },
  },
});

const WorkspaceLoadingFallback: React.FC = () => (
  <div
    className="grid min-h-[60vh] place-items-center px-6 text-sm text-slate-500"
    role="status"
    aria-live="polite"
  >
    Loading workspace…
  </div>
);

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<AppLayout />}>
              <Route
                index
                element={
                  <Suspense fallback={<PageLoader />}>
                    <DashboardPage />
                  </Suspense>
                }
              />
              <Route
                path="news"
                element={
                  <Suspense fallback={<PageLoader />}>
                    <NewsMonitorPage />
                  </Suspense>
                }
              />
              <Route
                path="analyze"
                element={
                  <Suspense fallback={<PageLoader />}>
                    <AnalyzeArticlePage />
                  </Suspense>
                }
              />
              <Route
                path="evidence"
                element={
                  <Suspense fallback={<PageLoader />}>
                    <EvidenceCoveragePage />
                  </Suspense>
                }
              />
              <Route
                path="integrations"
                element={
                  <Suspense fallback={<PageLoader />}>
                    <IntegrationsPage />
                  </Suspense>
                }
              />
              <Route
                path="methodology"
                element={
                  <Suspense fallback={<PageLoader />}>
                    <MethodologyPage />
                  </Suspense>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
};

export default App;
