import React from 'react';

interface KPIStatCardProps {
  label: string;
  value: string | number;
  subValue?: string;
  badge?: string;
  badgeColor?: string;
  accentGradient: string;
  description: string;
  statusText?: string;
  statusDotColor?: string;
  className?: string;
}

export const KPIStatCard: React.FC<KPIStatCardProps> = ({
  label,
  value,
  subValue,
  badge,
  badgeColor = 'bg-sky-50 dark:bg-sky-950/40 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800',
  accentGradient,
  description,
  statusText,
  statusDotColor = 'bg-emerald-500',
  className = '',
}) => {
  return (
    <div
      className={`bg-white dark:bg-[#101C2C] p-5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs hover:shadow-md transition-all relative overflow-hidden group ${className}`}
    >
      {/* Accent bar */}
      <div
        className={`absolute top-0 left-0 right-0 h-1.5 ${accentGradient} group-hover:h-2 transition-all`}
        aria-hidden="true"
      />

      <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 mb-2 font-medium">
        <span className="font-semibold tracking-wide uppercase text-[11px]">{label}</span>
        {badge && (
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${badgeColor}`}
          >
            {badge}
          </span>
        )}
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-3xl font-bold text-[#101C2C] dark:text-[#F7F9FC] tabular-nums font-serif">
          {typeof value === 'number' ? value.toLocaleString() : value}
        </span>
        {subValue && (
          <span className="text-xs text-slate-500 dark:text-slate-400">{subValue}</span>
        )}
        {statusText && (
          <span className="text-xs text-emerald-600 dark:text-emerald-400 font-bold flex items-center gap-1 ml-auto">
            <span className={`w-1.5 h-1.5 rounded-full ${statusDotColor} animate-pulse`} />
            {statusText}
          </span>
        )}
      </div>

      <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 leading-relaxed">
        {description}
      </p>
    </div>
  );
};
