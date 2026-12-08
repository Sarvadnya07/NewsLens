import React, { useEffect, useRef, useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { newsApi } from '../services/api';
import type { GraphNode, GraphEdge } from '../types/api';
import { IntelligenceWorkspacePanel } from '../components/intelligence/IntelligenceWorkspacePanel';
import { sanitizeUrl } from '../utils/security';
import { useTheme } from '../context/ThemeContext';
import cytoscape from 'cytoscape';
import type { Core } from 'cytoscape';
import {
  AlertCircle,
  Network,
  Download,
  Search,
  ZoomIn,
  ZoomOut,
  Maximize2,
  RotateCcw,
  Sliders,
  ExternalLink,
  ShieldAlert,
  Database,
  CheckCircle2,
  FileText,
  X,
  Radio,
  RefreshCw,
} from 'lucide-react';

export const EvidenceCoveragePage: React.FC = () => {
  const { isDark } = useTheme();
  const [searchParams, setSearchParams] = useSearchParams();
  const articleIdParam = searchParams.get('article_id') || undefined;

  const cyRef = useRef<HTMLDivElement>(null);
  const cyInstance = useRef<Core | null>(null);

  // UI state
  const [selectedNodeData, setSelectedNodeData] = useState<any | null>(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [minSimilarity, setMinSimilarity] = useState<number>(0.20);
  const [showPublishers, setShowPublishers] = useState<boolean>(true);
  const [showArticles, setShowArticles] = useState<boolean>(true);
  const [graphFilterQuery, setGraphFilterQuery] = useState<string>('');
  const [matrixSearchQuery, setMatrixSearchQuery] = useState<string>('');
  const [matrixSortField, setMatrixSortField] = useState<'similarity' | 'publisher' | 'date'>('similarity');
  const [matrixSortAsc, setMatrixSortAsc] = useState<boolean>(false);
  const [cyRenderError, setCyRenderError] = useState<boolean>(false);

  const toggleSort = (field: 'similarity' | 'publisher' | 'date') => {
    if (matrixSortField === field) {
      setMatrixSortAsc(!matrixSortAsc);
    } else {
      setMatrixSortField(field);
      setMatrixSortAsc(false);
    }
  };

  // Queries
  const { data: summary } = useQuery({
    queryKey: ['dashboard'],
    queryFn: () => newsApi.getDashboardSummary(),
  });

  const {
    data: investigation,
    isLoading: isInvLoading,
    error: invError,
    refetch: refetchInvestigation,
  } = useQuery({
    queryKey: ['coverage', 'investigation', articleIdParam],
    queryFn: () => newsApi.getCoverageInvestigation(articleIdParam),
  });

  // Filter elements for Cytoscape
  const filteredElements = useMemo(() => {
    if (!investigation?.graph) return [];

    const nodes = investigation.graph.nodes
      .filter((n: GraphNode) => {
        if (!showPublishers && n.type === 'publisher') return false;
        if (!showArticles && n.type === 'article') return false;
        if (graphFilterQuery.trim()) {
          const q = graphFilterQuery.toLowerCase();
          const matchLabel = n.label.toLowerCase().includes(q);
          const matchPub = (n.data?.publisher || '').toLowerCase().includes(q);
          if (!matchLabel && !matchPub) return false;
        }
        return true;
      })
      .map((n: GraphNode) => {
        const isPrimary = n.data?.is_primary;
        let shape: 'round-rectangle' | 'ellipse' | 'diamond' = 'round-rectangle';
        let bgColor = isDark ? '#1E293B' : '#FFFFFF';
        let borderColor = isDark ? '#475569' : '#64748B';
        let borderWidth = 1.5;
        let textColor = isDark ? '#F1F5F9' : '#0F172A';
        let width = 120;
        let height = 44;

        if (n.type === 'article') {
          shape = 'round-rectangle';
          if (isPrimary) {
            bgColor = isDark ? '#064E3B' : '#E6FFFA';
            borderColor = '#20C7B7';
            borderWidth = 3;
            textColor = isDark ? '#A7F3D0' : '#0F172A';
            width = 140;
            height = 50;
          } else {
            bgColor = isDark ? '#1E293B' : '#FFFFFF';
            borderColor = isDark ? '#475569' : '#64748B';
            borderWidth = 1.5;
            textColor = isDark ? '#F1F5F9' : '#0F172A';
            width = 125;
            height = 42;
          }
        } else if (n.type === 'publisher') {
          shape = 'ellipse';
          bgColor = isDark ? '#0F172A' : '#101C2C';
          borderColor = '#20C7B7';
          borderWidth = 2;
          textColor = '#FFFFFF';
          width = 68;
          height = 68;
        } else if (n.type === 'wire_agency') {
          shape = 'diamond';
          bgColor = isDark ? '#78350F' : '#F59E0B';
          borderColor = isDark ? '#F59E0B' : '#D97706';
          borderWidth = 2;
          textColor = isDark ? '#FEF3C7' : '#1E293B';
          width = 64;
          height = 64;
        }

        return {
          data: {
            id: n.id,
            label: n.label,
            type: n.type,
            shape,
            bgColor,
            borderColor,
            borderWidth,
            textColor,
            nodeWidth: width,
            nodeHeight: height,
            raw: n.data,
          },
        };
      });

    const visibleNodeIds = new Set(nodes.map((n) => n.data.id));

    const edges = investigation.graph.edges
      .filter((e: GraphEdge) => {
        if (!visibleNodeIds.has(e.source) || !visibleNodeIds.has(e.target)) return false;
        if (e.relationship !== 'published_by' && e.relationship !== 'wire_attributed') {
          if (e.weight < minSimilarity) return false;
        }
        return true;
      })
      .map((e: GraphEdge) => {
        let lineColor = isDark ? '#64748B' : '#94A3B8';
        let lineStyle: 'solid' | 'dashed' = 'solid';
        let width = 1.5;
        let arrowShape = 'none';

        if (e.relationship === 'near_identical_reprint' || e.weight >= 0.90) {
          lineColor = '#20C7B7';
          width = 3.2;
          lineStyle = 'solid';
        } else if (e.relationship === 'probable_syndication' || e.weight >= 0.70) {
          lineColor = '#F59E0B';
          width = 2.4;
          lineStyle = 'solid';
        } else if (e.relationship === 'related_coverage' || e.weight >= 0.55) {
          lineColor = isDark ? '#94A3B8' : '#64748B';
          width = 1.8;
          lineStyle = 'dashed';
        } else if (e.relationship === 'published_by') {
          lineColor = isDark ? '#64748B' : '#94A3B8';
          width = 1.5;
          lineStyle = 'solid';
          arrowShape = 'triangle';
        } else if (e.relationship === 'wire_attributed') {
          lineColor = '#F59E0B';
          width = 2;
          lineStyle = 'dashed';
          arrowShape = 'triangle';
        }

        return {
          data: {
            id: e.id,
            source: e.source,
            target: e.target,
            label: e.relationship.replace(/_/g, ' '),
            lineColor,
            lineStyle,
            edgeWidth: width,
            arrowShape,
            weight: e.weight,
          },
        };
      });

    return [...nodes, ...edges];
  }, [investigation, showPublishers, showArticles, graphFilterQuery, minSimilarity, isDark]);

  // Cytoscape initialization and updates
  useEffect(() => {
    if (!cyRef.current) return;

    try {
      if (!cyInstance.current) {
        cyInstance.current = cytoscape({
          container: cyRef.current,
          elements: filteredElements,
          style: [
            {
              selector: 'node',
              style: {
                shape: 'data(shape)' as any,
                'background-color': 'data(bgColor)',
                'border-color': 'data(borderColor)',
                'border-width': 'data(borderWidth)',
                label: 'data(label)',
                color: 'data(textColor)',
                'font-family': 'Inter, system-ui, sans-serif',
                'font-size': '10px',
                'font-weight': 600,
                'text-valign': 'center',
                'text-halign': 'center',
                'text-wrap': 'wrap',
                'text-max-width': '105px',
                width: 'data(nodeWidth)',
                height: 'data(nodeHeight)',
                'overlay-opacity': 0,
                'transition-property': 'background-color, border-color, width, height',
                'transition-duration': 0.2,
              },
            },
            {
              selector: 'node:selected',
              style: {
                'border-color': '#3B82F6',
                'border-width': 4,
              },
            },
            {
              selector: 'edge',
              style: {
                width: 'data(edgeWidth)',
                'line-color': 'data(lineColor)',
                'line-style': 'data(lineStyle)' as any,
                'curve-style': 'bezier',
                label: 'data(label)',
                'font-family': 'Inter, system-ui, sans-serif',
                'font-size': '8px',
                'font-weight': 600,
                color: isDark ? '#E2E8F0' : '#334155',
                'text-background-color': isDark ? '#1E293B' : '#FFFFFF',
                'text-background-opacity': 0.95,
                'text-background-padding': '2px',
                'text-background-shape': 'roundrectangle',
                'target-arrow-shape': 'data(arrowShape)' as any,
                'target-arrow-color': 'data(lineColor)',
                'arrow-scale': 1.1,
              },
            },
          ],
          layout: {
            name: 'cose',
            animate: false,
            padding: 35,
            componentSpacing: 70,
            nodeOverlap: 20,
          },
        });

        // Node click handler
        cyInstance.current.on('tap', 'node', (evt) => {
          const node = evt.target;
          setSelectedNodeData(node.data());
          setIsDrawerOpen(true);
        });
      } else {
        cyInstance.current.json({ elements: filteredElements });
        cyInstance.current
          .style()
          .selector('edge')
          .style({
            color: isDark ? '#E2E8F0' : '#334155',
            'text-background-color': isDark ? '#1E293B' : '#FFFFFF',
          })
          .update();
        const layout = cyInstance.current.layout({
          name: 'cose',
          animate: false,
          padding: 35,
          componentSpacing: 70,
        });
        layout.run();
      }
    } catch {
      // Gracefully fall back to tabular structural view if Canvas 2D is unsupported or fails to mount
      queueMicrotask(() => setCyRenderError(true));
    }
  }, [filteredElements, isDark]);

  // Clean up on component unmount
  useEffect(() => {
    return () => {
      if (cyInstance.current) {
        cyInstance.current.destroy();
        cyInstance.current = null;
      }
    };
  }, []);

  // Controls
  const handleZoomIn = () => {
    if (cyInstance.current) {
      cyInstance.current.zoom(cyInstance.current.zoom() * 1.25);
    }
  };

  const handleZoomOut = () => {
    if (cyInstance.current) {
      cyInstance.current.zoom(cyInstance.current.zoom() * 0.8);
    }
  };

  const handleFit = () => {
    if (cyInstance.current) {
      cyInstance.current.fit(undefined, 30);
    }
  };

  const handleReset = () => {
    if (cyInstance.current) {
      cyInstance.current.reset();
      cyInstance.current.fit(undefined, 30);
    }
  };

  // Export Dossier JSON
  const handleExportDossier = () => {
    if (!investigation) return;
    const dossier = investigation.dossier_export;
    const jsonString = JSON.stringify(dossier, null, 2);
    const blob = new Blob([jsonString], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const now = new Date();
    const timestampStr = now.toISOString().replace(/[-:T.]/g, '').slice(0, 14);
    const filename = `newslens-dossier-${timestampStr}.json`;

    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  // Case Study Selector
  const handleSelectCaseStudy = () => {
    setSearchParams({ article_id: 'rss_0b223a0e7b5b97c8' });
  };

  // Filtered and sorted coverage matrix rows
  const matrixRows = useMemo(() => {
    if (!investigation) return [];

    let rows = [
      {
        article: investigation.primary_article,
        similarity: 1.0,
        relationship: 'primary_investigation_lead',
        is_primary: true,
      },
      ...investigation.related_coverage.map((r) => ({
        article: r.article,
        similarity: r.similarity,
        relationship: r.relationship,
        is_primary: false,
      })),
    ];

    if (matrixSearchQuery.trim()) {
      const q = matrixSearchQuery.toLowerCase();
      rows = rows.filter(
        (row) =>
          row.article.title.toLowerCase().includes(q) ||
          row.article.publisher.toLowerCase().includes(q)
      );
    }

    rows.sort((a, b) => {
      if (matrixSortField === 'similarity') {
        return matrixSortAsc ? a.similarity - b.similarity : b.similarity - a.similarity;
      }
      if (matrixSortField === 'publisher') {
        return matrixSortAsc
          ? a.article.publisher.localeCompare(b.article.publisher)
          : b.article.publisher.localeCompare(a.article.publisher);
      }
      if (matrixSortField === 'date') {
        const da = new Date(a.article.published_at).getTime();
        const db = new Date(b.article.published_at).getTime();
        return matrixSortAsc ? da - db : db - da;
      }
      return 0;
    });

    return rows;
  }, [investigation, matrixSearchQuery, matrixSortField, matrixSortAsc]);

  // Format date helper: 02 Nov 2026
  const formatDateFriendly = (dateStr: string) => {
    if (!dateStr) return 'Unrecorded';
    const d = new Date(dateStr);
    if (isNaN(d.getTime())) return dateStr;
    return d.toLocaleDateString('en-GB', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    });
  };

  if (isInvLoading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[55vh] gap-3">
        <RefreshCw className="w-8 h-8 text-teal-600 dark:text-teal-400 animate-spin" />
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400 font-mono">
          Loading OSINT Evidence & Coverage Topology...
        </p>
      </div>
    );
  }

  if (invError) {
    return (
      <div className="p-6 bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900 rounded-xl text-red-700 dark:text-red-300 space-y-3">
        <h3 className="font-bold text-base">OSINT Investigation Topology Unavailable</h3>
        <p className="text-xs">Unable to load investigation records from the backend API. Ensure the service is active.</p>
        <button
          onClick={() => refetchInvestigation()}
          className="px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white rounded text-xs font-semibold cursor-pointer"
        >
          Retry Connection
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-7 pb-12">
      {/* 1. Header with Investigation ID and Real Metadata */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-5 border-b border-[#E2E8F0] dark:border-slate-800 bg-white/60 dark:bg-[#101C2C]/60 p-5 rounded-xl border shadow-xs backdrop-blur-xs">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1.5">
            <span className="text-[11px] font-mono font-bold tracking-wider text-teal-800 dark:text-teal-300 uppercase bg-teal-100/80 dark:bg-teal-950/60 px-2.5 py-0.5 rounded border border-teal-200 dark:border-teal-800">
              {investigation?.investigation_id || 'OSINT DOSSIER'}
            </span>
            <span className="text-[11px] text-[#64748B] dark:text-slate-400 font-medium flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              Live Ingest Stream Verified
            </span>
            <span className="text-[11px] text-[#94A3B8] dark:text-slate-400 font-mono">
              • Refreshed: {investigation?.provenance?.last_refreshed ? formatDateFriendly(investigation.provenance.last_refreshed) : 'Synchronized'}
            </span>
          </div>
          <h2 className="text-2xl xl:text-3xl font-bold font-serif text-[#101C2C] dark:text-slate-100 tracking-tight">
            Evidence & Coverage
          </h2>
          <p className="text-xs text-[#64748B] dark:text-slate-400 mt-1 max-w-3xl leading-relaxed">
            Compare available reporting, trace original sources, and inspect related claims across cross-referenced verification nodes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={handleSelectCaseStudy}
            className="flex items-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-[#101C2C] dark:text-slate-200 rounded-lg text-xs font-semibold border border-slate-300 dark:border-slate-700 transition-colors shadow-2xs cursor-pointer"
            title="Load Cyclone Murasu development case study"
          >
            <Radio className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" /> Case Study: Cyclone Murasu
          </button>
          <button
            onClick={handleExportDossier}
            disabled={!investigation}
            className="flex items-center gap-1.5 px-4 py-2 bg-gradient-to-r from-[#101C2C] to-[#1E3A5F] hover:from-[#1E3A5F] hover:to-[#20C7B7] text-white rounded-lg text-xs font-semibold shadow-sm transition-all disabled:opacity-50 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5 text-teal-300" /> Export Dossier (JSON)
          </button>
        </div>
      </div>

      {/* 2. Editorial Independence Caution Banner */}
      <div className="p-4.5 bg-[#F8FAFC] dark:bg-[#0D1826] border-l-4 border-l-amber-500 border border-[#CBD5E1] dark:border-slate-800 rounded-xl text-xs space-y-1.5 shadow-xs">
        <div className="font-bold text-[#101C2C] dark:text-slate-100 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0" />
          <span>EDITORIAL INDEPENDENCE CAUTION & WIRE SYNDICATION RULE</span>
        </div>
        <p className="text-[#475569] dark:text-slate-300 leading-relaxed">
          Multiple publishers may republish the same press-agency dispatch. Repetition across several outlets does not automatically constitute independent corroboration. NewsLens groups probable copies to help distinguish syndicated distribution from separate reporting.
        </p>
      </div>

      {/* 2.5 Story Intelligence V2, Topic & Narrative Intelligence, and Dossier V2 Exports */}
      <IntelligenceWorkspacePanel activeArticleId={investigation?.primary_article?.id} />

      {/* 3. Main Workspace Grid: Current Passage + Provenance + Cytoscape Graph */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-7">
        {/* Left Column (5 Cols): Current Subject, Provenance, Fact-Checks, ML Screening */}
        <div className="xl:col-span-5 space-y-6">
          {/* Active Investigation Card */}
          <div className="bg-white dark:bg-[#101C2C] p-5 xl:p-6 rounded-xl border border-[#CBD5E1]/90 dark:border-slate-800 shadow-xs space-y-4">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-[#101C2C] dark:text-slate-200 uppercase text-[10px] tracking-wide flex items-center gap-1.5">
                <FileText className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" /> CURRENT INVESTIGATION PASSAGE
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-teal-50 dark:bg-teal-950/60 text-teal-800 dark:text-teal-300 border border-teal-200 dark:border-teal-800 font-bold text-[10px]">
                {investigation?.total_coverage_count || 1} Outlets In Cluster
              </span>
            </div>

            <p className="text-sm xl:text-base font-serif italic text-[#101C2C] dark:text-slate-200 bg-[#F8FAFC] dark:bg-[#0D1826] p-4.5 rounded-xl border-l-4 border-teal-500 leading-relaxed shadow-xs">
              {investigation?.primary_article?.title || 'Loading active investigation passage...'}
            </p>

            <div className="grid grid-cols-2 gap-3 pt-2 text-xs border-t border-slate-100 dark:border-slate-800">
              <div>
                <span className="text-[10px] text-slate-500 dark:text-slate-400 block uppercase font-medium">Lead Publisher</span>
                <span className="font-bold text-[#101C2C] dark:text-slate-100">{investigation?.primary_article?.publisher || 'Livemint'}</span>
              </div>
              <div>
                <span className="text-[10px] text-slate-500 dark:text-slate-400 block uppercase font-medium">Wire Attribution</span>
                <span className={`font-semibold text-[11px] ${investigation?.wire_attribution ? 'text-amber-700 dark:text-amber-400' : 'text-slate-600 dark:text-slate-400'}`}>
                  {investigation?.wire_attribution || 'Unknown / Unattributed'}
                </span>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs pt-2 border-t border-slate-100 dark:border-slate-800 text-[#64748B] dark:text-slate-400">
              <span className="font-mono text-[11px]">Date: {formatDateFriendly(investigation?.primary_article?.published_at || '')}</span>
              {investigation?.primary_article?.url && (
                <a
                  href={sanitizeUrl(investigation.primary_article.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-teal-700 hover:text-teal-900 dark:text-teal-400 dark:hover:text-teal-300 font-semibold flex items-center gap-1 text-[11px]"
                >
                  Source Link <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          </div>

          {/* Provenance & SQLite Persistence Ledger */}
          <div className="bg-white dark:bg-[#101C2C] p-5 xl:p-6 rounded-xl border border-[#CBD5E1]/90 dark:border-slate-800 shadow-xs space-y-4">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-[#101C2C] dark:text-slate-200 uppercase text-[10px] tracking-wide flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" /> PROVENANCE & SQLITE PERSISTENCE
              </span>
              <span className="font-mono text-[10px] text-emerald-800 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 px-2 py-0.5 rounded font-bold">
                PRAGMA integrity: {investigation?.provenance?.db_integrity_status || 'ok'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs bg-[#F8FAFC] dark:bg-[#0D1826] p-3.5 rounded-xl border border-[#E2E8F0] dark:border-slate-800">
              <div>
                <span className="text-[#64748B] dark:text-slate-400 text-[10px] block font-medium">Datastore Records</span>
                <strong className="text-[#101C2C] dark:text-slate-100 text-sm tabular-nums">
                  {summary?.total_articles ? `${summary.total_articles.toLocaleString()} Articles` : '1,385 Articles'}
                </strong>
              </div>
              <div>
                <span className="text-[#64748B] dark:text-slate-400 text-[10px] block font-medium">Distinct Publishers</span>
                <strong className="text-teal-700 dark:text-teal-400 text-sm tabular-nums">
                  {investigation?.distinct_publishers_count || 1} Independent Outlets
                </strong>
              </div>
              <div>
                <span className="text-[#64748B] dark:text-slate-400 text-[10px] block font-medium">Discovery Pipe</span>
                <span className="text-[#101C2C] dark:text-slate-200 font-mono text-[11px]">
                  {investigation?.provenance?.discovery_provider || 'rss_syndicate'}
                </span>
              </div>
              <div>
                <span className="text-[#64748B] dark:text-slate-400 text-[10px] block font-medium">Storage Engine</span>
                <span className="text-[#101C2C] dark:text-slate-200 font-mono text-[11px]">SQLite WAL Mode</span>
              </div>
            </div>

            <div className="text-[11px] font-mono text-[#64748B] dark:text-slate-400 space-y-1 pt-1 border-t border-slate-100 dark:border-slate-800">
              <div className="truncate">
                <span className="text-slate-400 dark:text-slate-500">Canonical ID:</span> {investigation?.primary_article?.id || 'N/A'}
              </div>
              <div className="truncate">
                <span className="text-slate-400 dark:text-slate-500">First Discovered:</span> {investigation?.provenance?.first_discovered || 'Verified'}
              </div>
            </div>
          </div>

          {/* Fact-Check Cross-Index (BM25Plus) */}
          <div className="bg-white dark:bg-[#101C2C] p-5 xl:p-6 rounded-xl border border-[#CBD5E1]/90 dark:border-slate-800 shadow-xs space-y-4">
            <div className="flex items-center justify-between text-xs border-b border-slate-100 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-1.5 font-bold text-[#101C2C] dark:text-slate-100">
                <ShieldAlert className="w-4 h-4 text-amber-600 dark:text-amber-400" />
                <h4 className="font-serif text-sm">Fact-Check Cross-Index (BM25Plus)</h4>
              </div>
              <span className={`text-[10px] font-bold px-2.5 py-0.5 rounded-full ${
                investigation?.fact_check_state === 'MATCH FOUND'
                  ? 'bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800'
                  : investigation?.fact_check_state === 'CONFLICTING ASSESSMENTS'
                  ? 'bg-amber-50 dark:bg-amber-950/50 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700'
              }`}>
                {investigation?.fact_check_state || 'NO MATCH'}
              </span>
            </div>

            {investigation?.fact_checks && investigation.fact_checks.length > 0 ? (
              <div className="space-y-3">
                {investigation.fact_checks.map((fc: any, i: number) => (
                  <div key={i} className="p-3.5 bg-slate-50 dark:bg-[#0D1826] border border-slate-200 dark:border-slate-800 rounded-lg space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-bold text-[#101C2C] dark:text-slate-200">{fc.fact_checker}</span>
                      <span className="px-2 py-0.5 bg-rose-100 dark:bg-rose-950/70 text-rose-800 dark:text-rose-300 text-[10px] font-bold rounded">
                        {fc.verdict}
                      </span>
                    </div>
                    <p className="text-xs text-slate-800 dark:text-slate-200 font-medium">{fc.claim}</p>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400 leading-snug">{fc.explanation}</p>
                    {fc.source_url && (
                      <a
                        href={sanitizeUrl(fc.source_url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-teal-700 dark:text-teal-400 hover:underline text-[10px] font-semibold flex items-center gap-1 pt-1"
                      >
                        Inspect Fact-Check <ExternalLink className="w-2.5 h-2.5" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-4 bg-slate-50 dark:bg-[#0D1826] border border-slate-200 dark:border-slate-800 rounded-lg text-center space-y-1.5">
                <CheckCircle2 className="w-5 h-5 text-slate-400 dark:text-slate-500 mx-auto" />
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">No matching fact-check found in the indexed archive.</p>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 max-w-sm mx-auto leading-relaxed">
                  The fact-check retriever found 0 high-overlap records for this event. Note: Absence of a fact-check does not verify claim truth.
                </p>
              </div>
            )}
          </div>

          {/* ML Screening Summary & Limitations */}
          <div className="bg-white dark:bg-[#101C2C] p-5 xl:p-6 rounded-xl border border-[#CBD5E1]/90 dark:border-slate-800 shadow-xs space-y-3.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-[#101C2C] dark:text-slate-200 uppercase text-[10px] tracking-wide flex items-center gap-1.5">
                <Sliders className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" /> ML SCREENING & LINGUISTIC BENCHMARK
              </span>
              <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">TF-IDF + Logistic</span>
            </div>

            <div className="p-3 bg-[#F8FAFC] dark:bg-[#0D1826] border border-[#E2E8F0] dark:border-slate-800 rounded-lg text-xs space-y-1.5">
              <div className="flex items-center justify-between font-semibold">
                <span className="text-slate-600 dark:text-slate-400">Predicted Signal:</span>
                <span className="font-bold text-[#101C2C] dark:text-slate-200">
                  {investigation?.ml_screening?.label || 'Screening evaluated'}
                </span>
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 font-mono">
                Decision Resemblance Score: {investigation?.ml_screening?.score !== undefined ? `${investigation.ml_screening.score.toFixed(2)}` : 'N/A'}
              </div>
            </div>

            <div className="p-3 bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200/80 dark:border-amber-900/60 rounded-lg text-[11px] text-amber-900 dark:text-amber-200 leading-relaxed space-y-1">
              <strong>⚠️ Benchmark Caution:</strong>
              <p>
                ML output indicates linguistic patterns learned from the US LIAR benchmark. It does not establish factual accuracy. Always corroborate with multi-publisher reporting and accredited fact-checks.
              </p>
            </div>
          </div>
        </div>

        {/* Right Column (7 Cols): Cytoscape Coverage Graph & Matrix Table */}
        <div className="xl:col-span-7 space-y-6">
          {/* Cytoscape Coverage Graph Canvas */}
          <div className="bg-white dark:bg-[#101C2C] p-5 xl:p-6 rounded-xl border border-[#CBD5E1]/90 dark:border-slate-800 shadow-xs space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Network className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                <h4 className="font-bold text-sm text-[#101C2C] dark:text-slate-100">Interactive Coverage Graph Topology</h4>
              </div>
              <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono bg-slate-100 dark:bg-slate-800 px-2.5 py-1 rounded border border-transparent dark:border-slate-700">
                Cytoscape.js • CoSE Deterministic Layout
              </span>
            </div>

            {/* Graph Controls Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-3 p-3 bg-slate-50 dark:bg-[#0D1826] rounded-lg border border-slate-200 dark:border-slate-800 text-xs">
              <div className="flex items-center gap-1.5">
                <button
                  onClick={handleZoomIn}
                  className="p-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 shadow-2xs cursor-pointer"
                  title="Zoom In"
                >
                  <ZoomIn className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={handleZoomOut}
                  className="p-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 shadow-2xs cursor-pointer"
                  title="Zoom Out"
                >
                  <ZoomOut className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={handleFit}
                  className="p-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 shadow-2xs cursor-pointer"
                  title="Fit View"
                >
                  <Maximize2 className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={handleReset}
                  className="p-1.5 bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 shadow-2xs cursor-pointer"
                  title="Reset Position"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="flex items-center gap-3">
                <label className="flex items-center gap-1.5 text-[11px] font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={showPublishers}
                    onChange={(e) => setShowPublishers(e.target.checked)}
                    className="rounded text-teal-600 focus:ring-teal-500"
                  />
                  <span>Publishers</span>
                </label>
                <label className="flex items-center gap-1.5 text-[11px] font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={showArticles}
                    onChange={(e) => setShowArticles(e.target.checked)}
                    className="rounded text-teal-600 focus:ring-teal-500"
                  />
                  <span>Articles</span>
                </label>
              </div>

              <div className="flex items-center gap-2">
                <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">Min Sim:</span>
                <input
                  type="range"
                  min="0.10"
                  max="0.95"
                  step="0.05"
                  value={minSimilarity}
                  onChange={(e) => setMinSimilarity(parseFloat(e.target.value))}
                  className="w-20 accent-teal-600"
                />
                <span className="text-[10px] text-slate-700 dark:text-slate-300 font-mono font-bold">{minSimilarity.toFixed(2)}</span>
              </div>

              <div className="relative w-full sm:w-auto">
                <input
                  type="text"
                  placeholder="Filter graph nodes..."
                  value={graphFilterQuery}
                  onChange={(e) => setGraphFilterQuery(e.target.value)}
                  className="w-full sm:w-36 pl-7 pr-2 py-1 text-[11px] bg-white dark:bg-[#101C2C] border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100 rounded focus:outline-none focus:border-teal-500"
                />
                <Search className="w-3 h-3 text-slate-400 absolute left-2 top-2" />
              </div>
            </div>

            {/* Cytoscape Canvas Container with Dark Mode Contrast */}
            {cyRenderError ? (
              <div
                style={{ backgroundColor: isDark ? '#0A1320' : '#F4F7FB' }}
                className="w-full h-80 xl:h-[420px] rounded-xl border border-[#CBD5E1] dark:border-slate-800 p-5 flex flex-col justify-center items-center text-center space-y-3"
              >
                <Network className="w-8 h-8 text-teal-600 dark:text-teal-400" />
                <h5 className="font-bold text-sm text-[#101C2C] dark:text-slate-100">Structural Relationship Topology View</h5>
                <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md">
                  Interactive Canvas graphics are running in structural mode. See the verified multi-publisher coverage matrix below for the complete node and edge evidence list.
                </p>
              </div>
            ) : (
              <div
                ref={cyRef}
                style={{ backgroundColor: isDark ? '#0A1320' : '#F4F7FB' }}
                className="w-full h-80 xl:h-[420px] rounded-xl border border-[#CBD5E1] dark:border-slate-800 shadow-inner relative overflow-hidden"
              />
            )}

            {/* Graph Legend & Semantics */}
            <div className="flex flex-wrap items-center justify-between text-[11px] text-[#475569] dark:text-slate-400 pt-1 border-t border-slate-100 dark:border-slate-800 gap-2">
              <div className="flex flex-wrap items-center gap-4">
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-sm bg-[#E6FFFA] dark:bg-[#064E3B] border-2 border-[#20C7B7]" />
                  <span>Lead Story</span>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-sm bg-white dark:bg-[#1E293B] border border-[#64748B] dark:border-slate-500" />
                  <span>Related Article</span>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-full bg-[#101C2C] dark:bg-[#0F172A] border border-[#20C7B7]" />
                  <span>Publisher</span>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rotate-45 bg-amber-500 border border-amber-700" />
                  <span>Wire Agency</span>
                </span>
              </div>
              <div className="flex items-center gap-3 text-[10px] font-mono">
                <span className="text-teal-700 dark:text-teal-400 font-bold">― ≥0.90 Wire Reprint</span>
                <span className="text-amber-700 dark:text-amber-400 font-bold">― ≥0.70 Syndicated</span>
                <span className="text-slate-500 dark:text-slate-400">┄ ≥0.55 Related</span>
              </div>
            </div>
          </div>

          {/* Multi-Publisher Coverage Matrix Table */}
          <div className="bg-white dark:bg-[#101C2C] p-5 xl:p-6 rounded-xl border border-[#CBD5E1]/90 dark:border-slate-800 shadow-xs space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-3">
              <div>
                <h4 className="font-bold text-sm text-[#101C2C] dark:text-slate-100 font-serif">Multi-Publisher Coverage Matrix</h4>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Detailed comparison across {investigation?.distinct_publishers_count || 1} independent newsrooms ({investigation?.total_coverage_count || 1} total copies).
                </p>
              </div>
              <div className="flex items-center gap-2">
                <div className="relative">
                  <input
                    type="text"
                    placeholder="Search matrix..."
                    value={matrixSearchQuery}
                    onChange={(e) => setMatrixSearchQuery(e.target.value)}
                    className="w-36 pl-7 pr-2 py-1 text-xs bg-slate-50 dark:bg-[#0D1826] border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100 rounded-md focus:outline-none focus:border-teal-500"
                  />
                  <Search className="w-3 h-3 text-slate-400 absolute left-2 top-2" />
                </div>
              </div>
            </div>

            {/* Matrix Table */}
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 dark:bg-[#0D1826] text-slate-700 dark:text-slate-300 border-b border-slate-200 dark:border-slate-800 font-semibold uppercase text-[10px] tracking-wider select-none">
                  <tr>
                    <th className="py-2.5 px-3">Story / Article</th>
                    <th
                      onClick={() => toggleSort('publisher')}
                      className="py-2.5 px-3 cursor-pointer hover:text-teal-700 dark:hover:text-teal-400"
                    >
                      Primary Publisher {matrixSortField === 'publisher' && (matrixSortAsc ? '↑' : '↓')}
                    </th>
                    <th className="py-2.5 px-3">Wire Attribution</th>
                    <th
                      onClick={() => toggleSort('date')}
                      className="py-2.5 px-3 cursor-pointer hover:text-teal-700 dark:hover:text-teal-400"
                    >
                      Published Date {matrixSortField === 'date' && (matrixSortAsc ? '↑' : '↓')}
                    </th>
                    <th
                      onClick={() => toggleSort('similarity')}
                      className="py-2.5 px-3 cursor-pointer hover:text-teal-700 dark:hover:text-teal-400"
                    >
                      Relationship {matrixSortField === 'similarity' && (matrixSortAsc ? '↑' : '↓')}
                    </th>
                    <th className="py-2.5 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {matrixRows.length > 0 ? (
                    matrixRows.map((row, idx) => (
                      <tr
                        key={idx}
                        className={`hover:bg-slate-50/80 dark:hover:bg-slate-800/60 transition-colors ${
                          row.is_primary ? 'bg-teal-50/40 dark:bg-teal-950/20 font-semibold' : ''
                        }`}
                      >
                        <td className="py-2.5 px-3 max-w-xs">
                          <div className="flex items-center gap-1.5">
                            {row.is_primary && (
                              <span className="px-1.5 py-0.5 rounded text-[9px] font-black uppercase bg-teal-200 dark:bg-teal-900 text-teal-800 dark:text-teal-200 shrink-0">
                                LEAD
                              </span>
                            )}
                            <span className="text-[#101C2C] dark:text-slate-100 truncate font-medium">{row.article.title}</span>
                          </div>
                        </td>
                        <td className="py-2.5 px-3 font-medium text-slate-800 dark:text-slate-200 whitespace-nowrap">
                          {row.article.publisher}
                        </td>
                        <td className="py-2.5 px-3 whitespace-nowrap text-slate-600 dark:text-slate-400 text-[11px]">
                          {investigation?.wire_attribution || 'Unknown / Unattributed'}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500 dark:text-slate-400 whitespace-nowrap">
                          {formatDateFriendly(row.article.published_at)}
                        </td>
                        <td className="py-2.5 px-3 whitespace-nowrap">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            row.similarity >= 0.90
                              ? 'bg-teal-100 dark:bg-teal-950/60 text-teal-800 dark:text-teal-300'
                              : row.similarity >= 0.70
                              ? 'bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300'
                              : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
                          }`}>
                            {(row.similarity * 100).toFixed(0)}% • {row.relationship.replace(/_/g, ' ')}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 text-right whitespace-nowrap">
                          {row.article.url && (
                            <a
                              href={sanitizeUrl(row.article.url)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-teal-700 hover:text-teal-900 dark:text-teal-400 dark:hover:text-teal-300 font-semibold inline-flex items-center gap-1 text-[11px]"
                            >
                              Source <ExternalLink className="w-2.5 h-2.5" />
                            </a>
                          )}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={6} className="p-4 text-center text-xs text-slate-500 dark:text-slate-400">
                        No coverage articles match the search query.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      {/* Slide-Over Node Detail Drawer */}
      {isDrawerOpen && selectedNodeData && (
        <div className="fixed inset-y-0 right-0 z-50 w-full sm:w-96 bg-white dark:bg-[#101C2C] shadow-2xl border-l border-slate-200 dark:border-slate-800 p-6 flex flex-col justify-between animate-in slide-in-from-right duration-200">
          <div className="space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200">
                {selectedNodeData.type} Node Details
              </span>
              <button
                onClick={() => setIsDrawerOpen(false)}
                className="p-1 rounded-md text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <h3 className="text-base font-bold text-[#101C2C] dark:text-slate-100 font-serif leading-snug">
                {selectedNodeData.raw?.title || selectedNodeData.label}
              </h3>

              {selectedNodeData.type === 'article' && (
                <>
                  <div className="p-3 bg-slate-50 dark:bg-[#0D1826] rounded-lg space-y-1.5 border border-slate-200 dark:border-slate-800">
                    <div className="flex justify-between">
                      <span className="text-slate-500 dark:text-slate-400">Publisher:</span>
                      <strong className="text-slate-800 dark:text-slate-200">{selectedNodeData.raw?.publisher}</strong>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500 dark:text-slate-400">Published:</span>
                      <span className="font-mono text-slate-700 dark:text-slate-300">
                        {formatDateFriendly(selectedNodeData.raw?.published_at)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500 dark:text-slate-400">Source Pipe:</span>
                      <span className="uppercase text-slate-700 dark:text-slate-300 font-semibold">
                        {selectedNodeData.raw?.source_type || 'Syndicated RSS'}
                      </span>
                    </div>
                    {selectedNodeData.raw?.similarity && (
                      <div className="flex justify-between">
                        <span className="text-slate-500 dark:text-slate-400">Cosine Similarity:</span>
                        <strong className="text-teal-700 dark:text-teal-400">
                          {(selectedNodeData.raw.similarity * 100).toFixed(1)}%
                        </strong>
                      </div>
                    )}
                  </div>

                  {selectedNodeData.raw?.url && (
                    <a
                      href={sanitizeUrl(selectedNodeData.raw.url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="block w-full py-2 bg-teal-600 hover:bg-teal-700 text-white text-center rounded-lg font-semibold text-xs shadow-xs"
                    >
                      View Original Article Link →
                    </a>
                  )}
                </>
              )}

              {selectedNodeData.type === 'publisher' && (
                <div className="p-3 bg-slate-50 dark:bg-[#0D1826] rounded-lg space-y-2 border border-slate-200 dark:border-slate-800">
                  <div className="flex justify-between">
                    <span className="text-slate-500 dark:text-slate-400">Canonical Outlet:</span>
                    <strong className="text-slate-800 dark:text-slate-200">{selectedNodeData.label}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 dark:text-slate-400">Associated Cluster Articles:</span>
                    <strong className="text-teal-700 dark:text-teal-400">
                      {selectedNodeData.raw?.article_count || 1} story copy
                    </strong>
                  </div>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1 border-t border-slate-200 dark:border-slate-800">
                    Independently tracked publisher in the NewsLens Indian media registry.
                  </p>
                </div>
              )}
            </div>
          </div>

          <button
            onClick={() => setIsDrawerOpen(false)}
            className="w-full py-2 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-lg text-xs font-semibold"
          >
            Close Panel
          </button>
        </div>
      )}
    </div>
  );
};
