import json
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session

from app.models.db_models import PromptEvaluation, PromptTemplate
from app.services.ai_provider import AIProvider, AIProviderError, get_ai_provider
from app.services.prompts.builder import build_prompt_from_template


STOPWORDS: Set[str] = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "have", "has", "had", "into", "onto", "upon", "about", "which", "when",
    "where", "what", "who", "how", "why", "can", "could", "will", "would",
    "should", "may", "might", "must", "their", "there", "these", "those",
    "they", "them", "been", "being", "than", "then", "also", "such", "more",
    "most", "some", "each", "only", "used", "using", "based", "between",
    "through", "during", "within", "without", "because", "while", "other",
}


def _tokenize(text: str) -> List[str]:
    return [
        w.lower()
        for w in re.findall(r"[A-Za-z0-9_]{3,}", text or "")
        if w.lower() not in STOPWORDS
    ]


def _extract_top_source_concepts(source_text: str, limit: int = 12) -> List[str]:
    freq: Dict[str, int] = {}
    for tok in _tokenize(source_text):
        if tok.isdigit():
            continue
        freq[tok] = freq.get(tok, 0) + 1
    ranked = sorted(freq.items(), key=lambda x: (-x[1], -len(x[0])))
    return [term for term, _ in ranked[:limit]]


def _flatten_strings(obj: Any) -> List[str]:
    out: List[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_flatten_strings(item))
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_flatten_strings(v))
    return out


