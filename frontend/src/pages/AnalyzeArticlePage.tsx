import React, { useState, useEffect, useRef } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { newsApi } from '../services/api';
import { useSearchParams, Link } from 'react-router-dom';
import {
  AlertTriangle,
  Cpu,
  Layers,
  CheckCircle2,
  ExternalLink,
  RotateCw,
  Check,
} from 'lucide-react';
import type { AnalysisResponse, InfluentialToken } from '../types/api';
import { PageHeader } from '../components/ui/PageHeader';
import { sanitizeUrl } from '../utils/security';

const SAMPLE_CLAIM =
  'URGENT: Ministry of Railways has announced an immediate 15% increase across all passenger and express train fares effective from the first of next month. Circular claims passenger concessions will also be suspended indefinitely due to operational budget adjustments. Check full revised timetable and fare list immediately before bookings close.';

const MAX_CHAR_LIMIT = 4000;

export const AnalyzeArticlePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialText = searchParams.get('text') || '';
  const [textInput, setTextInput] = useState(initialText);

  const autoScreenedTextRef = useRef<string | null>(null);

  const { data: health } = useQuery({
    queryKey: ['health-ready'],
    queryFn: () => newsApi.getHealth(),
  });

  const analysisMutation = useMutation({
    mutationFn: (text: string) => newsApi.analyzeArticle({ text }),
  });

  useEffect(() => {
    if (initialText && autoScreenedTextRef.current !== initialText) {
      autoScreenedTextRef.current = initialText;
      analysisMutation.mutate(initialText);
    }
  }, [initialText, analysisMutation]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (textInput.trim() && textInput.length <= MAX_CHAR_LIMIT) {
      analysisMutation.mutate(textInput.trim());
    }
  };

  const result: AnalysisResponse | undefined = analysisMutation.data;
  const precomputedGaugeWidth = Math.min(Math.max((result?.screening?.score ?? 0.5) * 100, 5), 100);

  // Honest input validation state
  const charCount = textInput.length;
  const wordCount = textInput.trim() ? textInput.trim().split(/\s+/).length : 0;
  const isTooLong = charCount > MAX_CHAR_LIMIT;

  let inputStatus: { label: string; tone: string } = {
    label: 'Awaiting input',
    tone: 'text-slate-400',
  };
  if (analysisMutation.isPending) {
    inputStatus = { label: 'Analysis running…', tone: 'text-teal-600 font-semibold animate-pulse' };
  } else if (result) {
    inputStatus = { label: 'Analysis completed', tone: 'text-emerald-600 font-semibold' };
  } else if (isTooLong) {
    inputStatus = { label: 'Character limit exceeded', tone: 'text-red-600 font-semibold' };
  } else if (charCount > 0) {
    inputStatus = { label: 'Input validated', tone: 'text-teal-600 font-semibold' };
  }

  // Determine honest evidence conclusion
  const hasFactChecks = result?.fact_check_matches && result.fact_check_matches.length > 0;
  const hasRelated = result?.related_coverage && result.related_coverage.length > 0;

  let conclusionState = {
    title: 'Awaiting Examination',
    description: 'Submit news claim or article content above to generate evidence evaluation.',
    badge: 'Pending',
    tone: 'bg-slate-100 text-slate-700 border-slate-200',
  };

  if (result) {
    if (hasFactChecks) {
      conclusionState = {
        title: 'Accredited Fact-Check Records Identified',
        description:
          'Relevant prior verification found in indexed ClaimReview registry. Compare findings with primary citations.',
        badge: 'Corroborating Registers Found',
        tone: 'bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-200 border-amber-200 dark:border-amber-800',
      };
    } else if (hasRelated) {
      conclusionState = {
        title: 'Multi-Publisher Coverage Detected (No Direct Fact-Check)',
        description:
          'Related coverage discovered across monitored Indian newsrooms. Check syndication vs independent reporting indicators.',
        badge: 'Reporting Patterns Found',
        tone: 'bg-sky-50 dark:bg-sky-950/40 text-sky-800 dark:text-sky-200 border-sky-200 dark:border-sky-800',
      };
    } else {
      conclusionState = {
        title: 'Insufficient External Corroboration',
        description:
          'No matching fact-checks or indexed articles found. Rely on primary document requests and direct institutional verification.',
        badge: 'Evidence Gaps Identified',
        tone: 'bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 border-slate-300 dark:border-slate-700',
      };
    }
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <PageHeader
        badgeText="DIAGNOSTIC WORKBENCH"
        badgeDotColor="bg-teal-500"
        title="Analyze Article"
        subtitle="Screen submitted news text and examine supporting evidence using forensic lexical calibration and indexed verification registers."
        actions={
          <div className="px-3.5 py-1.5 bg-slate-50 dark:bg-[#101C2C] border border-slate-200 dark:border-slate-800 rounded-lg text-xs font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-2 shadow-2xs">
            <span
              className={`w-2 h-2 rounded-full ${
                health?.ml_model === 'loaded' ? 'bg-emerald-500' : 'bg-amber-500'
              }`}
            />
            {health?.ml_model === 'loaded' ? 'ML Classifier Ready' : 'ML Model Loading / Offline'}
          </div>
        }
      />

      {/* Input Workbench Card */}
      <div className="bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="flex items-center justify-between">
            <label className="text-xs font-bold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
              <span>✍️</span> Paste headline or article content for screening
            </label>
            <span className="text-[11px] text-slate-400">Target Language: English (LIAR Benchmark Heuristic)</span>
          </div>

          <textarea
            rows={5}
            value={textInput}
            onChange={(e) => setTextInput(e.target.value)}
            placeholder="Paste news headline or claim body to evaluate framing, sensationalism tokens, and corroborating fact-checks..."
            className={`w-full p-4 text-xs bg-slate-50 dark:bg-[#0D1826] border rounded-lg focus:outline-none focus:border-teal-500 leading-relaxed font-sans transition-all text-slate-900 dark:text-slate-100 placeholder-slate-400 ${
              isTooLong ? 'border-red-400 focus:border-red-500' : 'border-slate-300 dark:border-slate-700'
            }`}
          />

          <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-4 text-slate-500 dark:text-slate-400">
              <span className={isTooLong ? 'text-red-600 font-bold' : ''}>
                {charCount} / {MAX_CHAR_LIMIT} characters (approx {wordCount} words)
              </span>
              <span className={`flex items-center gap-1 ${inputStatus.tone}`}>
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>{inputStatus.label}</span>
              </span>
            </div>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setTextInput(SAMPLE_CLAIM)}
                className="px-3 py-1.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 rounded-md font-semibold transition-colors cursor-pointer"
              >
                Load Example Claim
              </button>
              <button
                type="button"
                onClick={() => setTextInput('')}
                className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
              >
                Clear Input
              </button>
              <button
                type="submit"
                disabled={analysisMutation.isPending || !textInput.trim() || isTooLong}
                className="px-5 py-2 bg-gradient-to-r from-teal-600 to-emerald-600 hover:from-teal-500 hover:to-emerald-500 text-white rounded-lg font-semibold transition-all disabled:opacity-50 shadow-xs cursor-pointer"
              >
                {analysisMutation.isPending ? 'Screening...' : 'Screen Article Content'}
              </button>
            </div>
          </div>
        </form>

        {/* Evidence-First Directive Callout Banner */}
        <div className="p-3.5 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/60 rounded-xl text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="leading-relaxed">
            <strong>EVIDENCE-FIRST DIRECTIVE:</strong> This screening tool outputs a heuristic machine-learning signal based on statistical patterns from the US political LIAR benchmark. It is <strong>NOT</strong> a factual verification, truth determination, or debunking certification. Because of substantial domain shift when evaluating Indian reporting, predictions must always be corroborated with multi-publisher reporting and accredited fact-checks.
          </div>
        </div>
      </div>

      {/* Analysis Stages Tracker (Shown when running or completed) */}
      {(analysisMutation.isPending || result) && (
        <div className="p-4 bg-white dark:bg-[#101C2C] border border-slate-200 dark:border-slate-800 rounded-xl shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400 mb-2">
            <span>INVESTIGATION PIPELINE PROGRESS</span>
            <span>{analysisMutation.isPending ? 'In Progress' : 'Completed'}</span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
            {[
              { name: '1. Validation', done: true },
              { name: '2. Normalization', done: true },
              { name: '3. Fact-Check Match', done: Boolean(result) },
              { name: '4. ML Screening', done: Boolean(result) },
              { name: '5. Related Coverage', done: Boolean(result) },
            ].map((st, i) => (
              <div
                key={i}
                className={`p-2 rounded-lg border text-[11px] font-medium flex items-center gap-1.5 ${
                  st.done
                    ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                    : 'bg-slate-50 dark:bg-slate-800 text-slate-400 border-slate-200 dark:border-slate-700'
                }`}
              >
                {st.done ? (
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                ) : (
                  <RotateCw className="w-3.5 h-3.5 animate-spin text-slate-400 shrink-0" />
                )}
                <span className="truncate">{st.name}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Evidence Conclusion Banner (Honest synthesis, no fake true/false) */}
      {result && (
        <div className={`p-4 rounded-xl border ${conclusionState.tone} space-y-1 shadow-xs`}>
          <div className="flex items-center justify-between">
            <h4 className="font-bold text-sm">{conclusionState.title}</h4>
            <span className="text-[10px] px-2 py-0.5 rounded-full font-bold uppercase tracking-wider bg-white/70 dark:bg-black/30 border border-current">
              {conclusionState.badge}
            </span>
          </div>
          <p className="text-xs leading-relaxed opacity-90">{conclusionState.description}</p>
        </div>
      )}

      {/* Diagnostics Grid */}
      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 lg:gap-8">
          {/* Card 1: Model Screening Result */}
          <div className="bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4 hover:shadow-md transition-all">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Cpu className="w-5 h-5 text-teal-600 dark:text-teal-400" />
                <div>
                  <h3 className="font-bold text-base text-slate-900 dark:text-slate-100 font-serif">
                    Model Screening Result
                  </h3>
                  <p className="text-[10px] text-slate-400">
                    NewsLens Baseline TF-IDF + Logistic Classifier (LIAR Benchmark)
                  </p>
                </div>
              </div>
              <span className="text-[10px] px-2 py-0.5 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-bold rounded">
                Statistical Inference
              </span>
            </div>

            <div className="p-3 bg-slate-50 dark:bg-slate-900/60 rounded text-xs text-slate-600 dark:text-slate-400 leading-relaxed border border-slate-100 dark:border-slate-800">
              <strong>Evaluation Context:</strong> Statistical linguistic heuristic trained on the US political LIAR benchmark. Substantial domain shift applies when evaluated against Indian newsrooms. Always inspect corroborating coverage and accredited fact-checks.
            </div>

            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-600 dark:text-slate-400 font-medium">Predicted Categorical Class:</span>
              <span
                className={`px-2.5 py-1 rounded font-bold ${
                  result.screening.is_uncertain || result.screening.label.includes('Insufficient')
                    ? 'bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-200 border border-amber-300'
                    : result.screening.label.includes('Higher')
                    ? 'bg-sky-100 dark:bg-sky-950 text-sky-800 dark:text-sky-200 border border-sky-300'
                    : 'bg-rose-100 dark:bg-rose-950 text-rose-800 dark:text-rose-200 border border-rose-300'
                }`}
              >
                {result.screening.label}
              </span>
            </div>

            {/* Decision Value Meter */}
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs font-semibold">
                <span className="text-slate-800 dark:text-slate-200">Decision Value / Resemblance Score</span>
                <span className="text-teal-600 dark:text-teal-400 tabular-nums font-bold">
                  {result.screening.score !== undefined && result.screening.score !== null
                    ? `${result.screening.score.toFixed(2)} (${(result.screening.score * 100).toFixed(0)}%)`
                    : 'N/A'}
                  {result.screening.is_uncertain && (
                    <span className="ml-1.5 text-[10px] font-normal text-amber-600">(Uncertain / Narrow Margin)</span>
                  )}
                </span>
              </div>
              <div className="w-full h-3 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-teal-500 to-amber-500 transition-all duration-500"
                  style={{ width: `${precomputedGaugeWidth}%` }}
                />
              </div>
              <div className="flex justify-between text-[10px] text-slate-400 font-mono">
                <span>0.0 Baseline Clean</span>
                <span>Calibrated Decision Score</span>
                <span>1.0 High Veracity / Resemblance</span>
              </div>
            </div>

            {/* Influential Tokens */}
            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-800 dark:text-slate-200">Key Feature Contributions (TF-IDF × Coefficient):</span>
                <span className="text-[10px] text-slate-400">Per-Input Contribution Cᵢ</span>
              </div>
              <div className="flex flex-wrap gap-2">
                {result.screening.influential_tokens && result.screening.influential_tokens.length > 0 ? (
                  result.screening.influential_tokens.map((tok: InfluentialToken, i: number) => (
                    <span
                      key={i}
                      className="px-2.5 py-1 rounded bg-teal-50 dark:bg-teal-950/40 text-teal-800 dark:text-teal-300 border border-teal-200 dark:border-teal-800 text-xs font-mono font-medium"
                    >
                      {tok.token} <strong className="text-teal-900 dark:text-teal-200">{tok.weight}</strong>
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-slate-400">
                    No overlapping vocabulary features detected in trained model index.
                  </span>
                )}
              </div>
            </div>

            {result.screening.explanation && (
              <div className="p-2.5 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/60 rounded text-[11px] text-amber-900 dark:text-amber-200 leading-relaxed">
                <strong>Advisory Note:</strong> {result.screening.explanation}
              </div>
            )}
          </div>

          {/* Card 2: Related External Coverage */}
          <div className="bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4 hover:shadow-md transition-all">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Layers className="w-5 h-5 text-teal-600 dark:text-teal-400" />
                <h3 className="font-bold text-base text-slate-900 dark:text-slate-100 font-serif">
                  Related External Coverage
                </h3>
              </div>
              <span className="text-[10px] px-2.5 py-0.5 bg-teal-50 dark:bg-teal-950/40 text-teal-700 dark:text-teal-300 font-bold rounded-full">
                Multi-Publisher Coverage
              </span>
            </div>

            <p className="text-xs text-slate-500 dark:text-slate-400">
              Cross-referenced against recent reporting across Indian newsrooms and wire services (max 10).
            </p>

            <div className="space-y-3">
              {result.related_coverage && result.related_coverage.length > 0 ? (
                result.related_coverage.map((rel: any, idx: number) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 space-y-1.5 hover:border-slate-300 dark:hover:border-slate-700 transition-all"
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-bold text-slate-800 dark:text-slate-200">
                        {rel.publisher || 'Independent Publisher'}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`text-[10px] px-1.5 py-0.5 rounded font-semibold ${
                            rel.is_syndication
                              ? 'bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-200'
                              : 'bg-blue-50 dark:bg-blue-950 text-blue-700 dark:text-blue-300'
                          }`}
                        >
                          {rel.is_syndication ? 'Wire Syndication' : 'Independent Coverage'}
                        </span>
                        <span className="text-[10px] text-slate-400 font-mono">
                          Sim: {(rel.similarity * 100).toFixed(0)}%
                        </span>
                      </div>
                    </div>
                    <h4 className="text-xs font-semibold text-slate-900 dark:text-slate-100 line-clamp-1">
                      {rel.title}
                    </h4>
                    <div className="flex items-center justify-between text-[11px] pt-1 border-t border-slate-200 dark:border-slate-800">
                      <span className="text-slate-500 capitalize">
                        {rel.relationship ? rel.relationship.replace(/_/g, ' ') : 'similar coverage'}
                      </span>
                      {rel.url ? (
                        <a
                          href={sanitizeUrl(rel.url)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-teal-600 dark:text-teal-400 hover:underline flex items-center gap-1 font-medium"
                        >
                          View Article <ExternalLink className="w-3 h-3" />
                        </a>
                      ) : (
                        <span className="text-slate-400">Archived in index</span>
                      )}
                    </div>
                  </div>
                ))
              ) : (
                <div className="p-8 text-center text-xs text-slate-400">
                  No direct related articles indexed for this text segment.
                </div>
              )}
            </div>

            <Link
              to="/evidence"
              className="block w-full py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 text-center font-semibold text-xs rounded-lg transition-colors"
            >
              Compare All in Evidence & Coverage View →
            </Link>
          </div>

          {/* Card 3: Published Fact-Check Assessments */}
          <div className="bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4 hover:shadow-md transition-all">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="w-5 h-5 text-amber-500" />
                <h3 className="font-bold text-base text-slate-900 dark:text-slate-100 font-serif">
                  Published Fact-Check Assessments
                </h3>
              </div>
              <span className="text-[10px] px-2.5 py-0.5 bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 font-bold rounded-full">
                BM25Plus Match
              </span>
            </div>

            <div className="space-y-3">
              {result.fact_check_matches && result.fact_check_matches.length > 0 ? (
                result.fact_check_matches.map((fc: any, i: number) => (
                  <div
                    key={i}
                    className="p-4 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-lg space-y-2 hover:border-slate-300 dark:hover:border-slate-700 transition-all"
                  >
                    <div className="flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900 dark:text-slate-100">{fc.fact_checker}</span>
                        {fc.match_type === "exact" ? (
                          <span
                            title="Exact normalized claim text match with an investigated debunk. Not an automated verdict on the queried article."
                            className="text-[10px] px-2 py-0.5 bg-emerald-50 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300 font-bold rounded border border-emerald-200 dark:border-emerald-800 cursor-help"
                          >
                            Exact Claim Match
                          </span>
                        ) : (
                          <span
                            title="Query-relative lexical match with an investigated claim. Indicates topical or entity similarity, not claim identity."
                            className="text-[10px] px-2 py-0.5 bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300 font-bold rounded border border-amber-200 dark:border-amber-800 cursor-help"
                          >
                            Related Investigation
                          </span>
                        )}
                      </div>
                      <span className="px-2 py-0.5 rounded bg-rose-50 dark:bg-rose-950 text-rose-700 dark:text-rose-300 font-bold text-[10px] border border-rose-200 dark:border-rose-900">
                        {fc.verdict}
                      </span>
                    </div>

                    <h4 className="text-xs font-bold text-slate-800 dark:text-slate-200 leading-snug">{fc.claim}</h4>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400 leading-relaxed">{fc.explanation}</p>

                    <div className="flex items-center justify-between pt-1 border-t border-slate-200 dark:border-slate-800 text-[11px]">
                      <span className="text-slate-400 font-mono">Review Date: {fc.review_date}</span>
                      {fc.source_url && (
                        <a
                          href={sanitizeUrl(fc.source_url)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-teal-600 dark:text-teal-400 hover:underline flex items-center gap-1 font-medium"
                        >
                          Inspect Original Fact-Check <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>
                ))
              ) : (
                <div className="p-8 text-center text-xs text-slate-500 dark:text-slate-400 space-y-1">
                  <p className="font-medium">No matching claims in current fact-check database.</p>
                  <p className="text-[11px] text-slate-400">
                    A missing fact-check does not prove an article is accurate or inaccurate; it indicates this claim has not been investigated in the local repository. Absence of evidence is not evidence of absence.
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* Card 4: Evidence Checklist & Limitations */}
          <div className="bg-white dark:bg-[#101C2C] p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs space-y-4 hover:shadow-md transition-all">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <h3 className="font-bold text-base text-slate-900 dark:text-slate-100 font-serif">
                Evidence Checklist & Limitations
              </h3>
              <span className="text-[10px] text-slate-400 font-mono">Dynamic Verification Rubric</span>
            </div>

            <div className="space-y-3 text-xs">
              <div className="space-y-1.5">
                <span className="font-bold text-emerald-700 dark:text-emerald-400 flex items-center gap-1.5 uppercase text-[10px]">
                  <CheckCircle2 className="w-3.5 h-3.5" /> AVAILABLE EVIDENCE & CROSS-REFERENCES
                </span>
                <ul className="list-disc list-inside text-slate-600 dark:text-slate-400 space-y-1 pl-1 text-[11px]">
                  {(result.evidence_assessment?.available_evidence || [
                    'Automated cross-referencing executed against indexed Indian news archive.',
                  ]).map((item: string, i: number) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="space-y-1.5 pt-2 border-t border-slate-100 dark:border-slate-800">
                <span className="font-bold text-amber-700 dark:text-amber-400 flex items-center gap-1.5 uppercase text-[10px]">
                  <AlertTriangle className="w-3.5 h-3.5" /> MISSING EVIDENCE & DATA GAPS
                </span>
                <ul className="list-disc list-inside text-slate-600 dark:text-slate-400 space-y-1 pl-1 text-[11px]">
                  {(result.evidence_assessment?.missing_evidence || [
                    'Primary documentation (official gazette notification or signed release) is not linked.',
                  ]).map((item: string, i: number) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="p-3 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded text-[11px] text-slate-800 dark:text-slate-200 leading-relaxed mt-2">
                <strong>ANALYTICAL RECOMMENDATION:</strong>{' '}
                {result.evidence_assessment?.analytical_recommendations ||
                  'Human editorial review recommended. Cross-verify claim text directly against accredited press wire releases or official institutional statements before secondary citation.'}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
