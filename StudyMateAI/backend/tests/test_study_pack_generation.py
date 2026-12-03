from unittest.mock import patch
from app.services.ai_provider import AIProvider, AIResponse


class FakeAIProvider(AIProvider):
    @property
    def provider_name(self) -> str:
        return "fake-gemini"

    def is_configured(self) -> bool:
        return True

    def check_model_availability(self):
        return {"configured": True, "available": True, "provider": "fake-gemini", "model": "fake-model", "message": "ok"}

    def generate_structured_json(self, *, system_instruction, user_prompt, response_schema=None, temperature=0.25):
        name = response_schema.__name__ if response_schema else ""
        if "Summary" in name:
            data = {
                "executive_summary": "Machine learning learns patterns from labeled or unlabeled data.",
                "detailed_notes": [
                    {
                        "topic": "Supervised Learning",
                        "source_section": "Section 1",
                        "summary": "Uses labeled input-output pairs.",
                        "key_takeaways": ["Classification predicts categories", "Regression predicts numbers"],
                    }
                ],
                "key_points": ["Supervised learning uses labeled pairs."],
                "source_grounded_warning": None,
            }
        elif "KeyTerms" in name:
            data = {
                "key_terms": [
                    {"term": "Supervised Learning", "definition": "Learning from labeled pairs (X, y).", "context": "Section 1"}
                ]
            }
        elif "MCQs" in name:
            data = {
                "mcqs": [
                    {
                        "question": "Which ML paradigm uses labeled input-output pairs?",
                        "options": ["Supervised Learning", "Unsupervised Learning", "Reinforcement Learning", "Clustering"],
                        "correct_answer": "Supervised Learning",
                        "explanation": "Section 1 defines supervised learning as learning from labeled training data.",
                        "difficulty": "Intermediate",
                        "source_reference": "Section 1",
                    }
                ]
            }
        elif "ShortAnswers" in name:
            data = {
                "short_answers": [
                    {
                        "question": "Define Supervised Learning.",
                        "correct_answer": "An algorithm that learns from labeled input-output pairs (X, y).",
                        "explanation": "Must mention labeled data.",
                        "difficulty": "Intermediate",
                        "source_reference": "Section 1",
                    }
                ]
            }
        elif "LongAnswers" in name:
            data = {
                "long_answers": [
                    {
                        "question": "Compare Supervised, Unsupervised, and Reinforcement Learning.",
                        "correct_answer": "Supervised uses labeled data; unsupervised finds patterns in unlabeled data; RL maximizes cumulative reward.",
                        "explanation": "Covers all three paradigms.",
                        "difficulty": "Intermediate",
                        "source_reference": "Section 1",
                    }
                ]
            }
        elif "Flashcards" in name:
            data = {
                "flashcards": [
                    {"front": "What does PCA stand for?", "back": "Principal Component Analysis", "topic": "Unsupervised Learning"},
                    {"front": "What does MSE measure?", "back": "Mean Squared Error", "topic": "Linear Regression"},
                ]
            }
        else:
            data = {
                "exam_questions": [
                    {
                        "question": "Explain the Bias-Variance tradeoff.",
                        "marks_weight": "10 Marks",
                        "focus_area": "Generalization",
                        "answer_outline": "Contrast underfitting (high bias) vs overfitting (high variance).",
                        "difficulty": "Intermediate",
                    }
                ],
                "revision_sheet": {
                    "core_concepts": ["Generalization over memorization"],
                    "formulas_or_frameworks": ["MSE = (1/2m) sum (h(x)-y)^2"],
                    "common_pitfalls": ["Data leakage before train-test split"],
                    "quick_checklist": ["Review Section 1-6"],
                },
            }

        if response_schema is not None:
            data = response_schema.model_validate(data).model_dump()

        return AIResponse(
            data=data,
            raw_text="{}",
            model_used="fake-gemini-3.5-flash-lite",
            latency_ms=42.0,
            token_usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        )


def test_full_ai_generation_and_demo_generation_endpoints(client, auth_headers):
    # Load sample document
    doc_res = client.post("/api/documents/samples/ml_fundamentals", headers=auth_headers)
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]

    # 1. Mocked AI generation
    with patch("app.services.study_pack_generator.get_ai_provider", return_value=FakeAIProvider()):
        gen_res = client.post(
            "/api/study-packs/generate",
            headers=auth_headers,
            json={
                "document_id": doc_id,
                "title": "ML Fundamentals Pack",
                "summary_length": "Medium",
                "difficulty": "Intermediate",
                "mcq_count": 1,
                "short_answer_count": 1,
                "long_answer_count": 1,
                "flashcard_count": 2,
                "language": "English",
                "use_demo_mode": False,
            },
        )
    assert gen_res.status_code == 201
    pack = gen_res.json()
    assert pack["generation_mode"] == "ai"
    assert pack["model_used"] == "fake-gemini-3.5-flash-lite"
    assert len(pack["mcqs"]) == 1
    assert len(pack["flashcards"]) == 2
    assert pack["token_usage"]["total_tokens"] > 0

    # 2. Explicit Demo mode generation
    demo_res = client.post(
        "/api/study-packs/generate",
        headers=auth_headers,
        json={
            "document_id": doc_id,
            "title": "ML Demo Pack",
            "mcq_count": 3,
            "short_answer_count": 2,
            "long_answer_count": 1,
            "flashcard_count": 4,
            "use_demo_mode": True,
        },
    )
    assert demo_res.status_code == 201
    demo_pack = demo_res.json()
    assert demo_pack["generation_mode"] == "demo"
    assert "DEMO MODE" in (demo_pack["source_grounded_warning"] or "")
    assert len(demo_pack["mcqs"]) == 3
    assert len(demo_pack["flashcards"]) == 4