def evaluate_output(
    *,
    task_type: str,
    source_text: str,
    output_data: Dict[str, Any],
    valid_json: bool,
    latency_ms: float,
    token_usage: Dict[str, int],
) -> Dict[str, Any]:
    """
    Deterministic, transparent evaluation framework using measurable checks and
    explicitly labeled heuristic indicators (never fabricated accuracy claims).
    """
    output_blob = " ".join(_flatten_strings(output_data))
    source_tokens = set(_tokenize(source_text))
    output_tokens = _tokenize(output_blob)
    output_token_set = set(output_tokens)

    # 1. Source Relevance (Heuristic Token Overlap)
    if output_token_set and source_tokens:
        overlap_count = len(output_token_set & source_tokens)
        relevance_heuristic = round(min(100.0, (overlap_count / len(output_token_set)) * 100.0), 1)
    else:
        relevance_heuristic = 0.0

    # 2. Concept Coverage (Heuristic Top-Term Recall)
    top_concepts = _extract_top_source_concepts(source_text, limit=12)
    if top_concepts:
        covered = [c for c in top_concepts if c in output_token_set]
        coverage_heuristic = round((len(covered) / len(top_concepts)) * 100.0, 1)
    else:
        covered = []
        coverage_heuristic = 0.0

    # 3. Duplicate Detection
    stems: List[str] = []
    if task_type in {"mcq_generation", "short_answer_generation", "long_answer_generation"}:
        key = {"mcq_generation": "mcqs", "short_answer_generation": "short_answers", "long_answer_generation": "long_answers"}[task_type]
        for item in output_data.get(key, []) if isinstance(output_data.get(key), list) else []:
            if isinstance(item, dict) and item.get("question"):
                stems.append(re.sub(r"\W+", " ", str(item["question"]).lower()).strip())
    elif task_type == "flashcard_generation":
        for item in output_data.get("flashcards", []) if isinstance(output_data.get("flashcards"), list) else []:
            if isinstance(item, dict) and item.get("front"):
                stems.append(re.sub(r"\W+", " ", str(item["front"]).lower()).strip())
    elif task_type == "keyword_extraction":
        for item in output_data.get("key_terms", []) if isinstance(output_data.get("key_terms"), list) else []:
            if isinstance(item, dict) and item.get("term"):
                stems.append(re.sub(r"\W+", " ", str(item["term"]).lower()).strip())

    duplicate_count = max(0, len(stems) - len(set(stems)))

    # 4. Answer Completeness Check
    completeness_issues: List[str] = []
    items_checked = 0
    complete_items = 0

    if task_type == "mcq_generation":
        items = output_data.get("mcqs") or []
        for idx, q in enumerate(items, 1):
            items_checked += 1
            opts = q.get("options") if isinstance(q, dict) else None
            ans = q.get("correct_answer") if isinstance(q, dict) else None
            exp = q.get("explanation") if isinstance(q, dict) else None
            if (
                isinstance(opts, list)
                and len(opts) == 4
                and ans in opts
                and isinstance(exp, str)
                and len(exp.strip()) >= 10
            ):
                complete_items += 1
            else:
                completeness_issues.append(f"MCQ #{idx} missing 4 valid options, exact answer match, or explanation.")
    elif task_type in {"short_answer_generation", "long_answer_generation"}:
        key = "short_answers" if task_type == "short_answer_generation" else "long_answers"
        items = output_data.get(key) or []
        for idx, q in enumerate(items, 1):
            items_checked += 1
            if isinstance(q, dict) and len(str(q.get("question", "")).strip()) > 8 and len(str(q.get("correct_answer", "")).strip()) > 15:
                complete_items += 1
            else:
                completeness_issues.append(f"Question #{idx} has incomplete prompt or answer.")
    elif task_type == "flashcard_generation":
        items = output_data.get("flashcards") or []
        for idx, c in enumerate(items, 1):
            items_checked += 1
            if isinstance(c, dict) and len(str(c.get("front", "")).strip()) > 3 and len(str(c.get("back", "")).strip()) > 8:
                complete_items += 1
            else:
                completeness_issues.append(f"Flashcard #{idx} missing front/back content.")
    elif task_type == "keyword_extraction":
        items = output_data.get("key_terms") or []
        for idx, t in enumerate(items, 1):
            items_checked += 1
            if isinstance(t, dict) and t.get("term") and len(str(t.get("definition", "")).strip()) > 10:
                complete_items += 1
            else:
                completeness_issues.append(f"Term #{idx} missing definition.")
    elif task_type == "summarization":
        items_checked = 3
        if len(str(output_data.get("executive_summary", "")).strip()) > 30:
            complete_items += 1
        else:
            completeness_issues.append("Executive summary is too short or missing.")
        if isinstance(output_data.get("detailed_notes"), list) and len(output_data["detailed_notes"]) > 0:
            complete_items += 1
        else:
            completeness_issues.append("Detailed topic-wise notes missing.")
        if isinstance(output_data.get("key_points"), list) and len(output_data["key_points"]) > 0:
            complete_items += 1
        else:
            completeness_issues.append("Key points list missing.")
    else:
        items_checked = 2
        if isinstance(output_data.get("exam_questions"), list) and len(output_data["exam_questions"]) > 0:
            complete_items += 1
        else:
            completeness_issues.append("Exam questions missing.")
        if isinstance(output_data.get("revision_sheet"), dict) and output_data["revision_sheet"]:
            complete_items += 1
        else:
            completeness_issues.append("Revision sheet missing.")

    completeness_rate = round((complete_items / items_checked) * 100.0, 1) if items_checked else 0.0

    # 5. Unsupported Factual Claim Warnings (numbers or capitalized multi-char entities absent in source)
    source_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", source_text))
    output_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", output_blob))
    novel_numbers = sorted(output_numbers - source_numbers)

    source_acronyms = set(re.findall(r"\b[A-Z]{2,6}\b", source_text))
    output_acronyms = set(re.findall(r"\b[A-Z]{2,6}\b", output_blob)) - {"JSON", "MCQ", "DEMO"}
    novel_acronyms = sorted(output_acronyms - source_acronyms)

    claim_warnings: List[str] = []
    if novel_numbers:
        claim_warnings.append(
            f"Numbers in output not found in source text: {', '.join(novel_numbers[:6])}"
        )
    if novel_acronyms:
        claim_warnings.append(
            f"Acronyms in output not found in source text: {', '.join(novel_acronyms[:6])}"
        )

    return {
        "valid_json": valid_json,
        "latency_ms": round(latency_ms, 2),
        "token_usage": token_usage or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "source_relevance_heuristic_pct": relevance_heuristic,
        "concept_coverage_heuristic_pct": coverage_heuristic,
        "covered_source_terms": covered,
        "duplicate_items_detected": duplicate_count,
        "answer_completeness_pct": completeness_rate,
        "completeness_issues": completeness_issues,
        "unsupported_claim_warnings": claim_warnings,
        "metric_disclaimer": "Relevance and coverage are lexical overlap heuristics; latency, tokens, JSON validity, and duplicates are directly measured.",
    }


