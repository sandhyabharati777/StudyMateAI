export interface User {
  id: number;
  name: string;
  email: string;
  preferred_language: 'English' | 'Hindi' | string;
  study_goal: string;
  created_at: string;
}

export interface AIStatus {
  configured: boolean;
  available: boolean;
  provider: string;
  model: string;
  message: string;
}

export interface DocumentChunk {
  index: number;
  label: string;
  text: string;
  token_estimate: number;
}

export interface UploadedDocument {
  id: number;
  original_filename: string;
  file_type: string;
  file_size_bytes: number;
  page_or_section_count: number;
  char_count: number;
  word_count: number;
  extracted_text: string;
  chunks_json: DocumentChunk[];
  is_sample: boolean;
  created_at: string;
}

export interface SampleDocumentInfo {
  key: string;
  title: string;
  filename: string;
  subject: string;
  word_count: number;
  preview: string;
}

export interface TopicNote {
  topic: string;
  source_section: string;
  summary: string;
  key_takeaways: string[];
}

export interface KeyTerm {
  term: string;
  definition: string;
  context?: string;
}

export interface QuestionItem {
  id: number;
  question_type: 'mcq' | 'short_answer' | 'long_answer';
  question_text: string;
  options_json: string[] | null;
  correct_answer: string;
  explanation: string;
  difficulty: string;
  source_reference?: string | null;
  order_index: number;
}

export interface FlashcardItem {
  id: number;
  study_pack_id: number;
  front: string;
  back: string;
  topic?: string | null;
  status: 'new' | 'known' | 'need_revision';
  review_count: number;
  last_reviewed_at?: string | null;
  order_index: number;
}

export interface ExamQuestionItem {
  question: string;
  marks_weight: string;
  focus_area: string;
  answer_outline: string;
  difficulty: string;
}

export interface RevisionSheet {
  core_concepts: string[];
  formulas_or_frameworks: string[];
  common_pitfalls: string[];
  quick_checklist: string[];
}

export interface StudyPackListItem {
  id: number;
  document_id: number | null;
  title: string;
  language: string;
  difficulty: string;
  summary_length: string;
  generation_mode: 'ai' | 'demo';
  model_used: string;
  mcq_count: number;
  flashcard_count: number;
  created_at: string;
  updated_at: string;
}

export interface StudyPackDetail {
  id: number;
  document_id: number | null;
  document_name: string | null;
  title: string;
  language: string;
  difficulty: string;
  summary_length: string;
  generation_mode: 'ai' | 'demo';
  model_used: string;
  source_grounded_warning?: string | null;
  executive_summary: string;
  detailed_notes: TopicNote[];
  key_points: string[];
  key_terms: KeyTerm[];
  exam_questions: ExamQuestionItem[];
  revision_sheet: RevisionSheet;
  token_usage: Record<string, number>;
  mcqs: QuestionItem[];
  short_answers: QuestionItem[];
  long_answers: QuestionItem[];
  flashcards: FlashcardItem[];
  created_at: string;
  updated_at: string;
}

export interface DashboardData {
  total_study_packs: number;
  total_documents: number;
  total_flashcards: number;
  known_flashcards: number;
  need_revision_flashcards: number;
  total_quiz_attempts: number;
  average_mcq_score: number;
  recent_packs: {
    id: number;
    title: string;
    difficulty: string;
    generation_mode: string;
    mcq_count: number;
    flashcard_count: number;
    created_at: string;
  }[];
  recent_revision_activity: {
    type: string;
    title: string;
    detail: string;
    timestamp: string;
    study_pack_id: number;
  }[];
  activity_overview: {
    date: string;
    packs: number;
    quizzes: number;
  }[];
}

export interface AnalyticsData {
  difficulty_distribution: { name: string; value: number }[];
  flashcard_mastery: { name: string; value: number }[];
  score_history: { attempt: string; pack: string; score: number; date: string }[];
  pack_content_breakdown: { title: string; mcqs: number; short_long: number; flashcards: number }[];
}

export interface PracticeAttempt {
  id: number;
  study_pack_id: number;
  study_pack_title?: string | null;
  total_questions: number;
  correct_count: number;
  score_percentage: number;
  answers_json: {
    question_id: number;
    question_text: string;
    selected_option: string;
    correct_answer: string;
    is_correct: boolean;
    explanation: string;
  }[];
  created_at: string;
}

export interface PromptTemplateItem {
  id: number;
  name: string;
  task_type: string;
  version: string;
  description: string;
  techniques_json: string[];
  system_instructions: string;
  user_context_template: string;
  task_instructions: string;
  output_format: string;
  quality_constraints: string;
  few_shot_examples?: string | null;
  is_default: boolean;
}

export interface PromptEvalMetrics {
  valid_json: boolean;
  latency_ms: number;
  token_usage: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
  source_relevance_heuristic_pct: number;
  concept_coverage_heuristic_pct: number;
  covered_source_terms: string[];
  duplicate_items_detected: number;
  answer_completeness_pct: number;
  completeness_issues: string[];
  unsupported_claim_warnings: string[];
  metric_disclaimer: string;
}

export interface PromptEvaluationItem {
  id: number;
  task_type: string;
  template_a_id: number | null;
  template_b_id: number | null;
  template_a_label: string;
  template_b_label: string;
  sample_title: string;
  sample_content: string;
  generation_mode: string;
  output_a_json: Record<string, unknown>;
  output_b_json: Record<string, unknown>;
  metrics_a_json: PromptEvalMetrics;
  metrics_b_json: PromptEvalMetrics;
  notes?: string | null;
  created_at: string;
}

export interface GenerationJob {
  id: string;
  document_id: number | null;
  status: 'pending' | 'running' | 'completed' | 'failed';
  progress_pct: number;
  stage_message: string;
  study_pack_id: number | null;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}
