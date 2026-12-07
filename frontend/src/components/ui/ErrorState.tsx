import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface ErrorStateProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
  className?: string;
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = 'Intelligence Service Connection Disrupted',
  message = 'Unable to synchronize with the backend service. Please check network connectivity or refresh.',
  onRetry,
  className = '',
}) => {
  return (
    <div
      role="alert"
      className={`p-6 bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/60 rounded-xl text-red-800 dark:text-red-300 space-y-3 ${className}`}
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="w-5 h-5 text-red-600 dark:text-red-400 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <h3 className="font-bold text-sm tracking-tight">{title}</h3>
          <p className="text-xs text-red-700 dark:text-red-400 leading-relaxed max-w-2xl">{message}</p>
        </div>
      </div>
      {onRetry && (
        <div className="pt-1">
          <button
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Retry Connection
          </button>
        </div>
      )}
    </div>
  );
};