def _demo_prompt_output(task_type: str, title: str, content: str, template_version: str) -> Dict[str, Any]:
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", content) if len(s.strip()) > 25]
    if not sents:
        sents = [content[:180]]
    concepts = _extract_top_source_concepts(content, limit=6)
    tag = f"[Demo:{template_version}]"

    if task_type == "summarization":
        return {
            "executive_summary": f"{tag} Summary of {title}: " + " ".join(sents[:3]),
            "detailed_notes": [
                {
                    "topic": f"Core Theme ({concepts[0] if concepts else 'Overview'})",
                    "source_section": "Sample Excerpt",
                    "summary": " ".join(sents[:2]),
                    "key_takeaways": sents[:2],
                }
            ],
            "key_points": sents[:4],
            "source_grounded_warning": "DEMO MODE output (no Gemini API call made).",
        }
    if task_type == "keyword_extraction":
        return {
            "key_terms": [
                {
                    "term": c.capitalize(),
                    "definition": next((s for s in sents if c in s.lower()), sents[0])[:180],
                    "context": f"Extracted in {tag}",
                }
                for c in concepts[:5]
            ]
        }
    if task_type == "mcq_generation":
        return {
            "mcqs": [
                {
                    "question": f"{tag} Which concept is directly emphasized in '{title}'?",
                    "options": [
                        concepts[0].capitalize() if concepts else "Primary Topic",
                        "Unrelated Quantum Gravitation",
                        "Medieval Guild Economics",
                        "Plate Tectonic Subduction",
                    ],
                    "correct_answer": concepts[0].capitalize() if concepts else "Primary Topic",
                    "explanation": f"Source excerpt directly discusses {concepts[0] if concepts else 'this topic'}.",
                    "difficulty": "Intermediate",
                    "source_reference": "Sample Excerpt",
                }
            ]
        }
    if task_type == "short_answer_generation":
        return {
            "short_answers": [
                {
                    "question": f"{tag} Explain the significance of {concepts[0] if concepts else title} in the provided notes.",
                    "correct_answer": sents[0][:220],
                    "explanation": "Matches the primary statement in the provided excerpt.",
                    "difficulty": "Intermediate",
                    "source_reference": "Sample Excerpt",
                }
            ]
        }
    if task_type == "long_answer_generation":
        return {
            "long_answers": [
                {
                    "question": f"{tag} Synthesize the main concepts covered in {title}.",
                    "correct_answer": " ".join(sents[:4]),
                    "explanation": "Evaluates synthesis of core ideas from the excerpt.",
                    "difficulty": "Intermediate",
                    "source_reference": "Sample Excerpt",
                }
            ]
        }
    if task_type == "flashcard_generation":
        return {
            "flashcards": [
                {
                    "front": f"{tag} Define '{c.capitalize()}' in the context of {title}.",
                    "back": next((s for s in sents if c in s.lower()), sents[0])[:180],
                    "topic": title,
                }
                for c in concepts[:4]
            ]
        }
    return {
        "exam_questions": [
            {
                "question": f"{tag} Discuss the core mechanism described in {title}.",
                "marks_weight": "5 Marks",
                "focus_area": concepts[0] if concepts else "Core Topic",
                "answer_outline": sents[0][:200],
                "difficulty": "Intermediate",
            }
        ],
        "revision_sheet": {
            "core_concepts": sents[:3],
            "formulas_or_frameworks": [f"Key concept: {c}" for c in concepts[:3]],
            "common_pitfalls": ["Run with GEMINI_API_KEY configured for real LLM comparison."],
            "quick_checklist": ["Verified sample excerpt concepts"],
        },
    }


