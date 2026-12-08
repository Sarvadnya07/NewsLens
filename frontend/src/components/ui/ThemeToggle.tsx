import React from 'react';
import { Sun, Moon } from 'lucide-react';
import { useTheme } from '../../context';

interface ThemeToggleProps {
  className?: string;
}

export const ThemeToggle: React.FC<ThemeToggleProps> = ({ className = '' }) => {
  const { isDark, toggleTheme } = useTheme();

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
      title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      className={`group relative inline-flex items-center gap-2 px-3 py-1.5 rounded-full border text-xs font-semibold transition-all duration-200 cursor-pointer shadow-xs select-none ${
        isDark
          ? 'bg-[#0E2034] hover:bg-[#132C48] text-amber-300 border-[#1E3A56] hover:border-amber-400/40 shadow-[0_0_12px_rgba(245,158,11,0.15)]'
          : 'bg-white hover:bg-slate-50 text-slate-700 border-slate-300 hover:border-slate-400 shadow-xs'
      } ${className}`}
    >
      <div className="relative w-4 h-4 flex items-center justify-center">
        {isDark ? (
          <Sun className="w-3.5 h-3.5 text-amber-300 transition-transform duration-300 group-hover:rotate-45" />
        ) : (
          <Moon className="w-3.5 h-3.5 text-slate-600 transition-transform duration-300 group-hover:-rotate-12" />
        )}
      </div>

      <span className="text-[11px] font-mono tracking-tight font-medium">
        {isDark ? 'Light' : 'Dark'}
      </span>

      {/* Mode Indicator Dot */}
      <span
        className={`w-1.5 h-1.5 rounded-full transition-colors ${
          isDark ? 'bg-amber-400 shadow-[0_0_6px_#F59E0B]' : 'bg-slate-400'
        }`}
      />
    </button>
  );
};
