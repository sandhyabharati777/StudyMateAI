import React, { useEffect, useMemo, useState } from 'react';
import {
  FlaskConical,
  Play,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Layers,
  Trash2,
  Loader2,
  Code2,
} from 'lucide-react';
import { api } from '../api/client';
import { useToast } from '../context/ToastContext';
import { ModeBadge, SkeletonCard } from '../components/UI';
import type { PromptEvaluationItem, PromptTemplateItem } from '../types';

const TASK_LABELS: Record<string, string> = {
  summarization: 'Summarization',
  keyword_extraction: 'Keyword Extraction',
  mcq_generation: 'MCQ Generation',
  short_answer_generation: 'Short-Answer Generation',
  long_answer_generation: 'Long-Answer Generation',
  flashcard_generation: 'Flashcard Generation',
  revision_sheet_generation: 'Revision Sheet Generation',
};

const DEFAULT_SAMPLE = `Supervised Learning uses labeled training examples (X, y) to learn a mapping from inputs to outputs. Linear regression minimizes Mean Squared Error (MSE) using Gradient Descent, updating parameters with learning rate alpha. Regularization methods like L2 (Ridge) and L1 (Lasso) penalize large weights to prevent overfitting (high variance), while k-Fold Cross-Validation provides reliable generalization estimates.`;

