import React, { useCallback, useEffect, useState } from 'react';
import {
  Search,
  BookOpen,
  Trash2,
  Pencil,
  Download,
  ExternalLink,
  Plus,
  Check,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { useToast } from '../context/ToastContext';
import { DifficultyBadge, EmptyState, ModeBadge, SkeletonCard } from '../components/UI';
import type { StudyPackListItem } from '../types';

export function MyStudyPacksPage({
  onOpenPack,
  onCreateNew,
}: {
  onOpenPack: (id: number) => void;
  onCreateNew: () => void;
}) {
  const { showToast } = useToast();
  const [packs, setPacks] = useState<StudyPackListItem[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState('');

  const loadPacks = useCallback(async (q = '') => {
    setLoading(true);
    try {
      const url = q.trim() ? `/api/study-packs?search=${encodeURIComponent(q.trim())}` : '/api/study-packs';
      const rows = await api.get<StudyPackListItem[]>(url);
      setPacks(rows);
    } catch (err: any) {
      showToast(err?.message || 'Could not load study packs.', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    const t = setTimeout(() => loadPacks(search), 200);
    return () => clearTimeout(t);
  }, [search, loadPacks]);

  const handleRename = async (id: number) => {
    if (editTitle.trim().length < 2) {
      showToast('Title must be at least 2 characters.', 'error');
      return;
    }
    try {
      await api.patch(`/api/study-packs/${id}`, { title: editTitle.trim() });
      setEditingId(null);
      showToast('Study pack renamed.', 'success');
      loadPacks(search);
    } catch (err: any) {
      showToast(err?.message || 'Rename failed.', 'error');
    }
  };

  const handleDelete = async (id: number, title: string) => {
    if (!window.confirm(`Delete "${title}"? This will remove all its questions and flashcards.`)) return;
    try {
      await api.del(`/api/study-packs/${id}`);
      showToast('Study pack deleted.', 'success');
      setPacks((prev) => prev.filter((p) => p.id !== id));
    } catch (err: any) {
      showToast(err?.message || 'Delete failed.', 'error');
    }
  };

  const handleExport = async (id: number, fmt: 'pdf' | 'docx') => {
    try {
      await api.downloadFile(`/api/exports/${id}/${fmt}`, `study_pack.${fmt}`);
      showToast(`Downloaded ${fmt.toUpperCase()} export.`, 'success');
    } catch (err: any) {
      showToast(err?.message || 'Download failed.', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">My Study Packs</h1>
          <p className="mt-1 text-sm text-slate-500">
            Search, open, rename, export, or continue revising your saved study packs.
          </p>
        </div>
        <button
          onClick={onCreateNew}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" /> Create Study Pack
        </button>
      </div>

      {/* Search Bar */}
      <div className="relative max-w-md">
        <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search study packs by title..."
          className="w-full rounded-xl border border-slate-300 bg-white pl-10 pr-4 py-2.5 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
        />
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
      ) : packs.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title={search ? 'No matching study packs' : 'No study packs saved yet'}
          description={
            search
              ? 'Try another search keyword or clear the search filter.'
              : 'Upload a lecture document to generate your first smart study pack.'
          }
          action={
            !search && (
              <button
                onClick={onCreateNew}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                <Plus className="h-4 w-4" /> Create Study Pack
              </button>
            )
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {packs.map((pack) => (
            <div
              key={pack.id}
              className="rounded-2xl bg-white p-5 border border-slate-200/80 shadow-xs flex flex-col justify-between hover:border-indigo-300 transition-all"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  {editingId === pack.id ? (
                    <div className="flex items-center gap-1.5 flex-1">
                      <input
                        type="text"
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        className="w-full rounded-lg border border-indigo-300 px-2.5 py-1 text-sm focus:outline-none"
                        autoFocus
                      />
                      <button
                        onClick={() => handleRename(pack.id)}
                        className="rounded-lg bg-emerald-50 p-1.5 text-emerald-700 hover:bg-emerald-100"
                      >
                        <Check className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => setEditingId(null)}
                        className="rounded-lg bg-slate-100 p-1.5 text-slate-600 hover:bg-slate-200"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  ) : (
                    <h3
                      onClick={() => onOpenPack(pack.id)}
                      className="cursor-pointer text-base font-semibold text-slate-900 hover:text-indigo-600 line-clamp-2"
                    >
                      {pack.title}
                    </h3>
                  )}
                  <ModeBadge mode={pack.generation_mode} />
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <DifficultyBadge difficulty={pack.difficulty} />
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                    {pack.language}
                  </span>
                  <span className="text-xs text-slate-500">
                    {pack.mcq_count} MCQs &bull; {pack.flashcard_count} Cards
                  </span>
                </div>
                <p className="mt-2 text-xs text-slate-400">
                  Created {new Date(pack.created_at).toLocaleDateString()}
                </p>
              </div>

              <div className="mt-5 pt-4 border-t border-slate-100 flex items-center justify-between gap-2">
                <button
                  onClick={() => onOpenPack(pack.id)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                >
                  <ExternalLink className="h-3.5 w-3.5" /> Open Study Mode
                </button>

                <div className="flex items-center gap-1">
                  <button
                    onClick={() => handleExport(pack.id, 'pdf')}
                    title="Download PDF"
                    className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                  >
                    <Download className="h-4 w-4" />
                  </button>
                  <button
                    onClick={() => {
                      setEditingId(pack.id);
                      setEditTitle(pack.title);
                    }}
                    title="Rename"
                    className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                  >
                    <Pencil className="h-4 w-4" />
                  </button>
                  <button
                    onClick={() => handleDelete(pack.id, pack.title)}
                    title="Delete"
                    className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
