from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    preferred_language = Column(String(32), default="English", nullable=False)
    study_goal = Column(String(255), default="Master core concepts efficiently", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    documents = relationship("UploadedDocument", back_populates="user", cascade="all, delete-orphan")
    study_packs = relationship("StudyPack", back_populates="user", cascade="all, delete-orphan")
    practice_attempts = relationship("PracticeAttempt", back_populates="user", cascade="all, delete-orphan")
    prompt_evaluations = relationship("PromptEvaluation", back_populates="user", cascade="all, delete-orphan")


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True)
    file_type = Column(String(20), nullable=False)  # pdf, pptx, docx, txt
    file_size_bytes = Column(Integer, nullable=False)
    page_or_section_count = Column(Integer, default=1, nullable=False)
    char_count = Column(Integer, default=0, nullable=False)
    word_count = Column(Integer, default=0, nullable=False)
    extracted_text = Column(Text, nullable=False)
    chunks_json = Column(JSON, default=list, nullable=False)
    is_sample = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="documents")
    study_packs = relationship("StudyPack", back_populates="document")


class StudyPack(Base):
    __tablename__ = "study_packs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("uploaded_documents.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    language = Column(String(32), default="English", nullable=False)
    difficulty = Column(String(32), default="Intermediate", nullable=False)
    summary_length = Column(String(32), default="Medium", nullable=False)
    generation_mode = Column(String(20), default="ai", nullable=False)  # ai | demo
    model_used = Column(String(120), default="gemini-3.5-flash-lite", nullable=False)
    source_grounded_warning = Column(Text, nullable=True)
    key_points_json = Column(JSON, default=list, nullable=False)
    key_terms_json = Column(JSON, default=list, nullable=False)
    exam_questions_json = Column(JSON, default=list, nullable=False)
    revision_sheet_json = Column(JSON, default=dict, nullable=False)
    token_usage_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="study_packs")
    document = relationship("UploadedDocument", back_populates="study_packs")
    summary = relationship("GeneratedSummary", back_populates="study_pack", uselist=False, cascade="all, delete-orphan")
    questions = relationship("Question", back_populates="study_pack", cascade="all, delete-orphan", order_by="Question.order_index")
    flashcards = relationship("Flashcard", back_populates="study_pack", cascade="all, delete-orphan", order_by="Flashcard.order_index")
    practice_attempts = relationship("PracticeAttempt", back_populates="study_pack", cascade="all, delete-orphan")


class GeneratedSummary(Base):
    __tablename__ = "generated_summaries"

    id = Column(Integer, primary_key=True, index=True)
    study_pack_id = Column(Integer, ForeignKey("study_packs.id", ondelete="CASCADE"), nullable=False, unique=True)
    executive_summary = Column(Text, nullable=False)
    detailed_notes_json = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    study_pack = relationship("StudyPack", back_populates="summary")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    study_pack_id = Column(Integer, ForeignKey("study_packs.id", ondelete="CASCADE"), nullable=False, index=True)
    question_type = Column(String(32), nullable=False)  # mcq | short_answer | long_answer
    question_text = Column(Text, nullable=False)
    options_json = Column(JSON, nullable=True)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    difficulty = Column(String(32), default="Intermediate", nullable=False)
    source_reference = Column(String(255), nullable=True)
    order_index = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    study_pack = relationship("StudyPack", back_populates="questions")


class Flashcard(Base):
    __tablename__ = "flashcards"

    id = Column(Integer, primary_key=True, index=True)
    study_pack_id = Column(Integer, ForeignKey("study_packs.id", ondelete="CASCADE"), nullable=False, index=True)
    front = Column(Text, nullable=False)
    back = Column(Text, nullable=False)
    topic = Column(String(180), nullable=True)
    status = Column(String(32), default="new", nullable=False)  # new | known | need_revision
    review_count = Column(Integer, default=0, nullable=False)
    last_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    order_index = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    study_pack = relationship("StudyPack", back_populates="flashcards")


class PracticeAttempt(Base):
    __tablename__ = "practice_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    study_pack_id = Column(Integer, ForeignKey("study_packs.id", ondelete="CASCADE"), nullable=False, index=True)
    total_questions = Column(Integer, nullable=False)
    correct_count = Column(Integer, nullable=False)
    score_percentage = Column(Float, nullable=False)
    answers_json = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="practice_attempts")
    study_pack = relationship("StudyPack", back_populates="practice_attempts")


class PromptTemplate(Base):
    __tablename__ = "prompt_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    task_type = Column(String(64), nullable=False, index=True)
    version = Column(String(40), nullable=False)
    description = Column(Text, nullable=False)
    techniques_json = Column(JSON, default=list, nullable=False)
    system_instructions = Column(Text, nullable=False)
    user_context_template = Column(Text, nullable=False)
    task_instructions = Column(Text, nullable=False)
    output_format = Column(Text, nullable=False)
    quality_constraints = Column(Text, nullable=False)
    few_shot_examples = Column(Text, nullable=True)
    is_default = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PromptEvaluation(Base):
    __tablename__ = "prompt_evaluations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    task_type = Column(String(64), nullable=False)
    template_a_id = Column(Integer, ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True)
    template_b_id = Column(Integer, ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True)
    template_a_label = Column(String(160), nullable=False)
    template_b_label = Column(String(160), nullable=False)
    sample_title = Column(String(255), nullable=False)
    sample_content = Column(Text, nullable=False)
    generation_mode = Column(String(20), default="ai", nullable=False)
    output_a_json = Column(JSON, default=dict, nullable=False)
    output_b_json = Column(JSON, default=dict, nullable=False)
    metrics_a_json = Column(JSON, default=dict, nullable=False)
    metrics_b_json = Column(JSON, default=dict, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="prompt_evaluations")


class GenerationJob(Base):
    __tablename__ = "generation_jobs"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("uploaded_documents.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(24), default="pending", nullable=False)  # pending | running | completed | failed
    progress_pct = Column(Integer, default=0, nullable=False)
    stage_message = Column(String(255), default="Queued study pack generation...", nullable=False)
    study_pack_id = Column(Integer, ForeignKey("study_packs.id", ondelete="SET NULL"), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
