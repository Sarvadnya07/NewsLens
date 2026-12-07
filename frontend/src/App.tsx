import React, { Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AppLayout } from './components/layout/AppLayout';

const DashboardPage = React.lazy(() =>
  import('./pages/DashboardPage').then((module) => ({ default: module.DashboardPage })),
);
const NewsMonitorPage = React.lazy(() =>
  import('./pages/NewsMonitorPage').then((module) => ({ default: module.NewsMonitorPage })),
);
const AnalyzeArticlePage = React.lazy(() =>
  import('./pages/AnalyzeArticlePage').then((module) => ({ default: module.AnalyzeArticlePage })),
);
const EvidenceCoveragePage = React.lazy(() =>
  import('./pages/EvidenceCoveragePage').then((module) => ({ default: module.EvidenceCoveragePage })),
);
const IntegrationsPage = React.lazy(() =>
  import('./pages/IntegrationsPage').then((module) => ({ default: module.IntegrationsPage })),
);
const MethodologyPage = React.lazy(() =>
  import('./pages/MethodologyPage').then((module) => ({ default: module.MethodologyPage })),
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
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={<WorkspaceLoadingFallback />}>
          <Routes>
            <Route path="/" element={<AppLayout />}>
              <Route index element={<DashboardPage />} />
              <Route path="news" element={<NewsMonitorPage />} />
              <Route path="analyze" element={<AnalyzeArticlePage />} />
              <Route path="evidence" element={<EvidenceCoveragePage />} />
              <Route path="integrations" element={<IntegrationsPage />} />
              <Route path="methodology" element={<MethodologyPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  );
};

export default App;
