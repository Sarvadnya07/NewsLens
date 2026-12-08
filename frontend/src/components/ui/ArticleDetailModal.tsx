import React, { useEffect } from 'react';
import { X, ExternalLink, Cpu, Layers, Building2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { Article } from '../../types/api';
import { sanitizeUrl } from '../../utils/security';

interface ArticleDetailModalProps {
  article: Article | null;
  isOpen: boolean;
  onClose: () => void;
}

export const ArticleDetailModal: React.FC<ArticleDetailModalProps> = ({
  article,
  isOpen,
  onClose,
}) => {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !article) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="article-detail-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-black/60 backdrop-blur-xs animate-in fade-in duration-200"
      onClick={onClose}
    >
      <div
        className="bg-white dark:bg-[#101C2C] w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl p-6 sm:p-7 space-y-5"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-slate-100 dark:border-slate-800 pb-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`px-2.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                  article.source_type.toLowerCase() === 'rss'
                    ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                    : article.source_type.toLowerCase() === 'newsdata'
                    ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800'
                    : 'bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800'
                }`}
              >
                {article.source_type}
              </span>
              <span className="text-xs font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1">
                <Building2 className="w-3.5 h-3.5 text-slate-400" />
                {article.publisher}
              </span>
              {article.country && (
                <span className="text-[10px] px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-mono">
                  {article.country}
                </span>
              )}
            </div>
            <h3
              id="article-detail-title"
              className="text-lg sm:text-xl font-bold font-serif text-[#101C2C] dark:text-[#F7F9FC] leading-snug pt-1"
            >
              {article.title}
            </h3>
          </div>

          <button
            onClick={onClose}
            aria-label="Close article details"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Article Image if available */}
        {article.image_url && (
          <div className="w-full h-56 sm:h-64 rounded-xl overflow-hidden bg-slate-100 dark:bg-slate-800">
            <img
              src={article.image_url}
              alt={article.title}
              className="w-full h-full object-cover"
              onError={(e) => {
                // hide on error
                (e.currentTarget as HTMLElement).style.display = 'none';
              }}
            />
          </div>
        )}

        {/* Summary */}
        <div className="space-y-2">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Article Summary & Excerpt
          </h4>
          <p className="text-xs sm:text-sm text-slate-700 dark:text-slate-300 leading-relaxed bg-slate-50 dark:bg-slate-900/50 p-4 rounded-xl border border-slate-100 dark:border-slate-800">
            {article.summary || 'No text summary extracted for this syndicated record.'}
          </p>
        </div>

        {/* Provenance Metadata */}
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs bg-slate-50 dark:bg-slate-900/50 p-3.5 rounded-xl border border-slate-100 dark:border-slate-800">
          <div>
            <span className="text-[10px] text-slate-400 block">Published Date</span>
            <span className="font-medium text-slate-800 dark:text-slate-200">
              {new Date(article.published_at).toLocaleString()}
            </span>
          </div>
          <div>
            <span className="text-[10px] text-slate-400 block">Ingested Timestamp</span>
            <span className="font-medium text-slate-800 dark:text-slate-200">
              {new Date(article.ingested_at).toLocaleString()}
            </span>
          </div>
          <div>
            <span className="text-[10px] text-slate-400 block">Record ID</span>
            <span className="font-mono text-[11px] text-slate-600 dark:text-slate-400 truncate block">
              {article.id}
            </span>
          </div>
          {article.discovery_profile && (
            <div>
              <span className="text-[10px] text-slate-400 block">Discovery Profile</span>
              <span className="font-medium text-slate-800 dark:text-slate-200">
                {article.discovery_profile}
              </span>
            </div>
          )}
          {article.language && (
            <div>
              <span className="text-[10px] text-slate-400 block">Language</span>
              <span className="font-medium text-slate-800 dark:text-slate-200 uppercase">
                {article.language}
              </span>
            </div>
          )}
        </div>

        {/* Action Buttons */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100 dark:border-slate-800">
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={`/analyze?text=${encodeURIComponent(article.title)}`}
              onClick={onClose}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-gradient-to-r from-teal-600 to-emerald-600 hover:from-teal-500 hover:to-emerald-500 text-white rounded-lg text-xs font-semibold shadow-xs transition-all"
            >
              <Cpu className="w-3.5 h-3.5" />
              Analyze in Model
            </Link>

            <Link
              to={`/evidence?article_id=${article.id}`}
              onClick={onClose}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 rounded-lg text-xs font-semibold transition-colors"
            >
              <Layers className="w-3.5 h-3.5" />
              Trace Provenance
            </Link>
          </div>

          <a
            href={sanitizeUrl(article.url)}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-600 dark:text-teal-400 hover:underline"
          >
            Visit Original Source <ExternalLink className="w-3.5 h-3.5" />
          </a>
        </div>
      </div>
    </div>
  );
};
