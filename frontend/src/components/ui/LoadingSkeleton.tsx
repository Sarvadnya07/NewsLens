import React from 'react';

interface LoadingSkeletonProps {
  className?: string;
  count?: number;
}

export const LoadingSkeleton: React.FC<LoadingSkeletonProps> = ({ className = 'h-4 w-full', count = 1 }) => {
  return (
    <div className="space-y-2">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className={`bg-slate-200 dark:bg-slate-800 rounded animate-pulse ${className}`}
          aria-hidden="true"
        />
      ))}
    </div>
  );
};

export const CardSkeleton: React.FC<{ count?: number }> = ({ count = 3 }) => {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="bg-white dark:bg-[#101C2C] p-5 rounded-xl border border-slate-200 dark:border-slate-800 space-y-3 animate-pulse"
        >
          <div className="h-4 w-1/3 bg-slate-200 dark:bg-slate-800 rounded" />
          <div className="h-6 w-3/4 bg-slate-200 dark:bg-slate-800 rounded" />
          <div className="h-12 w-full bg-slate-100 dark:bg-slate-800/60 rounded" />
          <div className="h-3 w-1/2 bg-slate-200 dark:bg-slate-800 rounded pt-2" />
        </div>
      ))}
    </div>
  );
};
