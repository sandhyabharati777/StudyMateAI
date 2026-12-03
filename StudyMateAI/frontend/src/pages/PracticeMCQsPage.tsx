import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  XCircle,
  ArrowRight,
  RotateCcw,
  Trophy,
  CheckSquare,
  History,
} from 'lucide-react';
import { api } from '../api/client';
import { useToast } from '../context/ToastContext';
import { DifficultyBadge, EmptyState, SkeletonCard } from '../components/UI';
import type { PracticeAttempt, StudyPackDetail, StudyPackListItem } from '../types';

export function PracticeMCQsPage({ initialPackId }: { initialPackId?: number | null }) {
  const { showToast } = useToast();
  const [packs, setPacks] = useState<StudyPackListItem[]>([]);
  const [selectedPackId, setSelectedPackId] = useState<number | null>(initialPackId || null);
  const [pack, setPack] = useState<StudyPackDetail | null>(null);
  const [attempts, setAttempts] = useState<PracticeAttempt[]>([]);
  const [loading, setLoading] = useState(true);

  const [currentIdx, setCurrentIdx] = useState(0);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [submittedCurrent, setSubmittedCurrent] = useState(false);
  const [answersMap, setAnswersMap] = useState<Record<number, string>>({});
  const [quizResult, setQuizResult] = useState<PracticeAttempt | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<StudyPackListItem[]>('/api/study-packs'),
      api.get<PracticeAttempt[]>('/api/learning/mcq-attempts'),
    ])
      .then(([pList, attList]) => {
        setPacks(pList);
        setAttempts(attList);
        if (!selectedPackId && pList.length > 0) {
          setSelectedPackId(pList[0].id);
        }
      })
      .finally(() => setLoading(false));
  }, [selectedPackId]);

  useEffect(() => {
    if (!selectedPackId) return;
    api
      .get<StudyPackDetail>(`/api/study-packs/${selectedPackId}`)
      .then((detail) => {
        setPack(detail);
        setCurrentIdx(0);
        setSelectedOption(null);
        setSubmittedCurrent(false);
        setAnswersMap({});
        setQuizResult(null);
      })
      .catch(() => showToast('Could not load MCQs for selected study pack.', 'error'));
  }, [selectedPackId, showToast]);

  const mcqs = pack?.mcqs || [];
  const currentQ = mcqs[currentIdx];

  const handleSubmitQuestion = () => {
    if (!currentQ || !selectedOption) return;
    setAnswersMap((prev) => ({ ...prev, [currentQ.id]: selectedOption }));
    setSubmittedCurrent(true);
  };

  const handleNextOrFinish = async () => {
    if (!pack) return;
    if (currentIdx + 1 < mcqs.length) {
      setCurrentIdx((i) => i + 1);
      setSelectedOption(null);
      setSubmittedCurrent(false);
      return;
    }

    const payloadAnswers = mcqs.map((q) => ({
      question_id: q.id,
      selected_option: answersMap[q.id] || '',
    }));

    try {
      const saved = await api.post<PracticeAttempt>('/api/learning/mcq-attempts', {
        study_pack_id: pack.id,
        answers: payloadAnswers,
      });
      setQuizResult(saved);
      setAttempts((prev) => [saved, ...prev]);
      showToast(`Quiz saved! Score: ${saved.correct_count}/${saved.total_questions}`, 'success');
    } catch (err: any) {
      showToast(err?.message || 'Failed to save attempt.', 'error');
    }
  };

  const resetQuiz = () => {
    setCurrentIdx(0);
    setSelectedOption(null);
    setSubmittedCurrent(false);
    setAnswersMap({});
    setQuizResult(null);
  };

  if (loading) return <SkeletonCard className="h-72" />;

  if (packs.length === 0) {
    return (
      <EmptyState
        icon={CheckSquare}
        title="No Study Packs Available for Practice"
        description="Generate a study pack first to unlock interactive MCQ practice quizzes."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Practice MCQs</h1>
          <p className="mt-1 text-sm text-slate-500">
            Test your understanding one question at a time with instant explanations and tracked scores.
          </p>
        </div>

        <select
          value={selectedPackId || ''}
          onChange={(e) => setSelectedPackId(Number(e.target.value))}
          className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 max-w-xs"
        >
          {packs.map((p) => (
            <option key={p.id} value={p.id}>
              {p.title} ({p.mcq_count} MCQs)
            </option>
          ))}
        </select>
      </div>

      {quizResult ? (
        <div className="rounded-2xl bg-white p-8 border border-slate-200/80 shadow-xs text-center space-y-5">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
            <Trophy className="h-7 w-7" />
          </div>
          <div>
            <h2 className="text-2xl font-bold text-slate-900">
              Final Score: {quizResult.correct_count} / {quizResult.total_questions} ({quizResult.score_percentage}%)
            </h2>
            <p className="text-sm text-slate-500 mt-1">Attempt saved to your study analytics.</p>
          </div>

          <div className="text-left space-y-3 max-w-2xl mx-auto pt-4">
            {quizResult.answers_json.map((a, idx) => (
              <div
                key={idx}
                className={`rounded-xl border p-4 text-sm ${
                  a.is_correct ? 'border-emerald-200 bg-emerald-50/50' : 'border-rose-200 bg-rose-50/50'
                }`}
              >
                <div className="font-semibold text-slate-900">
                  {idx + 1}. {a.question_text}
                </div>
                <div className="mt-1 text-xs text-slate-700">
                  Your answer: <span className="font-semibold">{a.selected_option}</span> &bull; Correct:{' '}
                  <span className="font-semibold">{a.correct_answer}</span>
                </div>
                <div className="mt-1 text-xs text-slate-600">{a.explanation}</div>
              </div>
            ))}
          </div>

          <button
            onClick={resetQuiz}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            <RotateCcw className="h-4 w-4" /> Retake Quiz
          </button>
        </div>
      ) : currentQ ? (
        <div className="rounded-2xl bg-white p-6 sm:p-8 border border-slate-200/80 shadow-xs space-y-6 max-w-3xl">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              Question {currentIdx + 1} of {mcqs.length}
            </span>
            <DifficultyBadge difficulty={currentQ.difficulty} />
          </div>

          <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
            <div
              className="h-full bg-indigo-600 transition-all"
              style={{ width: `${((currentIdx + 1) / mcqs.length) * 100}%` }}
            />
          </div>

          <h2 className="text-lg font-semibold text-slate-900 leading-snug">{currentQ.question_text}</h2>

          <div className="space-y-2.5">
            {(currentQ.options_json || []).map((opt, idx) => {
              const isSelected = selectedOption === opt;
              const isCorrect = opt === currentQ.correct_answer;
              let cardStyle = 'border-slate-200 hover:border-indigo-300 bg-white';
              if (submittedCurrent) {
                if (isCorrect) cardStyle = 'border-emerald-400 bg-emerald-50 text-emerald-900';
                else if (isSelected) cardStyle = 'border-rose-400 bg-rose-50 text-rose-900';
              } else if (isSelected) {
                cardStyle = 'border-indigo-500 bg-indigo-50/70 ring-2 ring-indigo-500/20';
              }

              return (
                <button
                  key={idx}
                  type="button"
                  disabled={submittedCurrent}
                  onClick={() => setSelectedOption(opt)}
                  className={`w-full text-left rounded-xl border p-4 text-sm font-medium transition-all flex items-center justify-between gap-3 ${cardStyle}`}
                >
                  <span>
                    <span className="font-bold mr-2">{String.fromCharCode(65 + idx)}.</span>
                    {opt}
                  </span>
                  {submittedCurrent && isCorrect && <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />}
                  {submittedCurrent && isSelected && !isCorrect && (
                    <XCircle className="h-5 w-5 text-rose-600 shrink-0" />
                  )}
                </button>
              );
            })}
          </div>

          {submittedCurrent && (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-sm text-slate-700">
              <div className="font-semibold text-slate-900 mb-1">Explanation</div>
              {currentQ.explanation}
            </div>
          )}

          <div className="flex justify-end gap-3 pt-2">
            {!submittedCurrent ? (
              <button
                onClick={handleSubmitQuestion}
                disabled={!selectedOption}
                className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                Submit Answer
              </button>
            ) : (
              <button
                onClick={handleNextOrFinish}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                {currentIdx + 1 < mcqs.length ? 'Next Question' : 'Finish & Save Score'}
                <ArrowRight className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      ) : null}

      {/* Past Attempts */}
      <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900 mb-3 flex items-center gap-2">
          <History className="h-4 w-4 text-indigo-600" /> Recent Quiz Attempts ({attempts.length})
        </h2>
        {attempts.length === 0 ? (
          <p className="text-xs text-slate-500">Complete a quiz above to record your first attempt.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {attempts.slice(0, 8).map((a) => (
              <div key={a.id} className="py-2.5 flex items-center justify-between text-sm">
                <div>
                  <span className="font-medium text-slate-900">{a.study_pack_title || `Pack #${a.study_pack_id}`}</span>
                  <span className="ml-2 text-xs text-slate-400">
                    {new Date(a.created_at).toLocaleString()}
                  </span>
                </div>
                <span className="rounded-full bg-indigo-50 px-3 py-0.5 text-xs font-semibold text-indigo-700">
                  {a.correct_count}/{a.total_questions} ({a.score_percentage}%)
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