def _run_single_template(
    *,
    template: PromptTemplate,
    title: str,
    content: str,
    difficulty: str,
    language: str,
    provider: AIProvider,
) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    built = build_prompt_from_template(
        template,
        title=title,
        content=content[:12000],
        difficulty=difficulty,
        summary_length="Medium",
        language=language,
        count=4,
    )

    if not provider.is_configured():
        t0 = time.perf_counter()
        out = _demo_prompt_output(template.task_type, title, content, template.version)
        elapsed = (time.perf_counter() - t0) * 1000
        metrics = evaluate_output(
            task_type=template.task_type,
            source_text=content,
            output_data=out,
            valid_json=True,
            latency_ms=elapsed,
            token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )
        return out, metrics, "demo"

    t0 = time.perf_counter()
    try:
        res = provider.generate_structured_json(
            system_instruction=built.system_instruction,
            user_prompt=built.user_prompt,
            response_schema=None,
            temperature=0.25,
        )
        metrics = evaluate_output(
            task_type=template.task_type,
            source_text=content,
            output_data=res.data,
            valid_json=True,
            latency_ms=res.latency_ms,
            token_usage=res.token_usage,
        )
        return res.data, metrics, "ai"
    except AIProviderError as exc:
        if exc.code in {"missing_api_key", "invalid_api_key", "model_not_found", "rate_limit", "service_unavailable", "timeout", "api_failure"}:
            raise
        elapsed = (time.perf_counter() - t0) * 1000
        err_data = {"error": exc.message, "code": exc.code}
        metrics = evaluate_output(
            task_type=template.task_type,
            source_text=content,
            output_data={},
            valid_json=False,
            latency_ms=elapsed,
            token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )
        return err_data, metrics, "ai"


def compare_prompt_templates(
    db: Session,
    *,
    user_id: int,
    template_a: PromptTemplate,
    template_b: PromptTemplate,
    sample_title: str,
    sample_content: str,
    difficulty: str,
    language: str,
    save_record: bool = True,
    notes: Optional[str] = None,
    provider: Optional[AIProvider] = None,
) -> PromptEvaluation:
    ai = provider or get_ai_provider()

    out_a, metrics_a, mode_a = _run_single_template(
        template=template_a,
        title=sample_title,
        content=sample_content,
        difficulty=difficulty,
        language=language,
        provider=ai,
    )
    out_b, metrics_b, mode_b = _run_single_template(
        template=template_b,
        title=sample_title,
        content=sample_content,
        difficulty=difficulty,
        language=language,
        provider=ai,
    )

    gen_mode = "ai" if (mode_a == "ai" or mode_b == "ai") else "demo"
    evaluation = PromptEvaluation(
        user_id=user_id,
        task_type=template_a.task_type,
        template_a_id=template_a.id,
        template_b_id=template_b.id,
        template_a_label=f"{template_a.name} ({template_a.version})",
        template_b_label=f"{template_b.name} ({template_b.version})",
        sample_title=sample_title,
        sample_content=sample_content,
        generation_mode=gen_mode,
        output_a_json=out_a,
        output_b_json=out_b,
        metrics_a_json=metrics_a,
        metrics_b_json=metrics_b,
        notes=notes,
    )
    if save_record:
        db.add(evaluation)
        db.commit()
        db.refresh(evaluation)
    else:
        # Populate transient fields for response serialization
        from datetime import datetime, timezone
        evaluation.id = 0
        evaluation.created_at = datetime.now(timezone.utc)
    return evaluation
