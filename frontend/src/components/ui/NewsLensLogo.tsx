import React from 'react';

interface NewsLensLogoProps {
  size?: 'sm' | 'md' | 'lg' | 'xl';
  showText?: boolean;
  showTagline?: boolean;
  variant?: 'dark' | 'light';
  className?: string;
}

export const NewsLensLogo: React.FC<NewsLensLogoProps> = ({
  size = 'md',
  showText = true,
  showTagline = true,
  variant = 'dark',
  className = '',
}) => {
  const heights = {
    sm: { icon: 28, logo: 24, subClass: 'text-[9px]' },
    md: { icon: 38, logo: 32, subClass: 'text-[11px]' },
    lg: { icon: 48, logo: 40, subClass: 'text-xs' },
    xl: { icon: 58, logo: 48, subClass: 'text-sm' },
  }[size];

  const logoSrc = variant === 'dark' ? '/newslens-brand-logo-light.png' : '/newslens-brand-logo.png';
  const iconSrc = variant === 'dark' ? '/newslens-icon-light.png' : '/newslens-icon.png';

  if (!showText) {
    return (
      <div className={`inline-flex items-center select-none ${className}`}>
        <img
          src={iconSrc}
          alt="NewsLens Emblem"
          style={{ height: heights.icon, width: heights.icon }}
          className="object-contain transition-transform duration-300 hover:scale-105 drop-shadow-sm"
        />
      </div>
    );
  }

  return (
    <div className={`flex flex-col select-none ${className}`}>
      <div className="flex items-center gap-2">
        <img
          src={logoSrc}
          alt="NewsLens"
          style={{ height: heights.logo }}
          className="object-contain transition-transform duration-300 hover:brightness-105 drop-shadow-sm"
        />
        <span className="sr-only">NewsLens</span>
        <span className="px-2 py-0.5 rounded text-[10px] font-bold tracking-widest uppercase bg-gradient-to-r from-teal-500 to-emerald-600 text-white shadow-xs">
          India
        </span>
      </div>
      {showTagline && (
        <p className={`mt-1 font-sans font-medium tracking-tight ${variant === 'dark' ? 'text-slate-400' : 'text-slate-600'} ${heights.subClass}`}>
          See coverage. Examine evidence.
        </p>
      )}
    </div>
  );
};

export default NewsLensLogo;
