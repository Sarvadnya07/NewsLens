import React, { useState, useEffect, useRef } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  LayoutDashboard,
  Radio,
  FileSearch,
  Layers,
  Plug,
  BookOpen,
  RotateCw,
  Search,
  Menu,
  X,
} from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getErrorMessage, newsApi } from '../../services/api';
import { NewsLensLogo } from '../ui/NewsLensLogo';
import { ThemeToggle } from '../ui/ThemeToggle';
import { GlobalSearchModal } from '../ui/GlobalSearchModal';

const navItems = [
  {
    to: '/',
    label: 'Overview',
    icon: LayoutDashboard,
    badge: null,
    activeColor: 'text-teal-400 border-teal-400',
    badgeColor: '',
  },
  {
    to: '/news',
    label: 'News Monitor',
    icon: Radio,
    badge: 'LIVE',
    activeColor: 'text-emerald-400 border-emerald-400',
    badgeColor: 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30',
  },
  {
    to: '/analyze',
    label: 'Analyze Article',
    icon: FileSearch,
    badge: 'ML',
    activeColor: 'text-purple-400 border-purple-400',
    badgeColor: 'bg-purple-500/20 text-purple-300 border border-purple-500/30',
  },
  {
    to: '/evidence',
    label: 'Evidence & Coverage',
    icon: Layers,
    badge: 'OSINT',
    activeColor: 'text-amber-400 border-amber-400',
    badgeColor: 'bg-amber-500/20 text-amber-300 border border-amber-500/30',
  },
  {
    to: '/integrations',
    label: 'Integrations',
    icon: Plug,
    badge: 'API',
    activeColor: 'text-cyan-400 border-cyan-400',
    badgeColor: 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30',
  },
  {
    to: '/methodology',
    label: 'Methodology',
    icon: BookOpen,
    badge: null,
    activeColor: 'text-pink-400 border-pink-400',
    badgeColor: '',
  },
];

