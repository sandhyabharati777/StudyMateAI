import React, { useEffect, useRef, useState } from 'react';
import {
  UploadCloud,
  FileText,
  Sparkles,
  AlertTriangle,
  CheckCircle2,
  BookOpen,
  Layers,
  Loader2,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { GenerationJob, SampleDocumentInfo, StudyPackDetail, UploadedDocument } from '../types';

const ALLOWED_EXTS = ['.pdf', '.pptx', '.docx', '.txt'];
const MAX_MB = 20;
const PREVIEW_CHAR_LIMIT = 25000;

export function CreateStudyPackPage({
  onPackCreated,
}: {
  onPackCreated: (pack: StudyPackDetail) => void;
}) {
  const { aiStatus, user } = useAuth();
  const { showToast } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [samples, setSamples] = useState<SampleDocumentInfo[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [doc, setDoc] = useState<UploadedDocument | null>(null);
  const [previewTab, setPreviewTab] = useState<'text' | 'chunks'>('text');
  const [showFullPreview, setShowFullPreview] = useState(false);

  // Generation Settings
  const [title, setTitle] = useState('');
  const [summaryLength, setSummaryLength] = useState<'Short' | 'Medium' | 'Detailed'>('Medium');
  const [difficulty, setDifficulty] = useState<'Beginner' | 'Intermediate' | 'Advanced'>('Intermediate');
  const [mcqCount, setMcqCount] = useState(5);
  const [shortCount, setShortCount] = useState(4);
  const [longCount, setLongCount] = useState(3);
  const [flashcardCount, setFlashcardCount] = useState(8);
  const [language, setLanguage] = useState<'English' | 'Hindi'>(
    user?.preferred_language === 'Hindi' ? 'Hindi' : 'English'
  );
  const [useDemoMode, setUseDemoMode] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generationProgress, setGenerationProgress] = useState(0);
  const [generationStage, setGenerationStage] = useState('');
  const [generationError, setGenerationError] = useState<string | null>(null);
  const activeRunRef = useRef(0);

  useEffect(() => {
    return () => {
      activeRunRef.current += 1;
    };
  }, []);

  useEffect(() => {
    api.get<SampleDocumentInfo[]>('/api/documents/samples').then(setSamples).catch(() => {});
  }, []);

  useEffect(() => {
    if (aiStatus && !aiStatus.configured) {
      setUseDemoMode(true);
    }
  }, [aiStatus]);

  const validateAndUpload = async (file: File) => {
    setUploadError(null);
    const lower = file.name.toLowerCase();
    const validExt = ALLOWED_EXTS.some((ext) => lower.endsWith(ext));
    if (!validExt) {
      const msg = 'Unsupported file format. Please upload a PDF, PPTX, DOCX, or TXT file.';
      setUploadError(msg);
      showToast(msg, 'error');
      return;
    }
    if (file.size === 0) {
      const msg = 'The selected file is empty (0 bytes).';
      setUploadError(msg);
      showToast(msg, 'error');
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      const msg = `File exceeds the ${MAX_MB} MB size limit.`;
      setUploadError(msg);
      showToast(msg, 'error');
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    try {
      const uploaded = await api.uploadWithProgress<UploadedDocument>(
        '/api/documents/upload',
        file,
        setUploadProgress
      );
      setDoc(uploaded);
      setShowFullPreview(false);
      setTitle(uploaded.original_filename.replace(/\.[^/.]+$/, ''));
      showToast(`Extracted ${uploaded.word_count.toLocaleString()} words from ${uploaded.original_filename}`, 'success');
    } catch (err: any) {
      const msg = err?.message || 'Document extraction failed.';
      setUploadError(msg);
      showToast(msg, 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleLoadSample = async (key: string) => {
    setUploadError(null);
    setUploading(true);
    setUploadProgress(50);
    try {
      const loaded = await api.post<UploadedDocument>(`/api/documents/samples/${key}`);
      setUploadProgress(100);
      setDoc(loaded);
      setShowFullPreview(false);
      setTitle(loaded.original_filename.replace(/\.[^/.]+$/, '').replace(/_/g, ' '));
      showToast(`Loaded sample lecture: ${loaded.original_filename}`, 'success');
    } catch (err: any) {
      showToast(err?.message || 'Could not load sample document.', 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!doc) return;
    const runId = ++activeRunRef.current;
    setGenerationError(null);
    setGenerating(true);
    setGenerationProgress(5);
    setGenerationStage('Starting study pack generation...');

    try {
      let job = await api.post<GenerationJob>('/api/study-packs/jobs', {
        document_id: doc.id,
        title: title.trim() || doc.original_filename,
        summary_length: summaryLength,
        difficulty,
        mcq_count: mcqCount,
        short_answer_count: shortCount,
        long_answer_count: longCount,
        flashcard_count: flashcardCount,
        language,
        use_demo_mode: useDemoMode,
      });

      setGenerationProgress(job.progress_pct);
      setGenerationStage(job.stage_message);

      while (job.status === 'pending' || job.status === 'running') {
        await new Promise((r) => setTimeout(r, 1500));
        if (activeRunRef.current !== runId) return;
        job = await api.get<GenerationJob>(`/api/study-packs/jobs/${job.id}`);
        setGenerationProgress(job.progress_pct);
        setGenerationStage(job.stage_message);
      }

      if (job.status === 'failed' || !job.study_pack_id) {
        throw new Error(job.error_message || 'Study pack generation failed.');
      }

      const pack = await api.get<StudyPackDetail>(`/api/study-packs/${job.study_pack_id}`);
      if (activeRunRef.current !== runId) return;
      showToast(
        pack.generation_mode === 'demo'
          ? 'Study pack generated in Demo Mode (local extraction).'
          : 'Smart Study Pack generated with Gemini AI!',
        'success'
      );
      onPackCreated(pack);
    } catch (err: any) {
      if (activeRunRef.current !== runId) return;
      const msg = err?.message || 'Study pack generation failed.';
      setGenerationError(msg);
      showToast(msg, 'error');
    } finally {
      if (activeRunRef.current === runId) {
        setGenerating(false);
      }
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Create Study Pack</h1>
        <p className="mt-1 text-sm text-slate-500">
          Upload lecture slides, PDFs, Word documents, or text notes. Text is automatically extracted
          and chunked for grounded AI study pack generation.
        </p>
      </div>

      {aiStatus && !aiStatus.configured && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
          <div className="text-sm text-amber-900">
            <p className="font-semibold">Gemini API Key Not Configured — Demo Mode Enabled</p>
            <p className="mt-0.5 text-amber-800">
              Add <code className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-xs">GEMINI_API_KEY</code> in{' '}
              <code className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-xs">StudyMateAI/.env</code> and restart
              the backend to run live Gemini AI generation. Demo mode generates clearly labeled local
              extraction previews so you can test the full workflow.
            </p>
          </div>
        </div>
      )}

      {/* Upload Dropzone & Sample Picker */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              const file = e.dataTransfer.files?.[0];
              if (file) validateAndUpload(file);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition-all ${
              dragging
                ? 'border-indigo-500 bg-indigo-50/70'
                : 'border-slate-300 hover:border-indigo-400 hover:bg-slate-50/70'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.pptx,.docx,.txt"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) validateAndUpload(f);
                e.target.value = '';
              }}
            />
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <UploadCloud className="h-6 w-6" />
            </div>
            <p className="text-sm font-semibold text-slate-900">
              Drag & drop your lecture file here, or <span className="text-indigo-600">browse</span>
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Supports PDF (text-based), PPTX, DOCX, and TXT up to {MAX_MB} MB
            </p>

            {uploading && (
              <div className="mt-5 max-w-xs mx-auto">
                <div className="flex justify-between text-xs font-medium text-indigo-700 mb-1">
                  <span>
                    {uploadProgress < 100
                      ? 'Uploading file...'
                      : 'Extracting text & chunking document...'}
                  </span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="h-2 w-full rounded-full bg-indigo-100 overflow-hidden">
                  <div
                    className={`h-full bg-indigo-600 transition-all duration-200 ${
                      uploadProgress === 100 ? 'animate-pulse' : ''
                    }`}
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}
          </div>

          {uploadError && (
            <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {uploadError}
            </div>
          )}

          {doc && (
            <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50/50 p-4 flex items-center justify-between gap-4">
              <div className="flex items-center gap-3 min-w-0">
                <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-slate-900 truncate">{doc.original_filename}</p>
                  <p className="text-xs text-slate-600">
                    {doc.file_type.toUpperCase()} &bull; {doc.page_or_section_count} pages/sections &bull;{' '}
                    {doc.word_count.toLocaleString()} words &bull; {doc.chunks_json.length} chunk(s)
                  </p>
                </div>
              </div>
              <span className="rounded-lg bg-white px-2.5 py-1 text-xs font-medium text-emerald-700 border border-emerald-200 shrink-0">
                Ready
              </span>
            </div>
          )}
        </div>

        {/* Built-in Sample Lecture Documents */}
        <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs">
          <div className="flex items-center gap-2 mb-1">
            <BookOpen className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Quick Sample Lectures</h2>
          </div>
          <p className="text-xs text-slate-500 mb-4">
            Test StudyMate AI immediately with built-in academic lecture notes.
          </p>
          <div className="space-y-3">
            {samples.map((s) => (
              <div key={s.key} className="rounded-xl border border-slate-200 p-3.5 hover:border-indigo-300 transition-colors">
                <div className="text-xs font-semibold text-indigo-600">{s.subject}</div>
                <div className="text-sm font-semibold text-slate-900 mt-0.5">{s.title}</div>
                <div className="text-xs text-slate-500 mt-1 line-clamp-2">{s.preview}</div>
                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => handleLoadSample(s.key)}
                  className="mt-3 w-full rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-indigo-600 hover:text-white transition-colors"
                >
                  Load Sample ({s.word_count} words)
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Extracted Text Preview + Generation Settings */}
      {doc && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Extracted Preview */}
          <div className="lg:col-span-6 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs flex flex-col">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-indigo-600" />
                <h2 className="text-base font-semibold text-slate-900">Extracted Document Preview</h2>
              </div>
              <div className="flex rounded-lg bg-slate-100 p-0.5 text-xs font-medium">
                <button
                  type="button"
                  onClick={() => setPreviewTab('text')}
                  className={`px-2.5 py-1 rounded-md ${
                    previewTab === 'text' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
                  }`}
                >
                  Full Text
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewTab('chunks')}
                  className={`px-2.5 py-1 rounded-md ${
                    previewTab === 'chunks' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
                  }`}
                >
                  Chunks ({doc.chunks_json.length})
                </button>
              </div>
            </div>

            {previewTab === 'text' ? (
              <div className="flex-1 flex flex-col gap-2">
                {doc.extracted_text.length > PREVIEW_CHAR_LIMIT && (
                  <div className="flex items-center justify-between rounded-lg bg-indigo-50/70 px-3 py-1.5 text-[11px] text-indigo-800 border border-indigo-100">
                    <span>
                      {showFullPreview
                        ? `Showing full extracted text (${doc.extracted_text.length.toLocaleString()} chars)`
                        : `Previewing first ${PREVIEW_CHAR_LIMIT.toLocaleString()} of ${doc.extracted_text.length.toLocaleString()} chars (full document saved for AI generation)`}
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowFullPreview((v) => !v)}
                      className="font-semibold underline ml-2 shrink-0"
                    >
                      {showFullPreview ? 'Collapse' : 'Show all'}
                    </button>
                  </div>
                )}
                <pre className="flex-1 max-h-[460px] overflow-y-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-xs leading-relaxed text-slate-700 border border-slate-200/70 font-sans">
                  {showFullPreview || doc.extracted_text.length <= PREVIEW_CHAR_LIMIT
                    ? doc.extracted_text
                    : `${doc.extracted_text.slice(0, PREVIEW_CHAR_LIMIT)}\n\n... [Preview truncated for browser performance; all ${doc.chunks_json.length} chunk(s) are ready for generation]`}
                </pre>
              </div>
            ) : (
              <div className="flex-1 max-h-[460px] overflow-y-auto space-y-3">
                {doc.chunks_json.map((ch) => (
                  <div key={ch.index} className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                    <div className="flex items-center justify-between text-xs font-semibold text-indigo-700 mb-1.5">
                      <span className="inline-flex items-center gap-1">
                        <Layers className="h-3.5 w-3.5" /> Chunk {ch.index}: {ch.label}
                      </span>
                      <span className="text-slate-500">~{ch.token_estimate} tokens</span>
                    </div>
                    <p className="text-xs text-slate-600 line-clamp-4 whitespace-pre-wrap">{ch.text}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Generation Settings Form */}
          <form
            onSubmit={handleGenerate}
            className="lg:col-span-6 rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-5"
          >
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-600" />
              <h2 className="text-base font-semibold text-slate-900">Study Pack Generation Settings</h2>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                Study Pack Title
              </label>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">Summary Length</label>
                <select
                  value={summaryLength}
                  onChange={(e) => setSummaryLength(e.target.value as any)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white focus:border-indigo-500 focus:outline-none"
                >
                  <option value="Short">Short</option>
                  <option value="Medium">Medium</option>
                  <option value="Detailed">Detailed</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">Difficulty Level</label>
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value as any)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white focus:border-indigo-500 focus:outline-none"
                >
                  <option value="Beginner">Beginner</option>
                  <option value="Intermediate">Intermediate</option>
                  <option value="Advanced">Advanced</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">Language</label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as any)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white focus:border-indigo-500 focus:outline-none"
                >
                  <option value="English">English</option>
                  <option value="Hindi">Hindi</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">MCQs</label>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={mcqCount}
                  onChange={(e) => setMcqCount(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">Short Answers</label>
                <input
                  type="number"
                  min={1}
                  max={15}
                  value={shortCount}
                  onChange={(e) => setShortCount(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">Long Answers</label>
                <input
                  type="number"
                  min={1}
                  max={10}
                  value={longCount}
                  onChange={(e) => setLongCount(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">Flashcards</label>
                <input
                  type="number"
                  min={2}
                  max={30}
                  value={flashcardCount}
                  onChange={(e) => setFlashcardCount(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="rounded-xl bg-slate-50 border border-slate-200/80 p-3.5 flex items-center justify-between gap-3">
              <div>
                <div className="text-xs font-semibold text-slate-800">
                  {useDemoMode ? 'Demo Mode (Local Deterministic Preview)' : `Live AI Mode (${aiStatus?.model || 'Gemini'})`}
                </div>
                <div className="text-[11px] text-slate-500">
                  {aiStatus?.configured
                    ? 'Toggle off to use live Gemini API, or on for instant offline demo testing.'
                    : 'Gemini API key not configured; Demo Mode lets you test the full study pack workflow.'}
                </div>
              </div>
              <input
                type="checkbox"
                checked={useDemoMode}
                disabled={!aiStatus?.configured}
                onChange={(e) => setUseDemoMode(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
            </div>

            {generationError && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
                <span className="font-semibold">Generation failed:</span> {generationError}
              </div>
            )}

            {generating && (
              <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-3.5 space-y-2">
                <div className="flex items-center justify-between text-xs font-semibold text-indigo-800">
                  <span className="truncate pr-2">{generationStage || 'Generating study pack...'}</span>
                  <span>{generationProgress}%</span>
                </div>
                <div className="h-2 w-full rounded-full bg-indigo-100 overflow-hidden">
                  <div
                    className="h-full bg-indigo-600 transition-all duration-300"
                    style={{ width: `${generationProgress}%` }}
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={generating}
              className="w-full flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-60 transition-colors"
            >
              {generating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Generating 10-Section Study Pack...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Generate Smart Study Pack
                </>
              )}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