export function PromptLabPage() {
  const { showToast } = useToast();
  const [templates, setTemplates] = useState<PromptTemplateItem[]>([]);
  const [evaluations, setEvaluations] = useState<PromptEvaluationItem[]>([]);
  const [loading, setLoading] = useState(true);

  const [selectedTask, setSelectedTask] = useState('mcq_generation');
  const [templateAId, setTemplateAId] = useState<number>(0);
  const [templateBId, setTemplateBId] = useState<number>(0);
  const [sampleTitle, setSampleTitle] = useState('Machine Learning Optimization & Regularization');
  const [sampleContent, setSampleContent] = useState(DEFAULT_SAMPLE);
  const [difficulty, setDifficulty] = useState<'Beginner' | 'Intermediate' | 'Advanced'>('Intermediate');
  const [running, setRunning] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [activeResult, setActiveResult] = useState<PromptEvaluationItem | null>(null);
  const [inspectTemplate, setInspectTemplate] = useState<PromptTemplateItem | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<PromptTemplateItem[]>('/api/prompt-lab/templates'),
      api.get<PromptEvaluationItem[]>('/api/prompt-lab/evaluations'),
    ])
      .then(([tpls, evals]) => {
        setTemplates(tpls);
        setEvaluations(evals);
      })
      .catch(() => showToast('Failed to load Prompt Lab data.', 'error'))
      .finally(() => setLoading(false));
  }, [showToast]);

  const taskTemplates = useMemo(
    () => templates.filter((t) => t.task_type === selectedTask),
    [templates, selectedTask]
  );

  useEffect(() => {
    if (taskTemplates.length >= 2) {
      setTemplateAId(taskTemplates[0].id);
      setTemplateBId(taskTemplates[1].id);
      setInspectTemplate(taskTemplates[1]);
    } else if (taskTemplates.length === 1) {
      setTemplateAId(taskTemplates[0].id);
      setTemplateBId(taskTemplates[0].id);
      setInspectTemplate(taskTemplates[0]);
    }
  }, [taskTemplates]);

  const handleRunComparison = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!templateAId || !templateBId) return;
    setCompareError(null);
    setRunning(true);
    try {
      const res = await api.post<PromptEvaluationItem>('/api/prompt-lab/compare', {
        task_type: selectedTask,
        template_a_id: templateAId,
        template_b_id: templateBId,
        sample_title: sampleTitle,
        sample_content: sampleContent,
        difficulty,
        language: 'English',
        save_record: true,
      });
      setActiveResult(res);
      setEvaluations((prev) => [res, ...prev]);
      if (!res.metrics_a_json.valid_json || !res.metrics_b_json.valid_json) {
        showToast('Comparison completed with JSON validation warnings.', 'error');
      } else {
        showToast('Prompt comparison completed and saved.', 'success');
      }
    } catch (err: any) {
      const msg = err?.message || 'Comparison failed.';
      setCompareError(msg);
      showToast(msg, 'error');
    } finally {
      setRunning(false);
    }
  };

  const handleDeleteEval = async (id: number) => {
    try {
      await api.del(`/api/prompt-lab/evaluations/${id}`);
      setEvaluations((prev) => prev.filter((e) => e.id !== id));
      if (activeResult?.id === id) setActiveResult(null);
      showToast('Evaluation record removed.', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Could not delete record.', 'error');
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <SkeletonCard />
        <SkeletonCard className="h-72" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Prompt Engineering Lab</h1>
        <p className="mt-1 text-sm text-slate-500">
          Inspect versioned prompt templates, compare two approaches side-by-side on identical content,
          and review measurable validation checks and clearly labeled heuristic metrics.
        </p>
      </div>

      {/* Prompt Runner & Template Selector */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form
          onSubmit={handleRunComparison}
          className="lg:col-span-7 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-4"
        >
          <div className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-indigo-600" />
            <h2 className="text-base font-semibold text-slate-900">Side-by-Side Prompt Comparison</h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">Prompt Task Type</label>
              <select
                value={selectedTask}
                onChange={(e) => setSelectedTask(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {Object.entries(TASK_LABELS).map(([val, label]) => (
                  <option key={val} value={val}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">Difficulty Level</label>
              <select
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value as any)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="Beginner">Beginner</option>
                <option value="Intermediate">Intermediate</option>
                <option value="Advanced">Advanced</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">Approach A</label>
              <select
                value={templateAId}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setTemplateAId(id);
                  setInspectTemplate(taskTemplates.find((t) => t.id === id) || null);
                }}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {taskTemplates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.version})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">Approach B</label>
              <select
                value={templateBId}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setTemplateBId(id);
                  setInspectTemplate(taskTemplates.find((t) => t.id === id) || null);
                }}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {taskTemplates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.version})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">Sample Topic Title</label>
            <input
              type="text"
              required
              value={sampleTitle}
              onChange={(e) => setSampleTitle(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">Sample Lecture Content</label>
            <textarea
              rows={5}
              required
              minLength={50}
              value={sampleContent}
              onChange={(e) => setSampleContent(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-xs leading-relaxed"
            />
          </div>

          {compareError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
              <span className="font-semibold">Prompt comparison error:</span> {compareError}
            </div>
          )}

          <button
            type="submit"
            disabled={running}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {running ? 'Running Prompt Evaluation...' : 'Run & Compare Both Prompt Versions'}
          </button>
        </form>

        {/* Template Inspector */}
        <div className="lg:col-span-5 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Code2 className="h-4 w-4 text-violet-600" />
              <h2 className="text-base font-semibold text-slate-900">Template Inspector</h2>
            </div>
            {inspectTemplate && (
              <span className="rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-semibold text-violet-700">
                {inspectTemplate.version}
              </span>
            )}
          </div>

          {inspectTemplate ? (
            <div className="space-y-3 text-xs overflow-y-auto max-h-[420px] pr-1">
              <p className="text-slate-600">{inspectTemplate.description}</p>
              <div className="flex flex-wrap gap-1.5">
                {inspectTemplate.techniques_json.map((tech) => (
                  <span key={tech} className="rounded-md bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                    {tech}
                  </span>
                ))}
              </div>
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-200/70">
                <div className="font-semibold text-slate-800 mb-1">System Instructions</div>
                <p className="text-slate-600 whitespace-pre-wrap">{inspectTemplate.system_instructions}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-200/70">
                <div className="font-semibold text-slate-800 mb-1">Task Instructions</div>
                <p className="text-slate-600 whitespace-pre-wrap">{inspectTemplate.task_instructions}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-200/70">
                <div className="font-semibold text-slate-800 mb-1">Output Schema & Constraints</div>
                <p className="text-slate-600 whitespace-pre-wrap">{inspectTemplate.output_format}</p>
                <p className="text-slate-500 mt-1.5 whitespace-pre-wrap">{inspectTemplate.quality_constraints}</p>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-400">Select a template to inspect its prompt structure.</p>
          )}
        </div>
      </div>

      {/* Active Comparison Results */}
      {activeResult && (
        <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Evaluation Comparison Result</h2>
              <p className="text-xs text-slate-500">{activeResult.metrics_a_json.metric_disclaimer}</p>
            </div>
            <ModeBadge mode={activeResult.generation_mode} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {[
              {
                label: activeResult.template_a_label,
                metrics: activeResult.metrics_a_json,
                output: activeResult.output_a_json,
              },
              {
                label: activeResult.template_b_label,
                metrics: activeResult.metrics_b_json,
                output: activeResult.output_b_json,
              },
            ].map((side, idx) => (
              <div key={idx} className="rounded-xl border border-slate-200 p-4 space-y-4 bg-slate-50/40">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-slate-900">{side.label}</span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      side.metrics.valid_json ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                    }`}
                  >
                    {side.metrics.valid_json ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5" />
                    )}
                    {side.metrics.valid_json ? 'Valid JSON' : 'Invalid JSON'}
                  </span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                  <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                    <div className="text-slate-400 flex items-center gap-1">
                      <Clock className="h-3 w-3" /> Latency
                    </div>
                    <div className="font-bold text-slate-800 mt-0.5">{side.metrics.latency_ms} ms</div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                    <div className="text-slate-400">Tokens</div>
                    <div className="font-bold text-slate-800 mt-0.5">
                      {side.metrics.token_usage?.total_tokens || 0}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                    <div className="text-slate-400">Duplicates</div>
                    <div className="font-bold text-slate-800 mt-0.5">{side.metrics.duplicate_items_detected}</div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                    <div className="text-slate-400">Relevance (Heur.)</div>
                    <div className="font-bold text-indigo-700 mt-0.5">
                      {side.metrics.source_relevance_heuristic_pct}%
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                    <div className="text-slate-400">Coverage (Heur.)</div>
                    <div className="font-bold text-violet-700 mt-0.5">
                      {side.metrics.concept_coverage_heuristic_pct}%
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                    <div className="text-slate-400">Completeness</div>
                    <div className="font-bold text-emerald-700 mt-0.5">{side.metrics.answer_completeness_pct}%</div>
                  </div>
                </div>

                {side.metrics.unsupported_claim_warnings?.length > 0 && (
                  <div className="rounded-lg bg-amber-50 border border-amber-200 p-2.5 text-xs text-amber-800">
                    <div className="font-semibold mb-0.5">Unsupported Claim Warnings:</div>
                    {side.metrics.unsupported_claim_warnings.map((w, wi) => (
                      <div key={wi}>&bull; {w}</div>
                    ))}
                  </div>
                )}

                <pre className="max-h-72 overflow-auto rounded-xl bg-slate-900 text-slate-100 p-3.5 text-[11px] leading-relaxed">
                  {JSON.stringify(side.output, null, 2)}
                </pre>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Saved Evaluations History */}
      <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900 mb-4 flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-600" /> Saved Evaluation History ({evaluations.length})
        </h2>
        {evaluations.length === 0 ? (
          <p className="text-xs text-slate-500">Run your first comparison above to save evaluation records.</p>
        ) : (
          <div className="space-y-2.5">
            {evaluations.map((ev) => (
              <div
                key={ev.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-slate-200 p-3.5 hover:border-indigo-300 transition-colors"
              >
                <div
                  onClick={() => setActiveResult(ev)}
                  className="cursor-pointer flex-1 min-w-0"
                >
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-semibold text-slate-900 truncate">{ev.sample_title}</span>
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      {TASK_LABELS[ev.task_type] || ev.task_type}
                    </span>
                    <ModeBadge mode={ev.generation_mode} />
                  </div>
                  <div className="text-xs text-slate-500 mt-1">
                    {ev.template_a_label} vs {ev.template_b_label} &bull;{' '}
                    {new Date(ev.created_at).toLocaleString()}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setActiveResult(ev)}
                    className="rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                  >
                    Inspect
                  </button>
                  <button
                    onClick={() => handleDeleteEval(ev.id)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
