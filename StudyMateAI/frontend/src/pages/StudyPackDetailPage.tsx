import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  Download,
  Search,
  CheckSquare,
  Layers,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  FileText,
} from 'lucide-react';
import { api } from '../api/client';
import { useToast } from '../context/ToastContext';
import { DifficultyBadge, ModeBadge, SkeletonCard } from '../components/UI';
import type { StudyPackDetail } from '../types';

const SECTIONS = [
  { id: 'summary', label: '1. Executive Summary' },
  { id: 'notes', label: '2. Topic-wise Notes' },
  { id: 'keypoints', label: '3. Key Points' },
  { id: 'terms', label: '4. Key Terms' },
  { id: 'mcqs', label: '5. MCQs' },
  { id: 'short', label: '6. Short Answers' },
  { id: 'long', label: '7. Long Answers' },
  { id: 'flashcards', label: '8. Flashcards' },
  { id: 'exam', label: '9. Exam Questions' },
  { id: 'revision', label: '10. Revision Sheet' },
];

export function StudyPackDetailPage({
  packId,
  initialPack,
  onBack,
  onStartMCQ,
  onStartFlashcards,
}: {
  packId: number;
  initialPack?: StudyPackDetail | null;
  onBack: () => void;
  onStartMCQ: (packId: number) => void;
  onStartFlashcards: (packId: number) => void;
}) {
  const { showToast } = useToast();
  const [pack, setPack] = useState<StudyPackDetail | null>(initialPack && initialPack.id === packId ? initialPack : null);
  const [loading, setLoading] = useState(!pack);
  const [activeSection, setActiveSection] = useState('summary');
  const [keywordFilter, setKeywordFilter] = useState('');
  const [revealedAnswers, setRevealedAnswers] = useState<Record<number, boolean>>({});

  useEffect(() => {
    if (initialPack && initialPack.id === packId) {
      setPack(initialPack);
      setLoading(false);
      return;
    }
    setLoading(true);
    api
      .get<StudyPackDetail>(`/api/study-packs/${packId}`)
      .then(setPack)
      .catch((err) => showToast(err?.message || 'Could not load study pack.', 'error'))
      .finally(() => setLoading(false));
  }, [packId, initialPack, showToast]);

  const handleExport = async (kind: 'pdf' | 'docx' | 'flashcards.csv' | 'mcqs.csv') => {
    if (!pack) return;
    try {
      await api.downloadFile(`/api/exports/${pack.id}/${kind}`, `${pack.title}.${kind}`);
      showToast(`Exported ${kind.toUpperCase()}`, 'success');
    } catch (err: any) {
      showToast(err?.message || 'Export failed.', 'error');
    }
  };

  const q = keywordFilter.trim().toLowerCase();

  const filteredTerms = useMemo(() => {
    if (!pack) return [];
    if (!q) return pack.key_terms;
    return pack.key_terms.filter(
      (t) =>
        t.term.toLowerCase().includes(q) ||
        t.definition.toLowerCase().includes(q) ||
        (t.context || '').toLowerCase().includes(q)
    );
  }, [pack, q]);

  const filteredNotes = useMemo(() => {
    if (!pack) return [];
    if (!q) return pack.detailed_notes;
    return pack.detailed_notes.filter(
      (n) =>
        n.topic.toLowerCase().includes(q) ||
        n.summary.toLowerCase().includes(q) ||
        n.key_takeaways.some((k) => k.toLowerCase().includes(q))
    );
  }, [pack, q]);

  if (loading || !pack) {
    return (
      <div className="space-y-4">
        <SkeletonCard />
        <SkeletonCard className="h-64" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Bar */}
      <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div>
            <button
              onClick={onBack}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-indigo-600 mb-2"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to My Study Packs
            </button>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">{pack.title}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <ModeBadge mode={pack.generation_mode} />
              <DifficultyBadge difficulty={pack.difficulty} />
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                {pack.summary_length} Summary
              </span>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                {pack.language}
              </span>
              {pack.document_name && (
                <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                  <FileText className="h-3.5 w-3.5" /> {pack.document_name}
                </span>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => onStartMCQ(pack.id)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <CheckSquare className="h-4 w-4" /> Practice MCQs ({pack.mcqs.length})
            </button>
            <button
              onClick={() => onStartFlashcards(pack.id)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-violet-700"
            >
              <Layers className="h-4 w-4" /> Flashcards ({pack.flashcards.length})
            </button>
          </div>
        </div>

        {pack.source_grounded_warning && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 flex items-start gap-2.5">
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            <span>{pack.source_grounded_warning}</span>
          </div>
        )}

        {/* Export & Search Toolbar */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-slate-100">
          <div className="relative flex-1 max-w-sm">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={keywordFilter}
              onChange={(e) => setKeywordFilter(e.target.value)}
              placeholder="Search notes, key terms, or concepts..."
              className="w-full rounded-xl border border-slate-200 bg-slate-50 pl-9 pr-3 py-2 text-xs focus:bg-white focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => handleExport('pdf')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> PDF
            </button>
            <button
              onClick={() => handleExport('docx')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> DOCX
            </button>
            <button
              onClick={() => handleExport('flashcards.csv')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> Cards CSV
            </button>
            <button
              onClick={() => handleExport('mcqs.csv')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> MCQs CSV
            </button>
          </div>
        </div>
      </div>

      {/* Section Navigation + Content */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <aside className="lg:col-span-3">
          <div className="sticky top-20 rounded-2xl bg-white p-3 border border-slate-200/80 shadow-xs space-y-1">
            <div className="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Study Sections
            </div>
            {SECTIONS.map((sec) => (
              <button
                key={sec.id}
                onClick={() => setActiveSection(sec.id)}
                className={`w-full text-left rounded-lg px-3 py-2 text-xs font-medium transition-colors ${
                  activeSection === sec.id
                    ? 'bg-indigo-50 text-indigo-700 font-semibold'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {sec.label}
              </button>
            ))}
          </div>
        </aside>

        <section className="lg:col-span-9 space-y-6">
          {activeSection === 'summary' && (
            <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
              <h2 className="text-lg font-bold text-slate-900 mb-3">1. Executive Summary</h2>
              <p className="text-sm leading-relaxed text-slate-700 whitespace-pre-line">
                {pack.executive_summary}
              </p>
              {pack.token_usage && pack.token_usage.total_tokens > 0 && (
                <div className="mt-5 pt-4 border-t border-slate-100 text-xs text-slate-400">
                  Model: {pack.model_used} &bull; Tokens used: {pack.token_usage.total_tokens.toLocaleString()}
                </div>
              )}
            </div>
          )}

          {activeSection === 'notes' && (
            <div className="space-y-4">
              <h2 className="text-lg font-bold text-slate-900">2. Detailed Topic-wise Notes</h2>
              {filteredNotes.map((note, idx) => (
                <div key={idx} className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <h3 className="text-base font-semibold text-slate-900">{note.topic}</h3>
                    <span className="rounded-lg bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
                      {note.source_section}
                    </span>
                  </div>
                  <p className="text-sm text-slate-700 leading-relaxed">{note.summary}</p>
                  {note.key_takeaways && note.key_takeaways.length > 0 && (
                    <ul className="mt-3 space-y-1.5 border-t border-slate-100 pt-3">
                      {note.key_takeaways.map((tk, kIdx) => (
                        <li key={kIdx} className="text-xs text-slate-600 flex items-start gap-2">
                          <span className="text-indigo-500 mt-0.5">&bull;</span>
                          <span>{tk}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}

          {activeSection === 'keypoints' && (
            <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
              <h2 className="text-lg font-bold text-slate-900 mb-4">3. Important Key Points</h2>
              <ul className="space-y-2.5">
                {pack.key_points
                  .filter((p) => !q || p.toLowerCase().includes(q))
                  .map((pt, i) => (
                    <li key={i} className="flex items-start gap-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
                      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">
                        {i + 1}
                      </span>
                      <span>{pt}</span>
                    </li>
                  ))}
              </ul>
            </div>
          )}

          {activeSection === 'terms' && (
            <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
              <h2 className="text-lg font-bold text-slate-900 mb-4">4. Key Terms & Definitions</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {filteredTerms.map((t, idx) => (
                  <div key={idx} className="rounded-xl border border-slate-200 p-4 bg-slate-50/50">
                    <div className="text-sm font-bold text-indigo-700">{t.term}</div>
                    <p className="mt-1 text-xs text-slate-700 leading-relaxed">{t.definition}</p>
                    {t.context && <p className="mt-2 text-[11px] text-slate-400">Source: {t.context}</p>}
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeSection === 'mcqs' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-slate-900">5. Multiple Choice Questions</h2>
                <button
                  onClick={() => onStartMCQ(pack.id)}
                  className="rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  Open Interactive Quiz Mode
                </button>
              </div>
              {pack.mcqs.map((m, idx) => (
                <div key={m.id} className="rounded-2xl bg-white p-5 border border-slate-200/80 shadow-xs">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-900">
                      Q{idx + 1}. {m.question_text}
                    </p>
                    <DifficultyBadge difficulty={m.difficulty} />
                  </div>
                  <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {(m.options_json || []).map((opt, oi) => (
                      <div
                        key={oi}
                        className={`rounded-lg border px-3 py-2 text-xs ${
                          opt === m.correct_answer
                            ? 'border-emerald-300 bg-emerald-50 font-semibold text-emerald-900'
                            : 'border-slate-200 bg-slate-50 text-slate-700'
                        }`}
                      >
                        {String.fromCharCode(65 + oi)}. {opt}
                      </div>
                    ))}
                  </div>
                  <p className="mt-3 text-xs text-slate-600">
                    <span className="font-semibold">Explanation:</span> {m.explanation}
                  </p>
                </div>
              ))}
            </div>
          )}

          {(activeSection === 'short' || activeSection === 'long') && (
            <div className="space-y-4">
              <h2 className="text-lg font-bold text-slate-900">
                {activeSection === 'short' ? '6. Short Answer Questions' : '7. Long Answer Questions'}
              </h2>
              {(activeSection === 'short' ? pack.short_answers : pack.long_answers).map((item, idx) => {
                const open = !!revealedAnswers[item.id];
                return (
                  <div key={item.id} className="rounded-2xl bg-white p-5 border border-slate-200/80 shadow-xs">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-semibold text-slate-900">
                        Q{idx + 1}. {item.question_text}
                      </p>
                      <DifficultyBadge difficulty={item.difficulty} />
                    </div>
                    <button
                      onClick={() => setRevealedAnswers((p) => ({ ...p, [item.id]: !p[item.id] }))}
                      className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                      {open ? 'Hide Model Answer' : 'Show Model Answer'}
                    </button>
                    {open && (
                      <div className="mt-3 rounded-xl bg-slate-50 p-4 border border-slate-200/70 space-y-2">
                        <p className="text-sm text-slate-800 whitespace-pre-line">{item.correct_answer}</p>
                        <p className="text-xs text-slate-500">
                          <span className="font-semibold">Grading Note:</span> {item.explanation}
                        </p>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {activeSection === 'flashcards' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-slate-900">8. Flashcards</h2>
                <button
                  onClick={() => onStartFlashcards(pack.id)}
                  className="rounded-xl bg-violet-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-violet-700"
                >
                  Open Interactive Flashcard Deck
                </button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {pack.flashcards.map((fc, idx) => (
                  <div key={fc.id} className="rounded-xl bg-white p-4 border border-slate-200/80 shadow-xs">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-indigo-600 mb-1">
                      Card {idx + 1} {fc.topic ? `• ${fc.topic}` : ''}
                    </div>
                    <div className="text-sm font-semibold text-slate-900">{fc.front}</div>
                    <div className="mt-2 pt-2 border-t border-slate-100 text-xs text-slate-600">{fc.back}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeSection === 'exam' && (
            <div className="space-y-4">
              <h2 className="text-lg font-bold text-slate-900">9. Important Exam Questions</h2>
              {pack.exam_questions.map((eq, idx) => (
                <div key={idx} className="rounded-2xl bg-white p-5 border border-slate-200/80 shadow-xs">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-900">
                      {idx + 1}. {eq.question}
                    </p>
                    <span className="shrink-0 rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                      {eq.marks_weight}
                    </span>
                  </div>
                  <div className="mt-2 text-xs text-slate-500">Focus Area: {eq.focus_area}</div>
                  <div className="mt-3 rounded-xl bg-slate-50 p-3.5 text-xs text-slate-700 border border-slate-200/70">
                    <span className="font-semibold">Answer Outline:</span> {eq.answer_outline}
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeSection === 'revision' && (
            <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-5">
              <h2 className="text-lg font-bold text-slate-900">10. Last-Minute Revision Sheet</h2>
              {[
                { title: 'Core Concepts', items: pack.revision_sheet?.core_concepts || [] },
                { title: 'Formulas & Key Frameworks', items: pack.revision_sheet?.formulas_or_frameworks || [] },
                { title: 'Common Pitfalls to Avoid', items: pack.revision_sheet?.common_pitfalls || [] },
                { title: 'Quick Recall Checklist', items: pack.revision_sheet?.quick_checklist || [] },
              ].map((blk) => (
                <div key={blk.title} className="rounded-xl bg-slate-50 p-4 border border-slate-200/70">
                  <h3 className="text-sm font-semibold text-indigo-700 mb-2">{blk.title}</h3>
                  {blk.items.length > 0 ? (
                    <ul className="space-y-1.5">
                      {blk.items.map((it, idx) => (
                        <li key={idx} className="text-xs text-slate-700 flex items-start gap-2">
                          <span className="text-indigo-500">&bull;</span>
                          <span>{it}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-slate-400">None listed.</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
