import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { newsApi } from '../services/api';
import type { PipelineStage, MetricEvaluation, SystemLimitation } from '../types/api';
import {
  AlertTriangle,
  Download,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import { PageHeader } from '../components/ui/PageHeader';
import { LoadingSkeleton } from '../components/ui/LoadingSkeleton';
import { ErrorState } from '../components/ui/ErrorState';

const PALETTE = ['#20C7B7', '#315FE8', '#D69E36', '#6E91B8', '#10B981'];

export const MethodologyPage: React.FC = () => {
  const { data: methodology, isLoading, error, refetch } = useQuery({
    queryKey: ['methodology'],
    queryFn: () => newsApi.getMethodology(),
  });

  if (isLoading) {
    return (
      <div className="space-y-6">
        <LoadingSkeleton count={3} className="h-24 rounded-xl" />
      </div>
    );
  }

  if (error || !methodology) {
    return (
      <ErrorState
        title="Failed to Load Methodology Data"
        message="Unable to retrieve institutional architecture specifications from the backend service."
        onRetry={() => refetch()}
      />
    );
  }

  // Normalize mixed percentage ("63.1%") and unit-interval ("0.626") scores onto [0, 1]
  const parseMetricUnit = (raw: string): number => {
    const trimmed = String(raw ?? '').trim();
    const parsed = parseFloat(trimmed);
    if (!Number.isFinite(parsed)) return 0;
    return trimmed.endsWith('%') ? parsed / 100 : parsed;
  };

  const metricsChartData = methodology.performance_metrics.map((pm) => ({
    name: pm.metric,
    'Model Score': Number(parseMetricUnit(pm.evaluation_score).toFixed(4)),
    'Random Baseline': Number(parseMetricUnit(pm.baseline_random).toFixed(4)),
  }));

  // Format dataset split for pie chart
  const corpusSegments = methodology.dataset_split.segments.map((seg, i) => ({
    name: seg.label,
    value: seg.count,
    percentage: seg.percentage,
    color: PALETTE[i % PALETTE.length],
  }));

  const handleExportWhitepaper = () => {
    const content = `# NewsLens India — Forensic Media Observatory
## Institutional Methodology & Scientific Architecture
Version: ${methodology.version} (${methodology.status})

### 1. Ingestion & Retrieval Pipeline
${methodology.pipeline_stages.map((st) => `- ${st.title}: ${st.description} (${st.details})`).join('\n')}

### 2. Empirical Model Evaluation
${methodology.performance_metrics.map((pm) => `- ${pm.metric}: Score ${pm.evaluation_score} vs Baseline ${pm.baseline_random} (${pm.validation_set_description})`).join('\n')}

### 3. Corpus Composition
Total Indexed Benchmark Samples: ${methodology.dataset_split.total_articles}
${methodology.dataset_split.segments.map((s) => `- ${s.label}: ${s.percentage}% (${s.count} samples)`).join('\n')}

### 4. System Limitations & Ethical Principles
${methodology.limitations.map((lim) => `#### ${lim.title}\n${lim.description}\nPolicy: ${lim.policy}`).join('\n\n')}
`;

    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `newslens-methodology-${methodology.version.replace(/\s+/g, '-').toLowerCase()}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <PageHeader
        badgeText={`INSTITUTIONAL BLUEPRINT • ${methodology.version}`}
        badgeDotColor="bg-teal-500"
        title="Methodology & Data Sources"
        subtitle="Technical architecture, probabilistic machine learning pipeline, curated dataset corpora, and empirical limitations governing the Indian Media Observatory screening framework."
        actions={
          <button
            onClick={handleExportWhitepaper}
            className="flex items-center gap-1.5 px-4 py-2 bg-slate-900 dark:bg-teal-600 hover:bg-slate-800 dark:hover:bg-teal-500 text-white rounded-lg text-xs font-semibold shadow-xs cursor-pointer transition-colors"
          >
            <Download className="w-3.5 h-3.5" /> Export Specifications
          </button>
        }
      />

      {/* 4-Stage Architecture Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-5">
        {methodology.pipeline_stages.map((stage: PipelineStage) => (
          <div
            key={stage.stage_id}
            className="bg-white dark:bg-[#101C2C] p-5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs flex flex-col justify-between space-y-3 hover:shadow-md hover:border-slate-300 dark:hover:border-slate-700 transition-all"
          >
            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="px-2.5 py-0.5 rounded-full bg-teal-50 dark:bg-teal-950/40 text-teal-700 dark:text-teal-300 text-[10px] font-bold border border-teal-200 dark:border-teal-800">
                  {stage.badge}
                </span>
                <span className="text-base">⚙️</span>
              </div>
              <h3 className="font-bold text-base text-slate-900 dark:text-slate-100 font-serif leading-snug">
                {stage.title}
              </h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed mt-2">
                {stage.description}
              </p>
            </div>
            <div className="pt-2.5 border-t border-slate-100 dark:border-slate-800 text-[11px] font-semibold text-teal-600 dark:text-teal-400">
              {stage.details}
            </div>
          </div>
        ))}
      </div>

      {/* Empirical Validation & Dataset Corpus Split */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-8">
        {/* Model Performance Comparison Bar Chart & Table */}
        <div className="xl:col-span-7 bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
            <div>
              <h3 className="font-bold text-base text-slate-900 dark:text-slate-100 font-serif">
                Model Performance & Calibration
              </h3>
              <p className="text-[11px] text-slate-400">
                Empirical held-out test metrics on the canonical US political LIAR benchmark
              </p>
            </div>
            <span className="px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 text-[10px] font-bold border border-emerald-200 dark:border-emerald-800">
              Validation v2.1
            </span>
          </div>

          {/* Recharts Bar Visualization */}
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={metricsChartData} margin={{ top: 10, right: 10, left: -20, bottom: 20 }}>
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} interval={0} angle={-15} textAnchor="end" />
                <YAxis tick={{ fontSize: 11, fill: '#64748B' }} domain={[0, 1]} />
                <Tooltip contentStyle={{ backgroundColor: '#101C2C', borderColor: '#1E2E42', color: '#F7F9FC', fontSize: 12, borderRadius: 8 }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="Model Score" fill="#20C7B7" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Random Baseline" fill="#64748B" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Performance Table */}
          <div className="overflow-x-auto pt-2">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-[10px] text-slate-500 uppercase tracking-wider">
                  <th className="pb-2 font-bold">METRIC</th>
                  <th className="pb-2 font-bold">EVALUATION SCORE</th>
                  <th className="pb-2 font-bold">BASELINE RANDOM</th>
                  <th className="pb-2 font-bold">VALIDATION SET DESCRIPTION</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {methodology.performance_metrics.map((pm: MetricEvaluation, idx: number) => (
                  <tr key={idx} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-2.5 font-bold text-slate-800 dark:text-slate-200">{pm.metric}</td>
                    <td className="py-2.5 font-bold text-teal-600 dark:text-teal-400 tabular-nums">
                      {pm.evaluation_score}
                    </td>
                    <td className="py-2.5 text-slate-400 tabular-nums">{pm.baseline_random}</td>
                    <td className="py-2.5 text-slate-600 dark:text-slate-400 text-[11px]">
                      {pm.validation_set_description}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="p-3 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded text-[11px] text-slate-600 dark:text-slate-400 leading-relaxed">
            <strong>ℹ️ Methodological Caveat:</strong> Evaluation figures represent experimental test-bench validation; live production metrics depend on real-world news drift, adversarial phrasing, and domain novelty.
          </div>
        </div>

        {/* Dataset Corpus Split with Recharts Pie */}
        <div className="xl:col-span-5 bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
            <h3 className="font-bold text-base text-slate-900 dark:text-slate-100 font-serif">
              Dataset Corpus Split
            </h3>
            <span className="text-[10px] text-slate-400 font-mono">Curated Benchmark</span>
          </div>

          <div className="h-52 w-full flex items-center justify-center">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={corpusSegments}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  outerRadius={75}
                  innerRadius={45}
                  paddingAngle={3}
                >
                  {corpusSegments.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: '#101C2C', borderColor: '#1E2E42', color: '#F7F9FC', fontSize: 12, borderRadius: 8 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>

          <div className="space-y-2 text-xs">
            {methodology.dataset_split.segments.map((seg: any, i: number) => (
              <div
                key={i}
                className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800"
              >
                <div className="flex items-center gap-2">
                  <span
                    className="w-2.5 h-2.5 rounded-full"
                    style={{ backgroundColor: PALETTE[i % PALETTE.length] }}
                  />
                  <span className="text-slate-800 dark:text-slate-200 font-medium">{seg.label}</span>
                </div>
                <div className="text-right">
                  <strong className="text-slate-900 dark:text-slate-100">{seg.percentage}%</strong>{' '}
                  <span className="text-slate-400">({seg.count.toLocaleString()} samples)</span>
                </div>
              </div>
            ))}
          </div>

          <div className="text-[11px] text-center text-slate-400 pt-2 border-t border-slate-100 dark:border-slate-800">
            Stratified sampling interval: {methodology.dataset_split.sampling_interval}
          </div>
        </div>
      </div>

      {/* Limitations & Ethical Principles */}
      <div className="bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
          <div>
            <h3 className="font-bold text-lg text-slate-900 dark:text-slate-100 font-serif">
              System Limitations & Ethical Principles
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Core scientific constraints governing safe deployment in investigative media workflows
            </p>
          </div>
          <span className="px-2.5 py-1 bg-teal-50 dark:bg-teal-950/40 text-teal-700 dark:text-teal-300 text-[10px] font-bold rounded border border-teal-200 dark:border-teal-800">
            Ethical AI Framework v1.0
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {methodology.limitations.map((lim: SystemLimitation) => (
            <div
              key={lim.id}
              className="p-5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 space-y-3 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center gap-2 mb-1.5">
                  <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
                  <h4 className="font-bold text-xs text-slate-900 dark:text-slate-100">{lim.title}</h4>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                  {lim.description}
                </p>
              </div>

              <div className="pt-2.5 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-[10px]">
                <span className="text-slate-400">Compliance Policy:</span>
                <span className="font-bold text-teal-600 dark:text-teal-400">{lim.policy}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
