import React, { useState, useEffect, useRef } from 'react';
import { Search, Newspaper, ArrowRight, Loader2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { newsApi } from '../../services/api';
import type { Article } from '../../types/api';

interface GlobalSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const GlobalSearchModal: React.FC<GlobalSearchModalProps> = ({ isOpen, onClose }) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [results, setResults] = useState<Article[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  // Focus on open
  useEffect(() => {
    if (isOpen) {
      const timer = setTimeout(() => inputRef.current?.focus(), 50);
      return () => clearTimeout(timer);
    }
  }, [isOpen]);

  // Debounce input
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchTerm.trim());
    }, 280);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  // Query articles when debounced query changes
  useEffect(() => {
    let isCancelled = false;
    if (!debouncedQuery) {
      return;
    }

    // Set loading state and initiate request
    const fetchTimer = setTimeout(() => {
      setIsLoading(true);
      setError(null);

      newsApi
        .getArticles({ query: debouncedQuery, page_size: 7 })
        .then((data) => {
          if (!isCancelled) {
            setResults(data.items || []);
            setIsLoading(false);
            setSelectedIndex(0);
          }
        })
        .catch(() => {
          if (!isCancelled) {
            setError('Search query failed. Please verify connection.');
            setIsLoading(false);
          }
        });
    }, 0);

    return () => {
      isCancelled = true;
      clearTimeout(fetchTimer);
    };
  }, [debouncedQuery]);

  const displayedResults = debouncedQuery ? results : [];

  const handleClose = () => {
    setSearchTerm('');
    setDebouncedQuery('');
    setResults([]);
    setError(null);
    onClose();
  };

  // Keyboard navigation
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      handleClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (displayedResults.length > 0 ? (prev + 1) % displayedResults.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (displayedResults.length > 0 ? (prev - 1 + displayedResults.length) % displayedResults.length : 0));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (displayedResults[selectedIndex]) {
        handleSelectArticle(displayedResults[selectedIndex]);
      } else if (searchTerm.trim()) {
        navigate(`/news?q=${encodeURIComponent(searchTerm.trim())}`);
        handleClose();
      }
    }
  };

  const handleSelectArticle = (art: Article) => {
    navigate(`/evidence?article_id=${encodeURIComponent(art.id)}`);
    handleClose();
  };

  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Global news and evidence search"
      className="fixed inset-0 z-50 flex items-start justify-center pt-16 sm:pt-24 px-4 bg-black/60 backdrop-blur-xs animate-in fade-in duration-150"
      onClick={handleClose}
    >
      <div
        className="w-full max-w-2xl bg-white dark:bg-[#101C2C] rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden flex flex-col max-h-[80vh]"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        {/* Search input bar */}
        <div className="flex items-center px-4 py-3.5 border-b border-slate-200 dark:border-slate-800 gap-3">
          <Search className="w-5 h-5 text-slate-400 shrink-0" />
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded={displayedResults.length > 0}
            aria-controls="search-results-list"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search articles, headlines, topics, claims... (↑↓ to navigate, ↵ to select)"
            className="w-full bg-transparent text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none"
          />
          {isLoading && <Loader2 className="w-4 h-4 text-teal-500 animate-spin shrink-0" />}
          {searchTerm && !isLoading && (
            <button
              onClick={() => {
                setSearchTerm('');
                setDebouncedQuery('');
                setResults([]);
              }}
              className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 text-xs cursor-pointer"
            >
              Clear
            </button>
          )}
          <kbd className="hidden sm:inline-block px-2 py-0.5 text-[10px] font-mono bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 rounded border border-slate-200 dark:border-slate-700">
            ESC
          </kbd>
        </div>

        {/* Results area */}
        <div id="search-results-list" className="overflow-y-auto flex-1 p-2 space-y-1">
          {error && (
            <div className="p-4 text-center text-xs text-red-600 dark:text-red-400">
              {error}
            </div>
          )}

          {!isLoading && debouncedQuery && displayedResults.length === 0 && !error && (
            <div className="p-8 text-center space-y-2">
              <Newspaper className="w-8 h-8 text-slate-400 mx-auto" />
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                No articles matching "{debouncedQuery}"
              </p>
              <p className="text-xs text-slate-500">
                Try searching for broader terms like "ISRO", "Election", "Monsoon", or "Economy".
              </p>
              <div className="pt-2">
                <button
                  onClick={() => {
                    navigate(`/news?q=${encodeURIComponent(debouncedQuery)}`);
                    handleClose();
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-xs font-semibold rounded-lg text-slate-800 dark:text-slate-200 cursor-pointer"
                >
                  Search full archive in News Monitor <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}

          {!debouncedQuery && (
            <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400 space-y-3">
              <p className="font-medium">Quick Suggestions for Intelligence Search:</p>
              <div className="flex flex-wrap justify-center gap-2">
                {['Cyclone', 'Reserve Bank', 'ISRO', 'Supreme Court', 'Railways', 'Semiconductor'].map((tag) => (
                  <button
                    key={tag}
                    onClick={() => setSearchTerm(tag)}
                    className="px-2.5 py-1 bg-slate-100 dark:bg-slate-800/80 hover:bg-teal-50 dark:hover:bg-teal-950/40 hover:text-teal-700 dark:hover:text-teal-300 text-slate-700 dark:text-slate-300 rounded-md text-xs transition-colors cursor-pointer"
                  >
                    {tag}
                  </button>
                ))}
              </div>
            </div>
          )}

          {displayedResults.length > 0 && (
            <div className="space-y-1">
              <div className="px-3 py-1 text-[11px] font-bold text-slate-400 uppercase tracking-wider flex items-center justify-between">
                <span>Matching Archive Records ({displayedResults.length})</span>
                <span>Select to Examine</span>
              </div>
              {displayedResults.map((art, idx) => {
                const isSelected = idx === selectedIndex;
                return (
                  <div
                    key={art.id}
                    role="option"
                    aria-selected={isSelected}
                    onClick={() => handleSelectArticle(art)}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    className={`p-3 rounded-xl transition-all cursor-pointer flex items-center justify-between gap-3 ${
                      isSelected
                        ? 'bg-teal-50 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-800/60'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/40 border border-transparent'
                    }`}
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 text-xs">
                        <span
                          className={`text-[9px] px-1.5 py-0.5 rounded font-bold uppercase ${
                            art.source_type.toLowerCase() === 'rss'
                              ? 'bg-emerald-100 dark:bg-emerald-950 text-emerald-800 dark:text-emerald-300'
                              : 'bg-sky-100 dark:bg-sky-950 text-sky-800 dark:text-sky-300'
                          }`}
                        >
                          {art.source_type}
                        </span>
                        <span className="font-semibold text-slate-700 dark:text-slate-300 truncate">
                          {art.publisher}
                        </span>
                        <span className="text-[10px] text-slate-400">
                          {new Date(art.published_at).toLocaleDateString()}
                        </span>
                      </div>
                      <h4 className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                        {art.title}
                      </h4>
                      {art.matching_snippet && (
                        <p
                          className="text-[11px] text-slate-600 dark:text-slate-400 line-clamp-1 italic"
                          dangerouslySetInnerHTML={{ __html: art.matching_snippet }}
                        />
                      )}
                    </div>

                    <ArrowRight
                      className={`w-4 h-4 shrink-0 transition-transform ${
                        isSelected ? 'text-teal-600 dark:text-teal-400 translate-x-1' : 'text-slate-300'
                      }`}
                    />
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Footer shortcuts */}
        <div className="px-4 py-2.5 bg-slate-50 dark:bg-slate-900/60 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-[11px] text-slate-400">
          <div className="flex items-center gap-3">
            <span>
              <kbd className="font-mono bg-white dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700">↑↓</kbd> Navigate
            </span>
            <span>
              <kbd className="font-mono bg-white dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700">↵</kbd> Open
            </span>
            <span>
              <kbd className="font-mono bg-white dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700">esc</kbd> Dismiss
            </span>
          </div>
          <span className="text-teal-600 dark:text-teal-400 font-medium">NewsLens Global Search</span>
        </div>
      </div>
    </div>
  );
};
