from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


def _coerce_str_or_bullets(v: Any) -> Any:
    if isinstance(v, list):
        return "\n".join(f"• {str(item).strip()}" for item in v if str(item).strip())
    return v


# -------------------- Auth & User --------------------

class UserRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class UserUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    preferred_language: Optional[Literal["English", "Hindi"]] = None
    study_goal: Optional[str] = Field(None, min_length=2, max_length=255)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=128)


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    preferred_language: str
    study_goal: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# -------------------- Documents --------------------

class DocumentChunk(BaseModel):
    index: int
    label: str
    text: str
    token_estimate: int


class DocumentOut(BaseModel):
    id: int
    original_filename: str
    file_type: str
    file_size_bytes: int
    page_or_section_count: int
    char_count: int
    word_count: int
    extracted_text: str
    chunks_json: List[Dict[str, Any]]
    is_sample: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentSummaryOut(BaseModel):
    id: int
    original_filename: str
    file_type: str
    file_size_bytes: int
    page_or_section_count: int
    char_count: int
    word_count: int
    is_sample: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class SampleDocumentInfo(BaseModel):
    key: str
    title: str
    filename: str
    subject: str
    word_count: int
    preview: str


# -------------------- Study Pack Generation --------------------

class StudyPackGenerateRequest(BaseModel):
    document_id: int
    title: Optional[str] = Field(None, max_length=255)
    summary_length: Literal["Short", "Medium", "Detailed"] = "Medium"
    difficulty: Literal["Beginner", "Intermediate", "Advanced"] = "Intermediate"
    mcq_count: int = Field(5, ge=1, le=20)
    short_answer_count: int = Field(4, ge=1, le=15)
    long_answer_count: int = Field(3, ge=1, le=10)
    flashcard_count: int = Field(8, ge=2, le=30)
    language: Literal["English", "Hindi"] = "English"
    use_demo_mode: bool = False


class StudyPackRenameRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)


class GenerationJobOut(BaseModel):
    id: str
    document_id: Optional[int] = None
    status: Literal["pending", "running", "completed", "failed"]
    progress_pct: int
    stage_message: str
    study_pack_id: Optional[int] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TopicNoteItem(BaseModel):
    topic: str
    source_section: str = "Document"
    summary: str
    key_takeaways: List[str] = Field(default_factory=list)


class KeyTermItem(BaseModel):
    term: str
    definition: str
    context: Optional[str] = None


class ExamQuestionItem(BaseModel):
    question: str
    marks_weight: str = "5-10 Marks"
    focus_area: str
    answer_outline: str
    difficulty: str = "Intermediate"

    @field_validator("answer_outline", mode="before")
    @classmethod
    def _normalize_outline(cls, v: Any) -> Any:
        return _coerce_str_or_bullets(v)


class RevisionSheetData(BaseModel):
    core_concepts: List[str] = Field(default_factory=list)
    formulas_or_frameworks: List[str] = Field(default_factory=list)
    common_pitfalls: List[str] = Field(default_factory=list)
    quick_checklist: List[str] = Field(default_factory=list)


class QuestionOut(BaseModel):
    id: int
    question_type: str
    question_text: str
    options_json: Optional[List[str]] = None
    correct_answer: str
    explanation: str
    difficulty: str
    source_reference: Optional[str] = None
    order_index: int

    model_config = {"from_attributes": True}


class FlashcardOut(BaseModel):
    id: int
    study_pack_id: int
    front: str
    back: str
    topic: Optional[str] = None
    status: str
    review_count: int
    last_reviewed_at: Optional[datetime] = None
    order_index: int

    model_config = {"from_attributes": True}


class GeneratedSummaryOut(BaseModel):
    executive_summary: str
    detailed_notes_json: List[Dict[str, Any]]

    model_config = {"from_attributes": True}


class StudyPackListItem(BaseModel):
    id: int
    document_id: Optional[int]
    title: str
    language: str
    difficulty: str
    summary_length: str
    generation_mode: str
    model_used: str
    mcq_count: int = 0
    flashcard_count: int = 0
    created_at: datetime
    updated_at: datetime


