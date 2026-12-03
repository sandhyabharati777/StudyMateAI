import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  Legend,
} from 'recharts';
import { BarChart3 } from 'lucide-react';
import { api } from '../api/client';
import { EmptyState, SkeletonCard } from '../components/UI';
import type { AnalyticsData } from '../types';

const COLORS = ['#10b981', '#f59e0b', '#94a3b8', '#4f46e5', '#8b5cf6'];

export function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<AnalyticsData>('/api/study-packs/analytics')
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <SkeletonCard className="h-72" />
        <SkeletonCard className="h-72" />
      </div>
    );
  }

  const hasData =
    (data?.pack_content_breakdown?.length || 0) > 0 || (data?.score_history?.length || 0) > 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Learning Analytics</h1>
        <p className="mt-1 text-sm text-slate-500">
          Real-time metrics computed from your saved study packs, MCQ quiz attempts, and flashcard
          revisions.
        </p>
      </div>

      {!hasData ? (
        <EmptyState
          icon={BarChart3}
          title="No analytics data yet"
          description="Create study packs, complete MCQ practice quizzes, and review flashcards to visualize your progress here."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* MCQ Score Trend */}
          <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
            <h2 className="text-base font-semibold text-slate-900 mb-1">MCQ Quiz Score Trend</h2>
            <p className="text-xs text-slate-500 mb-4">Percentage score across recent quiz attempts</p>
            <div className="h-64">
              {data?.score_history && data.score_history.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.score_history}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="attempt" tick={{ fontSize: 12, fill: '#64748b' }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: '#64748b' }} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="score"
                      name="Score (%)"
                      stroke="#4f46e5"
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: '#4f46e5' }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-xs text-slate-400">
                  Complete an MCQ practice quiz to view score trends.
                </div>
              )}
            </div>
          </div>

          {/* Flashcard Mastery */}
          <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
            <h2 className="text-base font-semibold text-slate-900 mb-1">Flashcard Mastery Breakdown</h2>
            <p className="text-xs text-slate-500 mb-4">Distribution across Known, Need Revision, and New cards</p>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data?.flashcard_mastery || []}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={82}
                    label
                  >
                    {(data?.flashcard_mastery || []).map((_, idx) => (
                      <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Study Pack Content Breakdown */}
          <div className="lg:col-span-2 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
            <h2 className="text-base font-semibold text-slate-900 mb-1">Study Pack Content Volume</h2>
            <p className="text-xs text-slate-500 mb-4">Questions and flashcards generated per study pack</p>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.pack_content_breakdown || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="title" tick={{ fontSize: 11, fill: '#64748b' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#64748b' }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="mcqs" name="MCQs" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="short_long" name="Short & Long Qs" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="flashcards" name="Flashcards" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
