import React, { useCallback, useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  RotateCw,
  Check,
  RefreshCw,
  Layers,
} from 'lucide-react';
import { api } from '../api/client';
import { useToast } from '../context/ToastContext';
import { EmptyState, SkeletonCard } from '../components/UI';
import type { FlashcardItem, StudyPackListItem } from '../types';

export function FlashcardsPage({ initialPackId }: { initialPackId?: number | null }) {
  const { showToast } = useToast();
  const [packs, setPacks] = useState<StudyPackListItem[]>([]);
  const [selectedPackId, setSelectedPackId] = useState<number | 'all'>(initialPackId || 'all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'new' | 'need_revision' | 'known'>('all');
  const [cards, setCards] = useState<FlashcardItem[]>([]);
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get<StudyPackListItem[]>('/api/study-packs').then(setPacks).catch(() => {});
  }, []);

  const loadCards = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (selectedPackId !== 'all') params.set('study_pack_id', String(selectedPackId));
      if (statusFilter !== 'all') params.set('status_filter', statusFilter);
      const data = await api.get<FlashcardItem[]>(`/api/learning/flashcards?${params.toString()}`);
      setCards(data);
      setIndex(0);
      setFlipped(false);
    } catch {
      showToast('Could not load flashcards.', 'error');
    } finally {
      setLoading(false);
    }
  }, [selectedPackId, statusFilter, showToast]);

  useEffect(() => {
    loadCards();
  }, [loadCards]);

  const current = cards[index];

  const markStatus = async (status: 'known' | 'need_revision') => {
    if (!current) return;
    try {
      const updated = await api.patch<FlashcardItem>(`/api/learning/flashcards/${current.id}`, { status });
      setCards((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      showToast(status === 'known' ? 'Marked as Known' : 'Marked for Revision', 'success');
      if (index + 1 < cards.length) {
        setIndex((i) => i + 1);
        setFlipped(false);
      }
    } catch (err: any) {
      showToast(err?.message || 'Could not update card.', 'error');
    }
  };

  const knownCount = cards.filter((c) => c.status === 'known').length;
  const revCount = cards.filter((c) => c.status === 'need_revision').length;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Flashcards Revision</h1>
          <p className="mt-1 text-sm text-slate-500">
            Click any card to flip between prompt and answer, and track your mastery progress.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedPackId}
            onChange={(e) => setSelectedPackId(e.target.value === 'all' ? 'all' : Number(e.target.value))}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
          >
            <option value="all">All Study Packs</option>
            {packs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as any)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
          >
            <option value="all">All Statuses</option>
            <option value="new">New</option>
            <option value="need_revision">Need Revision</option>
            <option value="known">Known</option>
          </select>
        </div>
      </div>

      {/* Progress Strip */}
      <div className="rounded-xl bg-white p-4 border border-slate-200/80 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4 text-xs font-semibold">
          <span className="text-slate-700">Total: {cards.length}</span>
          <span className="text-emerald-700">Known: {knownCount}</span>
          <span className="text-amber-700">Need Revision: {revCount}</span>
        </div>
        {cards.length > 0 && (
          <div className="w-48 h-2 rounded-full bg-slate-100 overflow-hidden">
            <div
              className="h-full bg-emerald-500 transition-all"
              style={{ width: `${(knownCount / cards.length) * 100}%` }}
            />
          </div>
        )}
      </div>

      {loading ? (
        <SkeletonCard className="h-72" />
      ) : cards.length === 0 ? (
        <EmptyState
          icon={Layers}
          title="No flashcards found"
          description="Generate a study pack or change your status filter to review flashcards."
        />
      ) : (
        <div className="max-w-2xl mx-auto space-y-5">
          {/* Flip Card */}
          <div
            onClick={() => setFlipped((f) => !f)}
            className="cursor-pointer perspective-1000 h-72 w-full select-none"
          >
            <div
              className={`relative h-full w-full transition-transform duration-500 transform-style-3d ${
                flipped ? 'rotate-y-180' : ''
              }`}
            >
              {/* Front */}
              <div className="absolute inset-0 backface-hidden rounded-2xl bg-white border border-slate-200 shadow-sm p-8 flex flex-col justify-between">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold uppercase tracking-wider text-indigo-600">
                    Front &bull; Card {index + 1} / {cards.length}
                  </span>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-slate-600 capitalize">
                    {current.status.replace('_', ' ')}
                  </span>
                </div>
                <div className="text-center text-lg sm:text-xl font-semibold text-slate-900 leading-snug">
                  {current.front}
                </div>
                <div className="flex items-center justify-center gap-1.5 text-xs text-slate-400">
                  <RotateCw className="h-3.5 w-3.5" /> Click card to reveal answer
                </div>
              </div>

              {/* Back */}
              <div className="absolute inset-0 backface-hidden rotate-y-180 rounded-2xl bg-gradient-to-br from-indigo-50 to-violet-50 border border-indigo-200 shadow-sm p-8 flex flex-col justify-between">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold uppercase tracking-wider text-violet-700">Answer / Definition</span>
                  {current.topic && <span className="text-slate-500">{current.topic}</span>}
                </div>
                <div className="text-center text-base sm:text-lg font-medium text-slate-800 leading-relaxed">
                  {current.back}
                </div>
                <div className="flex items-center justify-center gap-1.5 text-xs text-indigo-500">
                  <RotateCw className="h-3.5 w-3.5" /> Click to flip back
                </div>
              </div>
            </div>
          </div>

          {/* Controls */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  setIndex((i) => Math.max(0, i - 1));
                  setFlipped(false);
                }}
                disabled={index === 0}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <ChevronLeft className="h-4 w-4" /> Previous
              </button>
              <button
                onClick={() => {
                  setIndex((i) => Math.min(cards.length - 1, i + 1));
                  setFlipped(false);
                }}
                disabled={index >= cards.length - 1}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                Next <ChevronRight className="h-4 w-4" />
              </button>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => markStatus('need_revision')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-amber-50 border border-amber-200 px-4 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Need Revision
              </button>
              <button
                onClick={() => markStatus('known')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                <Check className="h-3.5 w-3.5" /> Mark Known
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