class StudyPackDetailOut(BaseModel):
    id: int
    document_id: Optional[int]
    document_name: Optional[str] = None
    title: str
    language: str
    difficulty: str
    summary_length: str
    generation_mode: str
    model_used: str
    source_grounded_warning: Optional[str] = None
    executive_summary: str
    detailed_notes: List[Dict[str, Any]]
    key_points: List[str]
    key_terms: List[Dict[str, Any]]
    exam_questions: List[Dict[str, Any]]
    revision_sheet: Dict[str, Any]
    token_usage: Dict[str, Any]
    mcqs: List[QuestionOut]
    short_answers: List[QuestionOut]
    long_answers: List[QuestionOut]
    flashcards: List[FlashcardOut]
    created_at: datetime
    updated_at: datetime


# -------------------- Interactive Learning --------------------

class MCQAnswerSubmission(BaseModel):
    question_id: int
    selected_option: str


class PracticeAttemptCreate(BaseModel):
    study_pack_id: int
    answers: List[MCQAnswerSubmission]


class PracticeAttemptOut(BaseModel):
    id: int
    study_pack_id: int
    study_pack_title: Optional[str] = None
    total_questions: int
    correct_count: int
    score_percentage: float
    answers_json: List[Dict[str, Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class FlashcardStatusUpdate(BaseModel):
    status: Literal["new", "known", "need_revision"]


# -------------------- Prompt Lab & Evaluation --------------------

class PromptTemplateOut(BaseModel):
    id: int
    name: str
    task_type: str
    version: str
    description: str
    techniques_json: List[str]
    system_instructions: str
    user_context_template: str
    task_instructions: str
    output_format: str
    quality_constraints: str
    few_shot_examples: Optional[str] = None
    is_default: bool

    model_config = {"from_attributes": True}


class PromptCompareRequest(BaseModel):
    task_type: str
    template_a_id: int
    template_b_id: int
    sample_title: str = Field(..., min_length=2, max_length=255)
    sample_content: str = Field(..., min_length=50)
    difficulty: Literal["Beginner", "Intermediate", "Advanced"] = "Intermediate"
    language: Literal["English", "Hindi"] = "English"
    save_record: bool = True
    notes: Optional[str] = None


class PromptEvaluationOut(BaseModel):
    id: int
    task_type: str
    template_a_id: Optional[int]
    template_b_id: Optional[int]
    template_a_label: str
    template_b_label: str
    sample_title: str
    sample_content: str
    generation_mode: str
    output_a_json: Dict[str, Any]
    output_b_json: Dict[str, Any]
    metrics_a_json: Dict[str, Any]
    metrics_b_json: Dict[str, Any]
    notes: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


# -------------------- AI Structured Output Validation Schemas --------------------

class AISummaryPayload(BaseModel):
    executive_summary: str
    detailed_notes: List[TopicNoteItem]
    key_points: List[str]
    key_terms: List[KeyTermItem]
    source_grounded_warning: Optional[str] = None


class AIMCQItem(BaseModel):
    question: str
    options: List[str] = Field(..., min_length=4, max_length=4)
    correct_answer: str
    explanation: str
    difficulty: str = "Intermediate"
    source_reference: Optional[str] = None


class AIShortLongItem(BaseModel):
    question: str
    correct_answer: str
    explanation: str
    difficulty: str = "Intermediate"
    source_reference: Optional[str] = None

    @field_validator("correct_answer", "explanation", mode="before")
    @classmethod
    def _normalize_text_fields(cls, v: Any) -> Any:
        return _coerce_str_or_bullets(v)


class AIFlashcardItem(BaseModel):
    front: str
    back: str
    topic: Optional[str] = None


class AIQuestionsFlashcardsPayload(BaseModel):
    mcqs: List[AIMCQItem] = Field(default_factory=list)
    short_answers: List[AIShortLongItem] = Field(default_factory=list)
    long_answers: List[AIShortLongItem] = Field(default_factory=list)
    flashcards: List[AIFlashcardItem] = Field(default_factory=list)
    exam_questions: List[ExamQuestionItem] = Field(default_factory=list)
    revision_sheet: RevisionSheetData = Field(default_factory=RevisionSheetData)
