from concurrent.futures import ThreadPoolExecutor, as_completed
import re
from typing import Any, Callable, Dict, List, Optional, Tuple, Type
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
    ExamQuestionItem,
    KeyTermItem,
    RevisionSheetData,
    StudyPackGenerateRequest,
    TopicNoteItem,
)
from app.config import settings
from app.services.ai_provider import AIProvider, AIProviderError, get_ai_provider
from app.services.prompts.builder import BuiltPrompt, build_prompt_from_template

ProgressCallback = Optional[Callable[[int, str], None]]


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


def _report(progress_cb: ProgressCallback, pct: int, message: str) -> None:
    if progress_cb is not None:
        try:
            progress_cb(pct, message)
        except Exception:
            pass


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


def _coalesce_chunks(
    chunks: List[Dict[str, Any]],
    max_macro_chunks: int = 6,
    max_chars_per_macro: int = 45000,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """
    Preserve full-document coverage for arbitrarily long documents.
    If chunk count exceeds max_macro_chunks, group contiguous chunks evenly into
    macro-chunks bounded by max_chars_per_macro instead of truncating trailing pages.
    """
    if len(chunks) <= max_macro_chunks:
        out: List[Dict[str, Any]] = []
        trimmed = False
        for ch in chunks:
            txt = ch.get("text", "")
            if len(txt) > max_chars_per_macro:
                txt = txt[:max_chars_per_macro]
                trimmed = True
            out.append({"label": ch.get("label", "Section"), "text": txt})
        warn = (
            "One or more oversized document chunks were trimmed to stay within safe model token limits."
            if trimmed
            else None
        )
        return out, warn

    # Group chunks evenly into max_macro_chunks contiguous buckets
    macro_chunks: List[Dict[str, Any]] = []
    n = len(chunks)
    trimmed_sections = 0
    for i in range(max_macro_chunks):
        start_idx = (i * n) // max_macro_chunks
        end_idx = ((i + 1) * n) // max_macro_chunks
        group = chunks[start_idx:end_idx]
        if not group:
            continue
        first_label = group[0].get("label", f"Chunk {start_idx + 1}")
        last_label = group[-1].get("label", f"Chunk {end_idx}")
        label = first_label if len(group) == 1 else f"{first_label} ... {last_label}"

        combined = "\n\n".join(c.get("text", "") for c in group).strip()
        if len(combined) > max_chars_per_macro:
            # Sample start & end within oversized macro-chunk rather than dropping later sections completely
            half = (max_chars_per_macro - 40) // 2
            combined = combined[:half] + "\n\n[...middle excerpt condensed...]\n\n" + combined[-half:]
            trimmed_sections += 1
        macro_chunks.append({"label": label, "text": combined})

    note = (
        f"Long document ({n} chunks) was grouped into {len(macro_chunks)} full-document sections for processing"
        + (f" ({trimmed_sections} dense sections condensed to fit token limits)." if trimmed_sections else ".")
    )
    return macro_chunks, note


def _sample_balanced_excerpts(macro_chunks: List[Dict[str, Any]], max_total_chars: int = 14000) -> str:
    """Take proportional source excerpts from every macro-chunk (start, middle, end)."""
    if not macro_chunks:
        return ""
    per_chunk = max(600, max_total_chars // len(macro_chunks))
    parts: List[str] = []
    for mc in macro_chunks:
        txt = mc.get("text", "")
        snippet = txt[:per_chunk]
        parts.append(f"[{mc.get('label', 'Section')}]\n{snippet}")
    return "\n\n".join(parts)[:max_total_chars]


def _sample_evenly(items: List[Any], count: int) -> List[Any]:
    if len(items) <= count:
        return items
    if count <= 1:
        return [items[0]]
    return [items[(i * (len(items) - 1)) // (count - 1)] for i in range(count)]


def _prepare_context_from_chunks(
    doc: UploadedDocument,
    provider: AIProvider,
    db: Session,
    title: str,
    difficulty: str,
    summary_length: str,
    language: str,
    usage_acc: Dict[str, int],
    progress_cb: ProgressCallback = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """
    If document fits in a single chunk, return text directly.
    If multi-chunk, map-summarize all chunks (grouped cleanly for very long docs) concurrently,
    then synthesize a unified summary and cross-document context.
    """
    chunks = doc.chunks_json or []
    if len(chunks) <= 1:
        _report(progress_cb, 20, "Preparing document content for AI generation...")
        return doc.extracted_text[:28000], None

    macro_chunks, coalescing_note = _coalesce_chunks(chunks)
    total_mc = len(macro_chunks)
    _report(progress_cb, 15, f"Analyzing long document across {total_mc} sections...")

    # Build all chunk prompts on the calling thread (never share SQLAlchemy Session across threads)
    sum_tpl = _get_default_template(db, "summarization")
    chunk_prompts: List[Tuple[int, str, BuiltPrompt]] = []
    for idx, mc in enumerate(macro_chunks):
        built = build_prompt_from_template(
            sum_tpl,
            title=f"{title} ({mc['label']})",
            content=mc["text"],
            difficulty=difficulty,
            summary_length="Medium",
            language=language,
        )
        chunk_prompts.append((idx, mc["label"], built))

    # Map phase: summarize macro-chunks with bounded concurrency to avoid overloading Gemini
    ordered_results: Dict[int, Any] = {}
    completed_count = 0
    max_workers = max(1, min(settings.AI_MAX_CONCURRENT_REQUESTS, total_mc))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(
                provider.generate_structured_json,
                system_instruction=built.system_instruction,
                user_prompt=built.user_prompt,
                response_schema=_SummaryOnlySchema,
            ): (idx, label)
            for idx, label, built in chunk_prompts
        }
        for future in as_completed(future_map):
            idx, label = future_map[future]
            res = future.result()
            ordered_results[idx] = (label, res)
            completed_count += 1
            pct = 15 + int((completed_count / total_mc) * 40)  # 15% -> 55%
            _report(progress_cb, pct, f"Summarized section {completed_count} of {total_mc} ({label[:40]})...")

    chunk_summaries: List[str] = []
    merged_notes: List[Dict[str, Any]] = []
    merged_points: List[str] = []
    warnings: List[str] = [coalescing_note] if coalescing_note else []

    for idx in range(total_mc):
        label, res = ordered_results[idx]
        _merge_usage(usage_acc, res.token_usage)
        d = res.data
        chunk_summaries.append(f"[{label}]\n{d.get('executive_summary', '')}")
        merged_notes.extend(d.get("detailed_notes", []))
        merged_points.extend(d.get("key_points", []))
        if d.get("source_grounded_warning"):
            warnings.append(str(d["source_grounded_warning"]))

    _report(progress_cb, 60, "Synthesizing unified cross-document executive summary...")
    synthesized_context = "\n\n".join(chunk_summaries)
    synth_built = build_prompt_from_template(
        sum_tpl,
        title=title,
        content=synthesized_context[:32000],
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

    seen_pts = set()
    unique_pts: List[str] = []
    for pt in synth_res.data.get("key_points", []) + merged_points:
        key = pt.strip().lower()
        if key and key not in seen_pts:
            seen_pts.add(key)
            unique_pts.append(pt.strip())

    # Deduplicate warning fragments
    unique_warnings = list(dict.fromkeys(w for w in warnings if w))
    combined_summary = {
        "executive_summary": synth_res.data.get("executive_summary", ""),
        "detailed_notes": merged_notes or synth_res.data.get("detailed_notes", []),
        "key_points": unique_pts[:18],
        "source_grounded_warning": "; ".join(unique_warnings)
        if unique_warnings
        else synth_res.data.get("source_grounded_warning"),
    }

    balanced_excerpt = _sample_balanced_excerpts(macro_chunks, max_total_chars=14000)
    rich_context = (
        f"Executive Synthesis:\n{combined_summary['executive_summary']}\n\n"
        f"Section Summaries Across Entire Document:\n{synthesized_context[:16000]}\n\n"
        f"Balanced Source Excerpts (Start, Middle, End):\n{balanced_excerpt}"
    )
    return rich_context, combined_summary


def _generate_with_ai(
    db: Session,
    doc: UploadedDocument,
    req: StudyPackGenerateRequest,
    title: str,
    provider: AIProvider,
    progress_cb: ProgressCallback = None,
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
        progress_cb=progress_cb,
    )

    if precomputed_summary is not None:
        summary_data = precomputed_summary
    else:
        _report(progress_cb, 35, "Generating executive summary and topic-wise notes...")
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

    # Build all 6 downstream prompts on the calling thread before parallel dispatch
    _report(progress_cb, 65, "Generating key terms, MCQs, short/long questions, flashcards, and revision sheet...")
    task_specs: List[Tuple[str, BuiltPrompt, Type[BaseModel], str]] = [
        (
            "key_terms",
            build_prompt_from_template(
                _get_default_template(db, "keyword_extraction"),
                title=title,
                content=context_text,
                difficulty=req.difficulty,
                language=req.language,
            ),
            _KeyTermsOnlySchema,
            "key terms",
        ),
        (
            "mcqs",
            build_prompt_from_template(
                _get_default_template(db, "mcq_generation"),
                title=title,
                content=context_text,
                difficulty=req.difficulty,
                language=req.language,
                count=req.mcq_count,
            ),
            _MCQsOnlySchema,
            "MCQs",
        ),
        (
            "short_answers",
            build_prompt_from_template(
                _get_default_template(db, "short_answer_generation"),
                title=title,
                content=context_text,
                difficulty=req.difficulty,
                language=req.language,
                count=req.short_answer_count,
            ),
            _ShortAnswersOnlySchema,
            "short-answer questions",
        ),
        (
            "long_answers",
            build_prompt_from_template(
                _get_default_template(db, "long_answer_generation"),
                title=title,
                content=context_text,
                difficulty=req.difficulty,
                language=req.language,
                count=req.long_answer_count,
            ),
            _LongAnswersOnlySchema,
            "long-answer questions",
        ),
        (
            "flashcards",
            build_prompt_from_template(
                _get_default_template(db, "flashcard_generation"),
                title=title,
                content=context_text,
                difficulty=req.difficulty,
                language=req.language,
                count=req.flashcard_count,
            ),
            _FlashcardsOnlySchema,
            "flashcards",
        ),
        (
            "revision",
            build_prompt_from_template(
                _get_default_template(db, "revision_sheet_generation"),
                title=title,
                content=context_text,
                difficulty=req.difficulty,
                language=req.language,
            ),
            _RevisionOnlySchema,
            "exam questions & revision sheet",
        ),
    ]

    task_results: Dict[str, Any] = {}
    done_tasks = 0
    downstream_workers = max(1, min(settings.AI_MAX_CONCURRENT_REQUESTS, len(task_specs)))
    with ThreadPoolExecutor(max_workers=downstream_workers) as pool:
        futures = {
            pool.submit(
                provider.generate_structured_json,
                system_instruction=prompt.system_instruction,
                user_prompt=prompt.user_prompt,
                response_schema=schema,
            ): (key, label)
            for key, prompt, schema, label in task_specs
        }
        for future in as_completed(futures):
            key, label = futures[future]
            res = future.result()
            task_results[key] = res
            done_tasks += 1
            pct = 65 + int((done_tasks / len(task_specs)) * 28)  # 65% -> 93%
            _report(progress_cb, pct, f"Generated {label} ({done_tasks}/{len(task_specs)})...")

    for res in task_results.values():
        _merge_usage(usage_acc, res.token_usage)

    kw_res = task_results["key_terms"]
    mcq_res = task_results["mcqs"]
    sa_res = task_results["short_answers"]
    la_res = task_results["long_answers"]
    fc_res = task_results["flashcards"]
    rev_res = task_results["revision"]

    mcqs = [_normalize_mcq(m) for m in mcq_res.data.get("mcqs", [])[: req.mcq_count]]
    models_used = list(dict.fromkeys(r.model_used for r in task_results.values() if r.model_used))
    model_summary = ", ".join(models_used) if models_used else getattr(provider, "model_name", "gemini-3.5-flash-lite")

    return {
        "generation_mode": "ai",
        "model_used": model_summary,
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
    progress_cb: ProgressCallback = None,
) -> Dict[str, Any]:
    """
    Clearly labeled DEMO mode generator used only when GEMINI_API_KEY is absent
    or the user explicitly runs in Demo Mode for UI/workflow verification.
    Samples across the full document without calling Gemini.
    """
    _report(progress_cb, 35, "Building local Demo Mode extraction preview...")
    blocks = _extract_section_blocks(doc.extracted_text)
    sampled_blocks = _sample_evenly(blocks, 8)

    # Collect sentences across sampled blocks so long docs are represented start-to-end
    sentences: List[str] = []
    for blk in sampled_blocks:
        sentences.extend(_extract_sentences(blk["body"])[:4])
    if not sentences:
        sentences = [doc.extracted_text[:200]]

    summary_sent_count = {"Short": 2, "Medium": 4, "Detailed": 6}[req.summary_length]
    exec_summary = (
        f"[DEMO MODE – Local Extraction Preview] "
        + " ".join(_sample_evenly(sentences, summary_sent_count))
    )
    if req.language == "Hindi":
        exec_summary = (
            "[DEMO MODE – स्थानीय पूर्वावलोकन (Gemini API कुंजी के बिना)] "
            + " ".join(_sample_evenly(sentences, summary_sent_count))
        )

    detailed_notes = []
    for i, blk in enumerate(sampled_blocks, start=1):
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

    key_points = [s[:180] for s in _sample_evenly(sentences, 8)]

    key_terms = []
    for blk in sampled_blocks:
        for line in blk["body"].splitlines():
            line_clean = line.strip(" -*\t")
            if ":" in line_clean and 8 < len(line_clean) < 240 and not line_clean.startswith("["):
                left, right = line_clean.split(":", 1)
                if 2 <= len(left.split()) <= 6 and len(right.strip()) > 15:
                    key_terms.append(
                        {
                            "term": left.strip(),
                            "definition": right.strip()[:220],
                            "context": f"{blk['label']} (Demo Mode)",
                        }
                    )
            if len(key_terms) >= 10:
                break
        if len(key_terms) >= 10:
            break
    if not key_terms:
        key_terms = [
            {
                "term": f"Concept {i+1}",
                "definition": s[:180],
                "context": "Demo extraction",
            }
            for i, s in enumerate(_sample_evenly(sentences, 6))
        ]

    mcqs = []
    for i in range(req.mcq_count):
        term_item = key_terms[i % len(key_terms)]
        other_defs = [t["definition"][:95] for j, t in enumerate(key_terms) if j != (i % len(key_terms))]
        while len(other_defs) < 3:
            other_defs.append(f"Unrelated concept distractor #{len(other_defs) + 1} not supported for {term_item['term']}")
        correct = term_item["definition"][:95]
        options = [correct] + other_defs[:3]
        shift = i % 4
        options = options[shift:] + options[:shift]
        mcqs.append(
            {
                "question": f"[Demo] According to '{title}', which statement best describes '{term_item['term']}'?",
                "options": options,
                "correct_answer": correct,
                "explanation": f"Source notes define {term_item['term']} as: {term_item['definition'][:160]}",
                "difficulty": req.difficulty,
                "source_reference": sampled_blocks[i % len(sampled_blocks)]["label"],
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
                "source_reference": sampled_blocks[i % len(sampled_blocks)]["label"],
            }
        )

    long_answers = []
    for i in range(req.long_answer_count):
        blk = sampled_blocks[i % len(sampled_blocks)]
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
            front = f"Key Fact #{i + 1} from {sampled_blocks[i % len(sampled_blocks)]['label']}"
            back = s[:200]
            topic = sampled_blocks[i % len(sampled_blocks)]["label"]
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
        "quick_checklist": [f"Reviewed {blk['label']}" for blk in sampled_blocks[:6]],
    }

    _report(progress_cb, 90, "Finalizing Demo Mode study pack...")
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
    progress_cb: ProgressCallback = None,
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
        payload = _generate_demo_study_pack(doc, req, title, progress_cb=progress_cb)
    else:
        payload = _generate_with_ai(db, doc, req, title, ai, progress_cb=progress_cb)

    _report(progress_cb, 95, "Saving generated study pack to database...")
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
    _report(progress_cb, 100, "Study pack ready!")
    return pack
