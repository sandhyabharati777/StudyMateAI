import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  FileText,
  Layers,
  CheckCircle2,
  Plus,
  Clock,
  ArrowUpRight,
  Sparkles,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { EmptyState, ModeBadge, DifficultyBadge, SkeletonCard } from '../components/UI';
import type { DashboardData } from '../types';
import type { NavKey } from '../components/Layout';

export function DashboardPage({
  onNavigate,
  onOpenPack,
}: {
  onNavigate: (nav: NavKey) => void;
  onOpenPack: (packId: number) => void;
}) {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<DashboardData>('/api/study-packs/dashboard')
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
        <SkeletonCard className="h-72" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Welcome Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Welcome back, {user?.name?.split(' ')[0] || 'Student'}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Goal: <span className="font-medium text-slate-700">{user?.study_goal}</span>
          </p>
        </div>
        <button
          onClick={() => onNavigate('create')}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 transition-colors"
        >
          <Plus className="h-4 w-4" />
          New Study Pack
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl bg-white p-5 border border-slate-200/80 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-sm font-medium">
            <span>Study Packs Generated</span>
            <BookOpen className="h-4 w-4 text-indigo-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{data?.total_study_packs ?? 0}</div>
          <div className="mt-1 text-xs text-slate-500">Stored in your library</div>
        </div>

        <div className="rounded-xl bg-white p-5 border border-slate-200/80 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-sm font-medium">
            <span>Documents Uploaded</span>
            <FileText className="h-4 w-4 text-violet-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{data?.total_documents ?? 0}</div>
          <div className="mt-1 text-xs text-slate-500">PDF, PPTX, DOCX & TXT</div>
        </div>

        <div className="rounded-xl bg-white p-5 border border-slate-200/80 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-sm font-medium">
            <span>Flashcard Mastery</span>
            <Layers className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {data?.known_flashcards ?? 0} / {data?.total_flashcards ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data?.need_revision_flashcards ?? 0} marked for revision
          </div>
        </div>

        <div className="rounded-xl bg-white p-5 border border-slate-200/80 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-sm font-medium">
            <span>Avg. MCQ Score</span>
            <CheckCircle2 className="h-4 w-4 text-indigo-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {data?.total_quiz_attempts ? `${data.average_mcq_score}%` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Across {data?.total_quiz_attempts ?? 0} practice quizzes
          </div>
        </div>
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Study Activity Chart */}
        <div className="lg:col-span-2 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">7-Day Study Activity</h2>
              <p className="text-xs text-slate-500">Study packs created and MCQ quizzes completed</p>
            </div>
            <button
              onClick={() => onNavigate('analytics')}
              className="text-xs font-medium text-indigo-600 hover:text-indigo-700 inline-flex items-center gap-1"
            >
              Full Analytics <ArrowUpRight className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.activity_overview || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Bar dataKey="packs" name="Study Packs" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                <Bar dataKey="quizzes" name="MCQ Quizzes" fill="#8b5cf6" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Recent Revision Activity */}
        <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs flex flex-col">
          <h2 className="text-base font-semibold text-slate-900 mb-1">Recent Revision Activity</h2>
          <p className="text-xs text-slate-500 mb-4">Latest quizzes and flashcard reviews</p>
          {data?.recent_revision_activity && data.recent_revision_activity.length > 0 ? (
            <div className="space-y-3 flex-1">
              {data.recent_revision_activity.map((act, idx) => (
                <button
                  key={idx}
                  onClick={() => onOpenPack(act.study_pack_id)}
                  className="w-full text-left rounded-xl border border-slate-100 bg-slate-50/70 p-3 hover:bg-indigo-50/50 hover:border-indigo-200 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-800 truncate">{act.title}</span>
                    <Clock className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                  </div>
                  <p className="mt-1 text-xs text-slate-500 truncate">{act.detail}</p>
                </button>
              ))}
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center text-center py-8">
              <Sparkles className="h-8 w-8 text-slate-300 mb-2" />
              <p className="text-xs text-slate-500">
                Complete an MCQ practice quiz or review flashcards to see activity here.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Recent Study Packs */}
      <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-slate-900">Recent Study Materials</h2>
          <button
            onClick={() => onNavigate('packs')}
            className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
          >
            View All
          </button>
        </div>

        {data?.recent_packs && data.recent_packs.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {data.recent_packs.map((pack) => (
              <div
                key={pack.id}
                onClick={() => onOpenPack(pack.id)}
                className="cursor-pointer rounded-xl border border-slate-200/90 p-4 hover:border-indigo-300 hover:shadow-sm transition-all bg-slate-50/40"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold text-slate-900 text-sm line-clamp-1">{pack.title}</h3>
                  <ModeBadge mode={pack.generation_mode} />
                </div>
                <div className="mt-3 flex items-center gap-2 flex-wrap">
                  <DifficultyBadge difficulty={pack.difficulty} />
                  <span className="text-xs text-slate-500">{pack.mcq_count} MCQs</span>
                  <span className="text-xs text-slate-500">&bull; {pack.flashcard_count} Cards</span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState
            icon={BookOpen}
            title="No study packs yet"
            description="Upload your first lecture PDF, PowerPoint, Word document, or try one of our built-in academic samples."
            action={
              <button
                onClick={() => onNavigate('create')}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                <Plus className="h-4 w-4" /> Create Your First Study Pack
              </button>
            }
          />
        )}
      </div>
    </div>
  );
}