export const AppLayout: React.FC = () => {
  const queryClient = useQueryClient();
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [showRestored, setShowRestored] = useState(false);
  const wasUnhealthyRef = useRef(false);

  // Global Cmd+K / Ctrl+K keyboard shortcut
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // Real backend health state check with bounded exponential backoff for Render Free cold starts
  const healthQuery = useQuery({
    queryKey: ['health-ready'],
    queryFn: ({ signal }) => newsApi.getHealth(signal),
    retry: (failureCount) => (import.meta.env.MODE === 'test' ? false : failureCount < 3),
    retryDelay: (attemptIndex) => Math.min(2000 * 2 ** attemptIndex, 15000),
    refetchInterval: 30000,
    refetchOnWindowFocus: false,
  });
  const {
    data: health,
    isPending: isHealthPending,
    isFetching: isHealthFetching,
    isError: isHealthError,
    failureCount: healthFailureCount,
    refetch: refetchHealth,
  } = healthQuery;

  useEffect(() => {
    if (isHealthError || (health && !health.ready)) {
      wasUnhealthyRef.current = true;
      return;
    }
    if (!isHealthError && health?.ready && wasUnhealthyRef.current) {
      wasUnhealthyRef.current = false;
      setShowRestored(true);
      const timer = window.setTimeout(() => setShowRestored(false), 4000);
      return () => window.clearTimeout(timer);
    }
  }, [health, isHealthError]);

  const syncMutation = useMutation({
    mutationFn: () => newsApi.triggerRefresh(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      queryClient.invalidateQueries({ queryKey: ['articles'] });
      queryClient.invalidateQueries({ queryKey: ['coverage'] });
      queryClient.invalidateQueries({ queryKey: ['integrations-overview'] });
      queryClient.invalidateQueries({ queryKey: ['ingestionStatus'] });
    },
  });

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#F4F7FB] dark:bg-[#0B1424] text-slate-800 dark:text-slate-100 transition-colors duration-200">
      {/* Mobile Backdrop */}
      {isMobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs lg:hidden"
          onClick={() => setIsMobileMenuOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Global Search Modal */}
      <GlobalSearchModal isOpen={isSearchOpen} onClose={() => setIsSearchOpen(false)} />

      {/* Sidebar: Desktop fixed + Mobile responsive drawer */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 w-68 xl:w-72 bg-gradient-to-b from-[#08121E] via-[#0D1C2E] to-[#060D17] text-white flex flex-col justify-between shrink-0 shadow-2xl border-r border-[#192E46] transition-transform duration-200 ease-in-out lg:translate-x-0 select-none ${
          isMobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="overflow-y-auto">
          {/* Brand header */}
          <div className="p-5 xl:p-6 border-b border-[#142A3E] bg-[radial-gradient(ellipse_at_top,_rgba(32,199,183,0.15),transparent_75%)]">
            <div className="flex items-center justify-between">
              <NewsLensLogo size="md" variant="dark" showTagline={false} />
              <button
                onClick={() => setIsMobileMenuOpen(false)}
                className="lg:hidden p-1.5 text-slate-400 hover:text-white rounded-lg"
                aria-label="Close navigation menu"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <h1 className="font-bold text-sm tracking-tight text-white flex items-center gap-1.5 font-sans pt-2">
              <span>NewsLens India</span>
            </h1>
            <p className="text-[11px] text-slate-400 font-sans tracking-tight">
              See coverage. Examine evidence.
            </p>

            <div className="mt-3.5 pt-3 border-t border-[#142A3E]/70 flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-[#0A1E30] text-teal-300 border border-teal-500/30">
                <span className="w-1.5 h-1.5 rounded-full bg-teal-400 animate-pulse"></span>
                Media Observatory
              </span>
              <span className="text-[10px] text-slate-400 font-mono bg-white/5 px-2 py-0.5 rounded border border-white/5">
                v1.0-prod
              </span>
            </div>
          </div>

          {/* Section: Investigation Desk */}
          <div className="px-4 py-5">
            <p className="text-[10px] font-bold text-[#64748B] uppercase tracking-wider px-3 mb-2.5">
              Investigation Desk
            </p>
            <nav className="space-y-1" aria-label="Investigation Desk Navigation">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/'}
                    onClick={() => setIsMobileMenuOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center justify-between px-3.5 py-2.5 rounded-xl text-xs xl:text-sm font-medium transition-all ${
                        isActive
                          ? `bg-[#10273F] text-teal-300 border-l-4 font-semibold shadow-md pl-2.5 border-teal-400`
                          : 'text-[#CBD5E1] hover:bg-[#122A42]/70 hover:text-white'
                      }`
                    }
                  >
                    <div className="flex items-center gap-3">
                      <Icon className="w-4 h-4 xl:w-4.5 xl:h-4.5 shrink-0" />
                      <span>{item.label}</span>
                    </div>
                    {item.badge && (
                      <span
                        className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-bold uppercase tracking-wider ${
                          item.badgeColor || 'bg-white/10 text-[#A0AEC0]'
                        }`}
                      >
                        {item.badge}
                      </span>
                    )}
                  </NavLink>
                );
              })}
            </nav>
          </div>
        </div>

        {/* Datastore and Sync Widget in Sidebar */}
        <div className="p-4 border-t border-[#142A3E] bg-[#040B13]/95 backdrop-blur-xs">
          <div className="flex items-center justify-between mb-2.5 text-xs">
            <span className="flex items-center gap-1.5 text-teal-400 font-semibold text-[11px] tracking-wide">
              <span className="w-2 h-2 rounded-full bg-teal-400 animate-pulse"></span>
              {healthQuery.isError || (health && !health.ready) ? 'DEGRADED SERVICE' : 'LIVE DATASTORE'}
            </span>
            <span className="text-[10px] bg-teal-950/80 text-teal-300 px-2 py-0.5 rounded font-mono border border-teal-500/30">
              WAL SQLite
            </span>
          </div>
          <p className="text-[11px] text-[#94A3B8] leading-snug mb-3">
            {healthQuery.isError
              ? 'Readiness diagnostics are unavailable. Check the API connection.'
              : healthQuery.data
                ? `Database ${healthQuery.data.database} · ML model ${healthQuery.data.ml_model} · ${healthQuery.data.fact_checks_indexed} fact-check entries indexed`
                : 'Waiting for the backend readiness probe.'}
          </p>
          <button
            onClick={() => syncMutation.mutate()}
            disabled={syncMutation.isPending}
            className="w-full flex items-center justify-center gap-2 py-2 px-3 bg-gradient-to-r from-teal-600 via-teal-700 to-emerald-700 hover:from-teal-500 hover:to-emerald-600 text-white rounded-lg text-xs font-semibold transition-all shadow-md hover:shadow-lg disabled:opacity-50 cursor-pointer"
          >
            <RotateCw className={`w-3.5 h-3.5 ${syncMutation.isPending ? 'animate-spin' : ''}`} />
            {syncMutation.isPending ? 'Syncing Feeds...' : 'Sync Data Feeds'}
          </button>
          {syncMutation.isError && (
            <p role="alert" className="mt-2 text-[11px] leading-snug text-rose-300">
              {getErrorMessage(
                syncMutation.error,
                'Feed synchronization failed. Check admin access and API availability.',
              )}
            </p>
          )}
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden relative bg-[#F4F7FB] dark:bg-[#0B1424] transition-colors duration-200">
        {/* Subtle Ambient Observatory Grid */}
        <div className="absolute inset-0 bg-[radial-gradient(#CBD5E1_1px,transparent_1px)] dark:bg-[radial-gradient(#1A3048_1px,transparent_1px)] [background-size:24px_24px] opacity-40 dark:opacity-20 pointer-events-none" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_80%_50%_at_50%_-10%,rgba(32,199,183,0.06),rgba(37,99,235,0.03)_40%,transparent_75%)] dark:bg-[radial-gradient(ellipse_80%_50%_at_50%_-10%,rgba(32,199,183,0.1),rgba(37,99,235,0.06)_40%,transparent_75%)] pointer-events-none" />

        {/* Top Header Bar */}
        <header className="h-16 bg-white/90 dark:bg-[#0D1A29]/90 backdrop-blur-md border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 lg:px-10 flex items-center justify-between shrink-0 z-20 shadow-xs transition-colors duration-200">
          <div className="flex items-center gap-3 w-full max-w-md lg:max-w-lg xl:max-w-xl">
            {/* Mobile menu trigger */}
            <button
              onClick={() => setIsMobileMenuOpen(true)}
              className="lg:hidden p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg cursor-pointer"
              aria-label="Open navigation menu"
            >
              <Menu className="w-5 h-5" />
            </button>

            {/* Interactive Search Bar Trigger */}
            <button
              type="button"
              onClick={() => setIsSearchOpen(true)}
              className="relative w-full flex items-center text-left pl-10 pr-3 sm:pr-4 py-2 text-xs bg-slate-50 dark:bg-[#122234] border border-slate-200 dark:border-[#1E3A56] rounded-lg text-slate-500 dark:text-slate-400 hover:border-teal-500/60 focus:outline-none transition-all font-sans cursor-pointer group shadow-2xs"
            >
              <Search className="w-4 h-4 text-slate-400 group-hover:text-teal-500 absolute left-3.5 top-1/2 -translate-y-1/2 transition-colors" />
              <span className="truncate">Search Indian news topics, claims, keywords...</span>
              <kbd className="hidden sm:inline-block ml-auto px-2 py-0.5 text-[10px] font-mono bg-white dark:bg-slate-800 text-slate-500 dark:text-slate-400 rounded border border-slate-200 dark:border-slate-700 shadow-2xs">
                ⌘K
              </kbd>
            </button>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 text-xs font-medium text-slate-600 dark:text-slate-300">
            {/* Real Backend Status Indicator */}
            {isHealthFetching && healthFailureCount > 0 ? (
              <div
                title="Backend is waking up from idle sleep; retrying connection"
                className="flex items-center gap-1.5 px-3 py-1 bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-900 rounded-full text-[11px] font-semibold"
              >
                <span className="w-2 h-2 rounded-full bg-amber-500 animate-pulse"></span>
                <span className="hidden sm:inline">Backend waking up</span>
              </div>
            ) : isHealthError ? (
              <button
                type="button"
                onClick={() => void refetchHealth()}
                title="Backend service unreachable — click to retry connection"
                className="flex items-center gap-1.5 px-3 py-1 bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-900 rounded-full text-[11px] font-semibold cursor-pointer hover:bg-red-100 dark:hover:bg-red-950/60 transition-colors"
              >
                <span className="w-2 h-2 rounded-full bg-red-500"></span>
                <span className="hidden sm:inline">Backend offline</span>
              </button>
            ) : health && health.database !== 'connected' ? (
              <button
                type="button"
                onClick={() => void refetchHealth()}
                title="API online, but SQLite datastore is unreachable — click to retry"
                className="flex items-center gap-1.5 px-3 py-1 bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-900 rounded-full text-[11px] font-semibold cursor-pointer"
              >
                <span className="w-2 h-2 rounded-full bg-red-500"></span>
                <span className="hidden sm:inline">Database unavailable</span>
              </button>
            ) : health && health.ml_model !== 'loaded' ? (
              <button
                type="button"
                onClick={() => void refetchHealth()}
                title={`API online, ML model status: ${health.ml_model}`}
                className="flex items-center gap-1.5 px-3 py-1 bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-900 rounded-full text-[11px] font-semibold cursor-pointer"
              >
                <span className="w-2 h-2 rounded-full bg-amber-500 animate-pulse"></span>
                <span className="hidden sm:inline">
                  {String(health.ml_model) === 'loading' ? 'ML model loading' : 'ML model unavailable'}
                </span>
              </button>
            ) : health && !health.ready ? (
              <button
                type="button"
                onClick={() => void refetchHealth()}
                title="Backend is reachable but readiness checks report degraded dependencies"
                className="flex items-center gap-1.5 px-3 py-1 bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-900 rounded-full text-[11px] font-semibold cursor-pointer"
              >
                <span className="w-2 h-2 rounded-full bg-amber-500"></span>
                <span className="hidden sm:inline">Service degraded</span>
              </button>
            ) : health && health.ready ? (
              <div
                title={`Database: ${health.database} • ML Classifier: ${health.ml_model}`}
                className="flex items-center gap-1.5 px-3 py-1 bg-teal-50 dark:bg-teal-950/40 border border-teal-200/70 dark:border-teal-800/60 rounded-full text-[11px] text-teal-800 dark:text-teal-300 font-medium shadow-xs"
              >
                <span className="w-2 h-2 rounded-full bg-teal-500 animate-pulse"></span>
                <span className="hidden md:inline">
                  {showRestored ? 'Connection restored' : 'API Synchronized'}
                </span>
                <span className="md:hidden">Live</span>
              </div>
            ) : (
              <div className="flex items-center gap-1.5 px-3 py-1 bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 rounded-full text-[11px]">
                <span className="w-2 h-2 rounded-full bg-slate-400 animate-pulse"></span>
                <span className="hidden sm:inline">
                  {isHealthPending ? 'Connecting to intelligence service...' : 'Connecting...'}
                </span>
              </div>
            )}

            {/* Dark Mode Toggle Button */}
            <ThemeToggle />
          </div>
        </header>

        {/* Dynamic Route Body */}
        <main className="flex-1 overflow-y-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-10 lg:py-8 scroll-smooth relative z-10">
          <div className="max-w-[1680px] 2xl:max-w-[1760px] mx-auto w-full">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
};
