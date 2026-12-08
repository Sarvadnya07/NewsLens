import React from 'react';
import type { LucideIcon } from 'lucide-react';
import { Search } from 'lucide-react';

interface EmptyStateProps {
  icon?: LucideIcon;
  title: string;
  description: string;
  action?: {
    label: string;
    onClick: () => void;
  };
  className?: string;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon: Icon = Search,
  title,
  description,
  action,
  className = '',
}) => {
  return (
    <div
      role="status"
      className={`p-10 sm:p-12 text-center bg-white dark:bg-[#101C2C] border border-slate-200 dark:border-slate-800 rounded-xl space-y-3.5 shadow-xs ${className}`}
    >
      <div className="w-12 h-12 rounded-full bg-slate-100 dark:bg-slate-800/80 flex items-center justify-center mx-auto text-slate-400 dark:text-slate-500">
        <Icon className="w-6 h-6" />
      </div>
      <div className="space-y-1 max-w-md mx-auto">
        <h3 className="font-serif font-bold text-base sm:text-lg text-slate-900 dark:text-slate-100">
          {title}
        </h3>
        <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
          {description}
        </p>
      </div>
      {action && (
        <div className="pt-2">
          <button
            onClick={action.onClick}
            className="px-4 py-2 bg-slate-900 dark:bg-slate-100 hover:bg-slate-800 dark:hover:bg-white text-white dark:text-slate-900 rounded-lg text-xs font-semibold transition-all shadow-xs cursor-pointer focus-visible:outline-2"
          >
            {action.label}
          </button>
        </div>
      )}
    </div>
  );
};
