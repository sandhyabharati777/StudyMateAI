import React from 'react';
import { LucideIcon } from 'lucide-react';

export function SkeletonCard({ className = '' }: { className?: string }) {
  return (
    <div className={`animate-pulse rounded-xl border border-slate-200 bg-white p-5 ${className}`}>
      <div className="h-4 w-1/3 rounded bg-slate-200 mb-3" />
      <div className="h-7 w-1/2 rounded bg-slate-200 mb-2" />
      <div className="h-3 w-2/3 rounded bg-slate-100" />
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white/70 px-6 py-14 text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
        <Icon className="h-6 w-6" />
      </div>
      <h3 className="text-base font-semibold text-slate-900">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm text-slate-500">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ModeBadge({ mode }: { mode: string }) {
  const isDemo = mode === 'demo';
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
        isDemo
          ? 'bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-600/20'
          : 'bg-indigo-50 text-indigo-700 ring-1 ring-inset ring-indigo-600/20'
      }`}
    >
      {isDemo ? 'Demo Mode' : 'Gemini AI'}
    </span>
  );
}

export function DifficultyBadge({ difficulty }: { difficulty: string }) {
  const styles: Record<string, string> = {
    Beginner: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
    Intermediate: 'bg-violet-50 text-violet-700 ring-violet-600/20',
    Advanced: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
        styles[difficulty] || 'bg-slate-100 text-slate-700 ring-slate-500/20'
      }`}
    >
      {difficulty}
    </span>
  );
}
