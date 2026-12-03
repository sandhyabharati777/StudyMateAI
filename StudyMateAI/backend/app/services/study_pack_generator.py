import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.db_models import (
    Flashcard,
    GeneratedSummary,
    PromptTemplate,
    Question,
    StudyPack,
    UploadedDocument,
)
from app.models.schemas import (
    AIFlashcardItem,
    AIMCQItem,
    AIShortLongItem,
    AISummaryPayload,
    ExamQuestionItem,
    KeyTermItem,
    RevisionSheetData,
    StudyPackGenerateRequest,
    TopicNoteItem,
)
from app.services.ai_provider import AIProvider, AIProviderError, get_ai_provider
from app.services.prompts.builder import build_prompt_from_template


class _SummaryOnlySchema(BaseModel):
    executive_summary: str
    detailed_notes: List[TopicNoteItem]
    key_points: List[str]
    source_grounded_warning: Optional[str] = None


class _KeyTermsOnlySchema(BaseModel):
    key_terms: List[KeyTermItem]


class _MCQsOnlySchema(BaseModel):
    mcqs: List[AIMCQItem]


class _ShortAnswersOnlySchema(BaseModel):
    short_answers: List[AIShortLongItem]


class _LongAnswersOnlySchema(BaseModel):
    long_answers: List[AIShortLongItem]


class _FlashcardsOnlySchema(BaseModel):
    flashcards: List[AIFlashcardItem]


class _RevisionOnlySchema(BaseModel):
    exam_questions: List[ExamQuestionItem]
    revision_sheet: RevisionSheetData


def _get_default_template(db: Session, task_type: str) -> PromptTemplate:
    tpl = (
        db.query(PromptTemplate)
        .filter(PromptTemplate.task_type == task_type, PromptTemplate.is_default.is_(True))
        .first()
    )
    if not tpl:
        tpl = db.query(PromptTemplate).filter(PromptTemplate.task_type == task_type).first()
    if not tpl:
        raise AIProviderError(f"No prompt template found for task '{task_type}'.", code="missing_template")
    return tpl


