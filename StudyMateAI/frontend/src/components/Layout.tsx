import React, { useState } from 'react';
import {
  LayoutDashboard,
  FilePlus2,
  BookOpen,
  FlaskConical,
  CheckSquare,
  Layers,
  BarChart3,
  Settings,
  LogOut,
  Menu,
  X,
  Sparkles,
  AlertTriangle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export type NavKey =
  | 'dashboard'
  | 'create'
  | 'packs'
  | 'pack_detail'
  | 'prompt_lab'
  | 'practice_mcqs'
  | 'flashcards'
  | 'analytics'
  | 'settings';

const NAV_ITEMS: { key: NavKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { key: 'create', label: 'Create Study Pack', icon: FilePlus2 },
  { key: 'packs', label: 'My Study Packs', icon: BookOpen },
  { key: 'prompt_lab', label: 'Prompt Lab', icon: FlaskConical },
  { key: 'practice_mcqs', label: 'Practice MCQs', icon: CheckSquare },
  { key: 'flashcards', label: 'Flashcards', icon: Layers },
  { key: 'analytics', label: 'Analytics', icon: BarChart3 },
  { key: 'settings', label: 'Settings', icon: Settings },
];

export function Layout({
  activeNav,
  onNavigate,
  children,
}: {
  activeNav: NavKey;
  onNavigate: (nav: NavKey) => void;
  children: React.ReactNode;
}) {
  const { user, aiStatus, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const effectiveActive = activeNav === 'pack_detail' ? 'packs' : activeNav;

  const SidebarContent = () => (
    <div className="flex h-full flex-col justify-between bg-white border-r border-slate-200/80 px-3 py-5">
      <div>
        <div className="flex items-center gap-2.5 px-3 mb-7">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-sm">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <div className="text-base font-bold tracking-tight text-slate-900">StudyMate AI</div>
            <div className="text-[11px] font-medium text-slate-500">Smart Study Studio</div>
          </div>
        </div>

        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = effectiveActive === item.key;
            return (
              <button
                key={item.key}
                onClick={() => {
                  onNavigate(item.key);
                  setMobileOpen(false);
                }}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-indigo-50 text-indigo-700'
                    : 'text-slate-600 hover:bg-slate-100/80 hover:text-slate-900'
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? 'text-indigo-600' : 'text-slate-400'}`} />
                {item.label}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 border-t border-slate-200/80 pt-4 px-1">
        <div className="rounded-xl bg-slate-50 p-3 border border-slate-200/70">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-700 truncate">{user?.name}</span>
            <span
              className={`h-2 w-2 rounded-full ${
                aiStatus?.configured ? 'bg-emerald-500' : 'bg-amber-500'
              }`}
              title={aiStatus?.message || 'AI Status'}
            />
          </div>
          <div className="text-xs text-slate-500 truncate mt-0.5">{user?.email}</div>
        </div>

        <button
          onClick={logout}
          className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-rose-50 hover:text-rose-700 transition-colors"
        >
          <LogOut className="h-4 w-4" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">
        <SidebarContent />
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/30 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
          <div className="relative z-50 w-64 h-full">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-lg p-1 text-slate-500 hover:bg-slate-100"
            >
              <X className="h-5 w-5" />
            </button>
            <SidebarContent />
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200/80 bg-white/90 backdrop-blur-md px-4 sm:px-8 py-3">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-lg p-2 text-slate-600 hover:bg-slate-100"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-sm font-medium text-slate-500 hidden sm:inline">
              {NAV_ITEMS.find((i) => i.key === effectiveActive)?.label || 'StudyMate AI'}
            </span>
          </div>

          <div className="flex items-center gap-3">
            {aiStatus && !aiStatus.configured ? (
              <button
                onClick={() => onNavigate('settings')}
                className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800 ring-1 ring-inset ring-amber-600/20 hover:bg-amber-100 transition-colors"
              >
                <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                API Key Not Set (Demo Mode Ready)
              </button>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                {aiStatus?.model || 'gemini-3.5-flash-lite'}
              </span>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
