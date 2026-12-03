import json
import pytest
from app.models.db_models import PromptTemplate
from app.models.schemas import AIShortLongItem, ExamQuestionItem
from app.services.ai_provider import _parse_json_for_schema, extract_json_object
from app.services.evaluation import evaluate_output
from app.services.prompts.builder import build_prompt_from_template
from app.services.study_pack_generator import _FlashcardsOnlySchema, _RevisionOnlySchema


def test_extract_json_object_handles_fences_and_surrounding_text():
    raw = 'Here is your output:\n```json\n{"executive_summary": "Gradient descent minimizes loss."}\n```\nDone.'
    parsed = extract_json_object(raw)
    assert parsed["executive_summary"] == "Gradient descent minimizes loss."


def test_extract_json_object_rejects_non_object():
    with pytest.raises(ValueError):
        extract_json_object('["not", "an", "object"]')
    with pytest.raises(json.JSONDecodeError):
        extract_json_object("completely invalid text")


def test_evaluation_framework_detects_duplicates_and_claim_warnings():
    source = "Supervised learning uses labeled data (X, y). Gradient descent updates parameters."
    output = {
        "mcqs": [
            {
                "question": "What does supervised learning use?",
                "options": ["Labeled data", "Unlabeled data", "Rewards", "Random noise"],
                "correct_answer": "Labeled data",
                "explanation": "Supervised learning trains on labeled pairs.",
            },
            {
                "question": "What does supervised learning use?",
                "options": ["Labeled data", "Unlabeled data", "Rewards", "Random noise"],
                "correct_answer": "Labeled data",
                "explanation": "Duplicate stem check with 99.7% extra figure and NASA acronym.",
            },
        ]
    }
    metrics = evaluate_output(
        task_type="mcq_generation",
        source_text=source,
        output_data=output,
        valid_json=True,
        latency_ms=120.5,
        token_usage={"prompt_tokens": 50, "completion_tokens": 80, "total_tokens": 130},
    )
    assert metrics["valid_json"] is True
    assert metrics["duplicate_items_detected"] == 1
    assert metrics["answer_completeness_pct"] == 100.0
    assert len(metrics["unsupported_claim_warnings"]) >= 1


def test_all_prompt_templates_render_with_braces(test_db_session):
    db, _ = test_db_session
    templates = db.query(PromptTemplate).all()
    assert len(templates) == 14
    for tpl in templates:
        built = build_prompt_from_template(
            tpl,
            title="LaTeX & Code Lecture",
            content="Formula: sum_{i=1}^{n} x_i and dict = {'key': 'val'}",
            difficulty="Advanced",
            summary_length="Detailed",
            language="English",
            count=5,
        )
        assert "LaTeX & Code Lecture" in built.user_prompt
        assert "sum_{i=1}^{n}" in built.user_prompt


def test_parse_json_for_schema_wraps_single_field_list():
    raw = '```json\n[{"front": "Gradient Descent", "back": "Optimizes weights iteratively."}]\n```'
    parsed = _parse_json_for_schema(raw, _FlashcardsOnlySchema)
    assert parsed == {
        "flashcards": [{"front": "Gradient Descent", "back": "Optimizes weights iteratively."}]
    }
    with pytest.raises(ValueError):
        _parse_json_for_schema(raw, _RevisionOnlySchema)


def test_schema_coerces_bullet_lists_to_strings():
    exam_item = ExamQuestionItem(
        question="Compare supervised and unsupervised learning.",
        marks_weight="10 Marks",
        focus_area="Learning Paradigms",
        answer_outline=["Define both paradigms", "Provide concrete examples"],
    )
    assert exam_item.answer_outline == "• Define both paradigms\n• Provide concrete examples"

    short_item = AIShortLongItem(
        question="What is backpropagation?",
        correct_answer=["Computes gradients via chain rule"],
        explanation=["Propagates loss backward through layers", "Updates parameters with optimizer"],
    )
    assert short_item.correct_answer == "• Computes gradients via chain rule"
    assert "• Propagates loss backward through layers" in short_item.explanation