def _merge_usage(acc: Dict[str, int], new_usage: Dict[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        acc[k] = acc.get(k, 0) + int(new_usage.get(k, 0) or 0)


def _normalize_mcq(item: Dict[str, Any]) -> Dict[str, Any]:
    options = [str(o).strip() for o in (item.get("options") or [])][:4]
    while len(options) < 4:
        options.append(f"Option {len(options) + 1}")
    correct = str(item.get("correct_answer") or "").strip()
    if correct not in options:
        # Try case-insensitive match or letter prefix match (A/B/C/D)
        lower_map = {o.lower(): o for o in options}
        if correct.lower() in lower_map:
            correct = lower_map[correct.lower()]
        elif correct.upper() in {"A", "B", "C", "D"}:
            idx = {"A": 0, "B": 1, "C": 2, "D": 3}[correct.upper()]
            correct = options[idx]
        else:
            correct = options[0]
    item["options"] = options
    item["correct_answer"] = correct
    return item


def _prepare_context_from_chunks(
    doc: UploadedDocument,
    provider: AIProvider,
    db: Session,
    title: str,
    difficulty: str,
    summary_length: str,
    language: str,
    usage_acc: Dict[str, int],
) -> tuple[str, Optional[Dict[str, Any]]]:
    """
    If document fits in a single chunk, return text directly.
    If multi-chunk, summarize each chunk preserving section labels and synthesize context for downstream tasks.
    """
    chunks = doc.chunks_json or []
    if len(chunks) <= 1:
        return doc.extracted_text[:28000], None

    # Multi-chunk processing: extract structured notes per chunk (up to 6 chunks safely)
    sum_tpl = _get_default_template(db, "summarization")
    chunk_summaries: List[str] = []
    merged_notes: List[Dict[str, Any]] = []
    merged_points: List[str] = []
    warnings: List[str] = []

    for chunk in chunks[:6]:
        built = build_prompt_from_template(
            sum_tpl,
            title=f"{title} ({chunk.get('label', 'Part')})",
            content=chunk.get("text", ""),
            difficulty=difficulty,
            summary_length="Medium",
            language=language,
        )
        res = provider.generate_structured_json(
            system_instruction=built.system_instruction,
            user_prompt=built.user_prompt,
            response_schema=_SummaryOnlySchema,
        )
        _merge_usage(usage_acc, res.token_usage)
        d = res.data
        chunk_summaries.append(f"[{chunk.get('label', 'Section')}]\n{d.get('executive_summary', '')}")
        merged_notes.extend(d.get("detailed_notes", []))
        merged_points.extend(d.get("key_points", []))
        if d.get("source_grounded_warning"):
            warnings.append(str(d["source_grounded_warning"]))

    if len(chunks) > 6:
        warnings.append(
            f"Document contained {len(chunks)} chunks; processed first 6 chunks ({sum(c.get('token_estimate', 0) for c in chunks[:6])} est. tokens)."
        )

    synthesized_context = "\n\n".join(chunk_summaries)
    # Final executive synthesis over chunk summaries
    synth_built = build_prompt_from_template(
        sum_tpl,
        title=title,
        content=synthesized_context,
        difficulty=difficulty,
        summary_length=summary_length,
        language=language,
    )
    synth_res = provider.generate_structured_json(
        system_instruction=synth_built.system_instruction,
        user_prompt=synth_built.user_prompt,
        response_schema=_SummaryOnlySchema,
    )
    _merge_usage(usage_acc, synth_res.token_usage)

    # Deduplicate key points while preserving order
    seen_pts = set()
    unique_pts: List[str] = []
    for pt in synth_res.data.get("key_points", []) + merged_points:
        key = pt.strip().lower()
        if key and key not in seen_pts:
            seen_pts.add(key)
            unique_pts.append(pt.strip())

    combined_summary = {
        "executive_summary": synth_res.data.get("executive_summary", ""),
        "detailed_notes": merged_notes or synth_res.data.get("detailed_notes", []),
        "key_points": unique_pts[:14],
        "source_grounded_warning": "; ".join(warnings) if warnings else synth_res.data.get("source_grounded_warning"),
    }

    # Build compact grounded text for downstream generators preserving section facts
    rich_context = (
        f"Executive Synthesis:\n{combined_summary['executive_summary']}\n\n"
        f"Chunk Summaries & Section Details:\n{synthesized_context}\n\n"
        f"Source Excerpt:\n{doc.extracted_text[:14000]}"
    )
    return rich_context, combined_summary


def _generate_with_ai(
    db: Session,
    doc: UploadedDocument,
    req: StudyPackGenerateRequest,
    title: str,
    provider: AIProvider,
) -> Dict[str, Any]:
    usage_acc: Dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    context_text, precomputed_summary = _prepare_context_from_chunks(
        doc=doc,
        provider=provider,
        db=db,
        title=title,
        difficulty=req.difficulty,
        summary_length=req.summary_length,
        language=req.language,
        usage_acc=usage_acc,
    )

    if precomputed_summary is not None:
        summary_data = precomputed_summary
    else:
        sum_tpl = _get_default_template(db, "summarization")
        sum_prompt = build_prompt_from_template(
            sum_tpl,
            title=title,
            content=context_text,
            difficulty=req.difficulty,
            summary_length=req.summary_length,
            language=req.language,
        )
        sum_res = provider.generate_structured_json(
            system_instruction=sum_prompt.system_instruction,
            user_prompt=sum_prompt.user_prompt,
            response_schema=_SummaryOnlySchema,
        )
        _merge_usage(usage_acc, sum_res.token_usage)
        summary_data = sum_res.data

    # 2. Key Terms
    kw_tpl = _get_default_template(db, "keyword_extraction")
    kw_prompt = build_prompt_from_template(
        kw_tpl, title=title, content=context_text, difficulty=req.difficulty, language=req.language
    )
    kw_res = provider.generate_structured_json(
        system_instruction=kw_prompt.system_instruction,
        user_prompt=kw_prompt.user_prompt,
        response_schema=_KeyTermsOnlySchema,
    )
    _merge_usage(usage_acc, kw_res.token_usage)

    # 3. MCQs
    mcq_tpl = _get_default_template(db, "mcq_generation")
    mcq_prompt = build_prompt_from_template(
        mcq_tpl,
        title=title,
        content=context_text,
        difficulty=req.difficulty,
        language=req.language,
        count=req.mcq_count,
    )
    mcq_res = provider.generate_structured_json(
        system_instruction=mcq_prompt.system_instruction,
        user_prompt=mcq_prompt.user_prompt,
        response_schema=_MCQsOnlySchema,
    )
    _merge_usage(usage_acc, mcq_res.token_usage)
    mcqs = [_normalize_mcq(m) for m in mcq_res.data.get("mcqs", [])[: req.mcq_count]]

    # 4. Short Answer Questions
    sa_tpl = _get_default_template(db, "short_answer_generation")
    sa_prompt = build_prompt_from_template(
        sa_tpl,
        title=title,
        content=context_text,
        difficulty=req.difficulty,
        language=req.language,
        count=req.short_answer_count,
    )
    sa_res = provider.generate_structured_json(
        system_instruction=sa_prompt.system_instruction,
        user_prompt=sa_prompt.user_prompt,
        response_schema=_ShortAnswersOnlySchema,
    )
    _merge_usage(usage_acc, sa_res.token_usage)

    # 5. Long Answer Questions
    la_tpl = _get_default_template(db, "long_answer_generation")
    la_prompt = build_prompt_from_template(
        la_tpl,
        title=title,
        content=context_text,
        difficulty=req.difficulty,
        language=req.language,
        count=req.long_answer_count,
    )
    la_res = provider.generate_structured_json(
        system_instruction=la_prompt.system_instruction,
        user_prompt=la_prompt.user_prompt,
        response_schema=_LongAnswersOnlySchema,
    )
    _merge_usage(usage_acc, la_res.token_usage)

    # 6. Flashcards
    fc_tpl = _get_default_template(db, "flashcard_generation")
    fc_prompt = build_prompt_from_template(
        fc_tpl,
        title=title,
        content=context_text,
        difficulty=req.difficulty,
        language=req.language,
        count=req.flashcard_count,
    )
    fc_res = provider.generate_structured_json(
        system_instruction=fc_prompt.system_instruction,
        user_prompt=fc_prompt.user_prompt,
        response_schema=_FlashcardsOnlySchema,
    )
    _merge_usage(usage_acc, fc_res.token_usage)

    # 7. Exam Questions + Revision Sheet
    rev_tpl = _get_default_template(db, "revision_sheet_generation")
    rev_prompt = build_prompt_from_template(
        rev_tpl,
        title=title,
        content=context_text,
        difficulty=req.difficulty,
        language=req.language,
    )
    rev_res = provider.generate_structured_json(
        system_instruction=rev_prompt.system_instruction,
        user_prompt=rev_prompt.user_prompt,
        response_schema=_RevisionOnlySchema,
    )
    _merge_usage(usage_acc, rev_res.token_usage)

    return {
        "generation_mode": "ai",
        "model_used": rev_res.model_used or getattr(provider, "model_name", "gemini-3.5-flash-lite"),
        "source_grounded_warning": summary_data.get("source_grounded_warning"),
        "executive_summary": summary_data.get("executive_summary", ""),
        "detailed_notes": summary_data.get("detailed_notes", []),
        "key_points": summary_data.get("key_points", []),
        "key_terms": kw_res.data.get("key_terms", []),
        "mcqs": mcqs,
        "short_answers": sa_res.data.get("short_answers", [])[: req.short_answer_count],
        "long_answers": la_res.data.get("long_answers", [])[: req.long_answer_count],
        "flashcards": fc_res.data.get("flashcards", [])[: req.flashcard_count],
        "exam_questions": rev_res.data.get("exam_questions", []),
        "revision_sheet": rev_res.data.get("revision_sheet", {}),
        "token_usage": usage_acc,
    }


def _extract_sentences(text: str) -> List[str]:
    clean = re.sub(r"\[[^\]]+\]", " ", text)
    raw = re.split(r"(?<=[.!?])\s+|\n+", clean)
    return [s.strip() for s in raw if len(s.strip()) > 35 and not s.strip().startswith("===")]


def _extract_section_blocks(text: str) -> List[Dict[str, str]]:
    blocks = re.split(r"\n(?=\[(?:Page|Slide|Section)[^\]]+\])", text.strip())
    parsed: List[Dict[str, str]] = []
    for b in blocks:
        m = re.match(r"^\[([^\]]+)\]\s*([\s\S]*)$", b.strip())
        if m:
            parsed.append({"label": m.group(1).strip(), "body": m.group(2).strip()})
    if not parsed:
        parsed.append({"label": "Section 1", "body": text.strip()})
    return parsed


def _generate_demo_study_pack(
    doc: UploadedDocument,
    req: StudyPackGenerateRequest,
    title: str,
) -> Dict[str, Any]:
    """
    Clearly labeled DEMO mode generator used only when GEMINI_API_KEY is absent
    and the user explicitly runs in Demo Mode for UI/workflow verification.
    Extracts structured snippets directly from the uploaded document without calling Gemini.
    """
    blocks = _extract_section_blocks(doc.extracted_text)
    sentences = _extract_sentences(doc.extracted_text)
    if not sentences:
        sentences = [doc.extracted_text[:200]]

    # Build executive summary proportional to requested length
    summary_sent_count = {"Short": 2, "Medium": 4, "Detailed": 6}[req.summary_length]
    exec_summary = (
        f"[DEMO MODE – Local Extraction Preview] "
        + " ".join(sentences[:summary_sent_count])
    )
    if req.language == "Hindi":
        exec_summary = (
            "[DEMO MODE – स्थानीय पूर्वावलोकन (Gemini API कुंजी के बिना)] "
            + " ".join(sentences[:summary_sent_count])
        )

    detailed_notes = []
    for i, blk in enumerate(blocks[:6], start=1):
        blk_sents = _extract_sentences(blk["body"])
        heading = blk["body"].split("\n")[0][:70] if blk["body"] else blk["label"]
        detailed_notes.append(
            {
                "topic": heading or f"Topic {i}",
                "source_section": blk["label"],
                "summary": " ".join(blk_sents[:2]) if blk_sents else blk["body"][:220],
                "key_takeaways": blk_sents[1:4] if len(blk_sents) > 1 else [blk["body"][:140]],
            }
        )

    key_points = [s[:180] for s in sentences[:6]]

    # Extract definition-like lines (containing ':' or '-')
    key_terms = []
    for line in doc.extracted_text.splitlines():
        line_clean = line.strip(" -*\t")
        if ":" in line_clean and 8 < len(line_clean) < 240 and not line_clean.startswith("["):
            left, right = line_clean.split(":", 1)
            if 2 <= len(left.split()) <= 6 and len(right.strip()) > 15:
                key_terms.append(
                    {
                        "term": left.strip(),
                        "definition": right.strip()[:220],
                        "context": "Extracted directly from lecture notes (Demo Mode)",
                    }
                )
        if len(key_terms) >= 8:
            break
    if not key_terms:
        key_terms = [
            {
                "term": f"Concept {i+1}",
                "definition": s[:180],
                "context": "Demo extraction",
            }
            for i, s in enumerate(sentences[:4])
        ]

    # Build grounded Demo MCQs from extracted sentences/terms
    mcqs = []
    for i in range(req.mcq_count):
        term_item = key_terms[i % len(key_terms)]
        other_defs = [t["definition"][:95] for j, t in enumerate(key_terms) if j != (i % len(key_terms))]
        while len(other_defs) < 3:
            other_defs.append(f"Unrelated concept distractor #{len(other_defs) + 1} not supported for {term_item['term']}")
        correct = term_item["definition"][:95]
        options = [correct] + other_defs[:3]
        # Deterministic rotation so correct answer isn't always index 0
        shift = i % 4
        options = options[shift:] + options[:shift]
        mcqs.append(
            {
                "question": f"[Demo] According to '{title}', which statement best describes '{term_item['term']}'?",
                "options": options,
                "correct_answer": correct,
                "explanation": f"Source notes define {term_item['term']} as: {term_item['definition'][:160]}",
                "difficulty": req.difficulty,
                "source_reference": blocks[i % len(blocks)]["label"],
            }
        )

    short_answers = []
    for i in range(req.short_answer_count):
        term_item = key_terms[i % len(key_terms)]
        short_answers.append(
            {
                "question": f"[Demo] Briefly explain '{term_item['term']}' as covered in the lecture.",
                "correct_answer": term_item["definition"],
                "explanation": "Demo rubric: Student answer should capture the core definition from the source notes.",
                "difficulty": req.difficulty,
                "source_reference": blocks[i % len(blocks)]["label"],
            }
        )

    long_answers = []
    for i in range(req.long_answer_count):
        blk = blocks[i % len(blocks)]
        blk_sents = _extract_sentences(blk["body"])
        long_answers.append(
            {
                "question": f"[Demo] Discuss the key concepts presented in {blk['label']}.",
                "correct_answer": " ".join(blk_sents[:4]) if blk_sents else blk["body"][:350],
                "explanation": "Demo rubric: Cover main mechanisms, examples, and definitions from the section.",
                "difficulty": req.difficulty,
                "source_reference": blk["label"],
            }
        )

    flashcards = []
    for i in range(req.flashcard_count):
        if i < len(key_terms):
            t = key_terms[i]
            front = f"{t['term']}"
            back = t["definition"]
            topic = title
        else:
            s = sentences[i % len(sentences)]
            front = f"Key Fact #{i + 1} from {blocks[i % len(blocks)]['label']}"
            back = s[:200]
            topic = blocks[i % len(blocks)]["label"]
        flashcards.append({"front": front, "back": back, "topic": topic})

    exam_questions = [
        {
            "question": f"[Demo] Explain {t['term']} and its significance in {title}.",
            "marks_weight": "5 Marks",
            "focus_area": t.get("context") or "Core Concepts",
            "answer_outline": t["definition"],
            "difficulty": req.difficulty,
        }
        for t in key_terms[:4]
    ]

    revision_sheet = {
        "core_concepts": key_points[:5],
        "formulas_or_frameworks": [t["term"] + ": " + t["definition"][:90] for t in key_terms[:4]],
        "common_pitfalls": [
            "Avoid confusing closely related terms listed in Key Terms.",
            "Remember to run with a valid GEMINI_API_KEY for full AI synthesis.",
        ],
        "quick_checklist": [f"Reviewed {blk['label']}" for blk in blocks[:5]],
    }

    return {
        "generation_mode": "demo",
        "model_used": "demo-local-extractor",
        "source_grounded_warning": (
            "DEMO MODE OUTPUT: Generated deterministically from your uploaded document without calling Gemini AI. "
            "Add GEMINI_API_KEY in StudyMateAI/.env to generate full AI-synthesized study packs."
        ),
        "executive_summary": exec_summary,
        "detailed_notes": detailed_notes,
        "key_points": key_points,
        "key_terms": key_terms,
        "mcqs": mcqs,
        "short_answers": short_answers,
        "long_answers": long_answers,
        "flashcards": flashcards,
        "exam_questions": exam_questions,
        "revision_sheet": revision_sheet,
        "token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def create_study_pack(
    db: Session,
    user_id: int,
    doc: UploadedDocument,
    req: StudyPackGenerateRequest,
    provider: Optional[AIProvider] = None,
) -> StudyPack:
    ai = provider or get_ai_provider()
    title = (req.title or doc.original_filename.rsplit(".", 1)[0]).strip() or "Untitled Study Pack"

    if req.use_demo_mode or not ai.is_configured():
        if not req.use_demo_mode and not ai.is_configured():
            raise AIProviderError(
                "GEMINI_API_KEY is not configured. Add GEMINI_API_KEY to StudyMateAI/.env, "
                "or enable Demo Mode in the generator to test the workflow locally.",
                code="missing_api_key",
            )
        payload = _generate_demo_study_pack(doc, req, title)
    else:
        payload = _generate_with_ai(db, doc, req, title, ai)

    pack = StudyPack(
        user_id=user_id,
        document_id=doc.id,
        title=title,
        language=req.language,
        difficulty=req.difficulty,
        summary_length=req.summary_length,
        generation_mode=payload["generation_mode"],
        model_used=payload["model_used"],
        source_grounded_warning=payload.get("source_grounded_warning"),
        key_points_json=payload["key_points"],
        key_terms_json=payload["key_terms"],
        exam_questions_json=payload["exam_questions"],
        revision_sheet_json=payload["revision_sheet"],
        token_usage_json=payload["token_usage"],
    )
    db.add(pack)
    db.flush()

    summary_row = GeneratedSummary(
        study_pack_id=pack.id,
        executive_summary=payload["executive_summary"],
        detailed_notes_json=payload["detailed_notes"],
    )
    db.add(summary_row)

    order_counter = 0
    for q_type, key in [
        ("mcq", "mcqs"),
        ("short_answer", "short_answers"),
        ("long_answer", "long_answers"),
    ]:
        for item in payload[key]:
            order_counter += 1
            db.add(
                Question(
                    study_pack_id=pack.id,
                    question_type=q_type,
                    question_text=item["question"],
                    options_json=item.get("options"),
                    correct_answer=item["correct_answer"],
                    explanation=item.get("explanation", ""),
                    difficulty=item.get("difficulty", req.difficulty),
                    source_reference=item.get("source_reference"),
                    order_index=order_counter,
                )
            )

    for idx, fc in enumerate(payload["flashcards"], start=1):
        db.add(
            Flashcard(
                study_pack_id=pack.id,
                front=fc["front"],
                back=fc["back"],
                topic=fc.get("topic"),
                status="new",
                order_index=idx,
            )
        )

    db.commit()
    db.refresh(pack)
    return pack
