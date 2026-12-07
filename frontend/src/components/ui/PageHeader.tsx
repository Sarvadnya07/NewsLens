import React from 'react';

interface PageHeaderProps {
  badgeText?: string;
  badgeDotColor?: string;
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
  className?: string;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  badgeText,
  badgeDotColor = 'bg-[#20C7B7]',
  title,
  subtitle,
  actions,
  className = '',
}) => {
  return (
    <div
      className={`flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-200 dark:border-slate-800 ${className}`}
    >
      <div className="space-y-1">
        {badgeText && (
          <div className="flex items-center gap-2 mb-1">
            <span className={`w-2 h-2 rounded-full ${badgeDotColor}`} aria-hidden="true" />
            <span className="text-[11px] font-bold tracking-wider text-slate-500 dark:text-slate-400 uppercase">
              {badgeText}
            </span>
          </div>
        )}
        <h2 className="text-2xl sm:text-3xl font-bold font-serif text-[#101C2C] dark:text-[#F7F9FC] tracking-tight">
          {title}
        </h2>
        <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 max-w-2xl leading-relaxed">
          {subtitle}
        </p>
      </div>

      {actions && <div className="flex items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
};
