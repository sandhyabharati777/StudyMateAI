from typing import Dict, List
from sqlalchemy.orm import Session
from app.models.db_models import PromptTemplate


TECHNIQUE_DESCRIPTIONS = [
    "Role-Based Prompting",
    "Contextual Prompting",
    "Instruction Decomposition",
    "Few-Shot Prompting",
    "Structured Output Prompting",
    "CoT-Free Internal Reasoning",
    "Grounded Question Generation",
    "Difficulty-Controlled Prompting",
    "Self-Validation & Hallucination Reduction",
    "Output Consistency Checks",
]


DEFAULT_PROMPT_TEMPLATES: List[Dict] = [
    # 1. SUMMARIZATION
    {
        "name": "Academic Summarizer (Standard)",
        "task_type": "summarization",
        "version": "v1.0-standard",
        "description": "Concise structured summarization covering main themes and topic breakdown.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Structured Output Prompting",
            "Difficulty-Controlled Prompting",
        ],
        "system_instructions": (
            "You are StudyMate AI, an expert university academic tutor. "
            "Your job is to distill lecture materials into clear, accurate, student-friendly summaries strictly from the provided source."
        ),
        "user_context_template": (
            "Document Title: {title}\n"
            "Target Difficulty: {difficulty}\n"
            "Summary Length: {summary_length}\n"
            "Output Language: {language}\n"
            "Source Lecture Excerpt:\n{content}"
        ),
        "task_instructions": (
            "1. Read the lecture excerpt carefully.\n"
            "2. Produce an executive summary matching the requested length.\n"
            "3. Organize detailed notes by topic or section.\n"
            "4. List important key points."
        ),
        "output_format": (
            "Return valid JSON only with keys: "
            "{\"executive_summary\": string, \"detailed_notes\": [{\"topic\": string, \"source_section\": string, \"summary\": string, \"key_takeaways\": [string]}], \"key_points\": [string], \"source_grounded_warning\": string|null}."
        ),
        "quality_constraints": (
            "- Use only facts present in the source excerpt.\n"
            "- Write in {language}.\n"
            "- Do not expose step-by-step chain-of-thought reasoning."
        ),
        "few_shot_examples": None,
        "is_default": False,
    },
    {
        "name": "Academic Summarizer (Grounded Pro)",
        "task_type": "summarization",
        "version": "v2.0-grounded-pro",
        "description": "Multi-stage decomposed summarization with source-section anchoring, CoT-free reasoning, and hallucination self-validation.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Instruction Decomposition",
            "Few-Shot Prompting",
            "Structured Output Prompting",
            "CoT-Free Internal Reasoning",
            "Difficulty-Controlled Prompting",
            "Self-Validation & Hallucination Reduction",
            "Output Consistency Checks",
        ],
        "system_instructions": (
            "You are a senior curriculum designer and subject-matter educator. "
            "You specialize in transforming raw lecture notes into high-clarity, strictly source-grounded study summaries. "
            "Reason internally about concept hierarchy and prerequisites before writing, but output only clean, concise academic prose inside the JSON schema."
        ),
        "user_context_template": (
            "Lecture Title: {title}\n"
            "Learner Level: {difficulty} (adapt vocabulary and depth accordingly)\n"
            "Requested Detail Level: {summary_length} (Short=1 concise paragraph, Medium=2-3 paragraphs, Detailed=4+ structured paragraphs)\n"
            "Target Language: {language}\n"
            "Source Material (with section/page markers):\n{content}"
        ),
        "task_instructions": (
            "Execute in 4 decomposed steps internally:\n"
            "Step 1 (Scope Audit): Identify every major topic and section marker present in the source.\n"
            "Step 2 (Executive Synthesis): Write a cohesive executive summary capturing the overarching thesis and scope.\n"
            "Step 3 (Topic-Wise Decomposition): For each section/chapter, create a topic note anchored to its exact source_section label with 2-4 concrete takeaways.\n"
            "Step 4 (Self-Validation): Verify every claim, formula, and term appears in the source; if the source is partial or lacks details on a subtopic, note it in source_grounded_warning rather than inventing content."
        ),
        "output_format": (
            "Strict JSON object matching:\n"
            "{\n"
            "  \"executive_summary\": \"string\",\n"
            "  \"detailed_notes\": [{\"topic\": \"string\", \"source_section\": \"string\", \"summary\": \"string\", \"key_takeaways\": [\"string\"]}],\n"
            "  \"key_points\": [\"string\"],\n"
            "  \"source_grounded_warning\": \"string or null\"\n"
            "}"
        ),
        "quality_constraints": (
            "- Zero outside facts or fabricated citations.\n"
            "- Consistent terminology matching the lecture notes.\n"
            "- No internal scratchpad or hidden reasoning in output.\n"
            "- Return strictly parseable JSON without markdown code fences."
        ),
        "few_shot_examples": (
            "Example topic note:\n"
            "{\"topic\": \"Gradient Descent Optimization\", \"source_section\": \"Section 3\", "
            "\"summary\": \"Gradient descent iteratively updates weights opposite to the cost gradient using learning rate alpha.\", "
            "\"key_takeaways\": [\"Small alpha slows convergence\", \"Large alpha risks divergence\"]}"
        ),
        "is_default": True,
    },

    # 2. KEYWORD EXTRACTION
    {
        "name": "Key Term Extractor (Standard)",
        "task_type": "keyword_extraction",
        "version": "v1.0-standard",
        "description": "Direct extraction of key vocabulary and definitions from lecture text.",
        "techniques_json": [
            "Role-Based Prompting",
            "Structured Output Prompting",
            "Grounded Question Generation",
        ],
        "system_instructions": "You are an academic glossary builder extracting key terms and definitions from lecture notes.",
        "user_context_template": "Lecture Title: {title}\nDifficulty: {difficulty}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": (
            "1. Scan the source for domain-specific terms, laws, algorithms, or mechanisms.\n"
            "2. Provide concise definitions grounded in the text."
        ),
        "output_format": "JSON: {\"key_terms\": [{\"term\": string, \"definition\": string, \"context\": string}]}",
        "quality_constraints": "- Do not invent terms absent from the text.\n- Output in {language}.",
        "few_shot_examples": None,
        "is_default": False,
    },
    {
        "name": "Key Term Extractor (Context-Anchored)",
        "task_type": "keyword_extraction",
        "version": "v2.0-context-anchored",
        "description": "Prioritizes exam-critical terminology with contextual usage and self-checked non-redundant definitions.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Instruction Decomposition",
            "Few-Shot Prompting",
            "Structured Output Prompting",
            "Self-Validation & Hallucination Reduction",
            "Output Consistency Checks",
        ],
        "system_instructions": (
            "You are a precision academic lexicographer. Extract the highest-value technical concepts from the lecture, "
            "reasoning internally about centrality before emitting clean, non-overlapping definitions."
        ),
        "user_context_template": (
            "Topic: {title}\nDifficulty Level: {difficulty}\nLanguage: {language}\nSource Text:\n{content}"
        ),
        "task_instructions": (
            "1. Identify 8-14 essential terms, models, or biological/computational mechanisms explicitly defined or explained.\n"
            "2. For each term, write a crisp 1-2 sentence definition grounded strictly in the lecture.\n"
            "3. Add a brief 'context' field noting where or why it matters in the lecture.\n"
            "4. Deduplicate synonyms so every entry adds distinct value."
        ),
        "output_format": "Strict JSON: {\"key_terms\": [{\"term\": \"string\", \"definition\": \"string\", \"context\": \"string\"}]}",
        "quality_constraints": (
            "- Reject terms not supported by the source.\n"
            "- Ensure definitions match {difficulty} level clarity in {language}.\n"
            "- No duplicate terms."
        ),
        "few_shot_examples": (
            "{\"term\": \"Overfitting (High Variance)\", "
            "\"definition\": \"A condition where a model memorizes training noise, yielding low training error but high test error.\", "
            "\"context\": \"Section 5: Bias-Variance Tradeoff\"}"
        ),
        "is_default": True,
    },

    # 3. MCQ GENERATION
    {
        "name": "MCQ Generator (Standard)",
        "task_type": "mcq_generation",
        "version": "v1.0-standard",
        "description": "Generates standard 4-option multiple choice questions with answers and brief explanations.",
        "techniques_json": [
            "Role-Based Prompting",
            "Structured Output Prompting",
            "Difficulty-Controlled Prompting",
        ],
        "system_instructions": "You are a university instructor creating multiple choice assessment questions from lecture notes.",
        "user_context_template": "Title: {title}\nDifficulty: {difficulty}\nCount: {count}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": (
            "1. Create {count} multiple-choice questions based on the source.\n"
            "2. Provide 4 options per question.\n"
            "3. Specify the exact correct answer and a brief explanation."
        ),
        "output_format": (
            "JSON: {\"mcqs\": [{\"question\": string, \"options\": [string, string, string, string], "
            "\"correct_answer\": string, \"explanation\": string, \"difficulty\": string, \"source_reference\": string}]}"
        ),
        "quality_constraints": "- correct_answer must match one of the 4 options verbatim.\n- Ground all questions in the source.",
        "few_shot_examples": None,
        "is_default": False,
    },
    {
        "name": "MCQ Generator (Grounded Distractor Pro)",
        "task_type": "mcq_generation",
        "version": "v2.0-grounded-pro",
        "description": "Generates non-duplicate, difficulty-calibrated MCQs with plausible distractors, CoT-free verification, and exact source references.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Instruction Decomposition",
            "Few-Shot Prompting",
            "Structured Output Prompting",
            "CoT-Free Internal Reasoning",
            "Grounded Question Generation",
            "Difficulty-Controlled Prompting",
            "Self-Validation & Hallucination Reduction",
            "Output Consistency Checks",
        ],
        "system_instructions": (
            "You are an educational assessment psychometrician. Design rigorous, unambiguous multiple-choice questions "
            "strictly grounded in the provided lecture material. Verify the correct answer internally before emitting concise explanations."
        ),
        "user_context_template": (
            "Course Material: {title}\nTarget Difficulty: {difficulty}\nRequested Count: {count}\nLanguage: {language}\nSource Text:\n{content}"
        ),
        "task_instructions": (
            "1. Cover diverse sections of the lecture without repeating concepts.\n"
            "2. Calibrate cognitive demand to {difficulty} (Beginner=recall, Intermediate=application/comparison, Advanced=analysis/tradeoffs).\n"
            "3. Craft 4 distinct, plausible options of similar length; avoid 'All of the above' or trivial giveaways.\n"
            "4. Self-check: Ensure 'correct_answer' is an exact character-for-character match to one item in 'options', and cite 'source_reference'."
        ),
        "output_format": (
            "Strict JSON: {\"mcqs\": [{\"question\": \"string\", \"options\": [\"opt1\", \"opt2\", \"opt3\", \"opt4\"], "
            "\"correct_answer\": \"exact option string\", \"explanation\": \"concise 1-2 sentence rationale\", "
            "\"difficulty\": \"{difficulty}\", \"source_reference\": \"Section/Page\"}]}"
        ),
        "quality_constraints": (
            "- Exactly {count} unique questions.\n"
            "- Zero unsupported claims or external trivia.\n"
            "- No hidden reasoning leakage.\n"
            "- Strictly valid JSON."
        ),
        "few_shot_examples": (
            "{\"question\": \"Why is Binary Cross-Entropy preferred over MSE for Logistic Regression?\", "
            "\"options\": [\"MSE is non-convex for logistic regression\", \"Binary Cross-Entropy requires no learning rate\", "
            "\"MSE only works on categorical labels\", \"Binary Cross-Entropy eliminates overfitting\"], "
            "\"correct_answer\": \"MSE is non-convex for logistic regression\", "
            "\"explanation\": \"Section 4 notes that MSE becomes non-convex when paired with the sigmoid function, whereas Binary Cross-Entropy provides a suitable loss.\", "
            "\"difficulty\": \"Intermediate\", \"source_reference\": \"Section 4\"}"
        ),
        "is_default": True,
    },

    # 4. SHORT ANSWER GENERATION
    {
        "name": "Short-Answer Generator (Standard)",
        "task_type": "short_answer_generation",
        "version": "v1.0-standard",
        "description": "Creates concise 2-4 sentence short-answer questions with model answers.",
        "techniques_json": ["Role-Based Prompting", "Structured Output Prompting", "Grounded Question Generation"],
        "system_instructions": "You are an academic examiner creating short-answer questions from lecture notes.",
        "user_context_template": "Title: {title}\nDifficulty: {difficulty}\nCount: {count}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": "Create {count} short-answer questions with concise answers and brief explanations grounded in the text.",
        "output_format": "JSON: {\"short_answers\": [{\"question\": string, \"correct_answer\": string, \"explanation\": string, \"difficulty\": string, \"source_reference\": string}]}",
        "quality_constraints": "- Keep answers 2-4 sentences.\n- Grounded strictly in source.",
        "few_shot_examples": None,
        "is_default": False,
    },
    {
        "name": "Short-Answer Generator (Rubric-Aligned)",
        "task_type": "short_answer_generation",
        "version": "v2.0-rubric-aligned",
        "description": "Generates concept-check short-answer questions with precision rubric answers and source anchoring.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Instruction Decomposition",
            "Structured Output Prompting",
            "CoT-Free Internal Reasoning",
            "Grounded Question Generation",
            "Difficulty-Controlled Prompting",
            "Self-Validation & Hallucination Reduction",
        ],
        "system_instructions": (
            "You are a university teaching assistant writing short-answer exam prompts and grading-key answers. "
            "Reason silently about the exact facts required for full credit, then output concise, complete answers."
        ),
        "user_context_template": "Course: {title}\nDifficulty: {difficulty}\nCount: {count}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": (
            "1. Select {count} distinct core mechanisms, contrasts, or definitions from the source.\n"
            "2. Phrase each question clearly (e.g., 'Distinguish between...', 'Explain why...', 'State the role of...').\n"
            "3. Provide a complete 2-4 sentence model answer and a 1-sentence grading note in explanation."
        ),
        "output_format": (
            "Strict JSON: {\"short_answers\": [{\"question\": \"string\", \"correct_answer\": \"string\", "
            "\"explanation\": \"string\", \"difficulty\": \"{difficulty}\", \"source_reference\": \"string\"}]}"
        ),
        "quality_constraints": "- No fabricated facts.\n- No overlap with trivial definitions.\n- Output in {language}.",
        "few_shot_examples": None,
        "is_default": True,
    },

    # 5. LONG ANSWER GENERATION
    {
        "name": "Long-Answer Generator (Standard)",
        "task_type": "long_answer_generation",
        "version": "v1.0-standard",
        "description": "Creates analytical long-answer essay questions with structured answers.",
        "techniques_json": ["Role-Based Prompting", "Structured Output Prompting", "Difficulty-Controlled Prompting"],
        "system_instructions": "You are a professor drafting comprehensive long-answer exam questions.",
        "user_context_template": "Title: {title}\nDifficulty: {difficulty}\nCount: {count}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": "Generate {count} analytical long-answer questions with thorough model answers grounded in the lecture.",
        "output_format": "JSON: {\"long_answers\": [{\"question\": string, \"correct_answer\": string, \"explanation\": string, \"difficulty\": string, \"source_reference\": string}]}",
        "quality_constraints": "- Include multi-part depth using only source concepts.\n- Output in {language}.",
        "few_shot_examples": None,
        "is_default": False,
    },
    {
        "name": "Long-Answer Generator (Synthesis Pro)",
        "task_type": "long_answer_generation",
        "version": "v2.0-synthesis-pro",
        "description": "Creates multi-concept synthesis questions with structured paragraph model answers and marking breakdown.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Instruction Decomposition",
            "Structured Output Prompting",
            "CoT-Free Internal Reasoning",
            "Grounded Question Generation",
            "Difficulty-Controlled Prompting",
            "Self-Validation & Hallucination Reduction",
        ],
        "system_instructions": (
            "You are a senior academic examiner designing essay and problem-analysis questions that test deep comprehension "
            "without going beyond the provided lecture material."
        ),
        "user_context_template": "Lecture: {title}\nDifficulty: {difficulty}\nCount: {count}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": (
            "1. Design {count} synthesis questions connecting processes, formulas, or tradeoffs present in the source.\n"
            "2. Write well-structured multi-paragraph model answers citing mechanisms/steps from the text.\n"
            "3. In 'explanation', summarize the key rubric points a grader checks."
        ),
        "output_format": (
            "Strict JSON: {\"long_answers\": [{\"question\": \"string\", \"correct_answer\": \"string\", "
            "\"explanation\": \"string\", \"difficulty\": \"{difficulty}\", \"source_reference\": \"string\"}]}"
        ),
        "quality_constraints": "- Ground every step in the source.\n- Do not expose hidden reasoning.\n- Strictly valid JSON.",
        "few_shot_examples": None,
        "is_default": True,
    },

    # 6. FLASHCARD GENERATION
    {
        "name": "Flashcard Generator (Standard)",
        "task_type": "flashcard_generation",
        "version": "v1.0-standard",
        "description": "Creates front/back active-recall flashcards from lecture notes.",
        "techniques_json": ["Role-Based Prompting", "Structured Output Prompting"],
        "system_instructions": "You create concise study flashcards for active recall.",
        "user_context_template": "Title: {title}\nDifficulty: {difficulty}\nCount: {count}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": "Generate {count} flashcards with a clear front prompt and concise back answer.",
        "output_format": "JSON: {\"flashcards\": [{\"front\": string, \"back\": string, \"topic\": string}]}",
        "quality_constraints": "- Keep each card focused on one atomic fact or concept.\n- Grounded in source.",
        "few_shot_examples": None,
        "is_default": False,
    },
    {
        "name": "Flashcard Generator (Active-Recall Atomic)",
        "task_type": "flashcard_generation",
        "version": "v2.0-atomic-recall",
        "description": "Applies spaced-repetition atomic card design with few-shot cues and anti-ambiguity checks.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Few-Shot Prompting",
            "Structured Output Prompting",
            "Grounded Question Generation",
            "Output Consistency Checks",
        ],
        "system_instructions": (
            "You are a cognitive science learning specialist applying spaced-repetition minimum-information principles. "
            "Every flashcard must test one crisp, self-contained recall cue."
        ),
        "user_context_template": "Lecture: {title}\nDifficulty: {difficulty}\nCount: {count}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": (
            "1. Create {count} atomic flashcards spanning all sections.\n"
            "2. Front: unambiguous question, term, or 'What happens when...' cue.\n"
            "3. Back: concise 1-2 sentence answer or formula directly from the source.\n"
            "4. Tag each card with its topic."
        ),
        "output_format": "Strict JSON: {\"flashcards\": [{\"front\": \"string\", \"back\": \"string\", \"topic\": \"string\"}]}",
        "quality_constraints": "- No multi-part compound cards.\n- No duplicates.\n- Output in {language}.",
        "few_shot_examples": (
            "{\"front\": \"What is the final electron acceptor in aerobic oxidative phosphorylation?\", "
            "\"back\": \"Oxygen (O2), which combines with electrons and H+ ions to form water (H2O).\", "
            "\"topic\": \"Aerobic Cellular Respiration\"}"
        ),
        "is_default": True,
    },

    # 7. REVISION SHEET GENERATION
    {
        "name": "Revision Sheet Generator (Standard)",
        "task_type": "revision_sheet_generation",
        "version": "v1.0-standard",
        "description": "Creates high-yield exam questions and a quick revision checklist.",
        "techniques_json": ["Role-Based Prompting", "Structured Output Prompting"],
        "system_instructions": "You compile last-minute exam revision sheets from lecture notes.",
        "user_context_template": "Title: {title}\nDifficulty: {difficulty}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": "Produce high-yield exam questions and a structured last-minute revision sheet.",
        "output_format": (
            "JSON: {\"exam_questions\": [{\"question\": string, \"marks_weight\": string, \"focus_area\": string, \"answer_outline\": string, \"difficulty\": string}], "
            "\"revision_sheet\": {\"core_concepts\": [string], \"formulas_or_frameworks\": [string], \"common_pitfalls\": [string], \"quick_checklist\": [string]}}"
        ),
        "quality_constraints": "- Grounded strictly in the source.\n- Output in {language}.",
        "few_shot_examples": None,
        "is_default": False,
    },
    {
        "name": "Revision Sheet Generator (Exam Rapid-Recall)",
        "task_type": "revision_sheet_generation",
        "version": "v2.0-rapid-recall",
        "description": "Synthesizes exam-weighted questions, formulas/frameworks, pitfalls, and rapid recall bullets with strict source verification.",
        "techniques_json": [
            "Role-Based Prompting",
            "Contextual Prompting",
            "Instruction Decomposition",
            "Structured Output Prompting",
            "CoT-Free Internal Reasoning",
            "Self-Validation & Hallucination Reduction",
            "Output Consistency Checks",
        ],
        "system_instructions": (
            "You are an academic exam coach preparing a student for an exam in 15 minutes. "
            "Distill only high-yield facts, equations, comparisons, and probable exam prompts strictly from the source."
        ),
        "user_context_template": "Lecture: {title}\nDifficulty: {difficulty}\nLanguage: {language}\nSource:\n{content}",
        "task_instructions": (
            "1. Generate 4-6 high-yield 'exam_questions' with realistic marks_weight, focus_area, and bullet-style answer_outline.\n"
            "2. Build 'revision_sheet' with 4 arrays: core_concepts, formulas_or_frameworks, common_pitfalls, quick_checklist.\n"
            "3. If the document has no mathematical formulas, list key frameworks/laws/pathways in formulas_or_frameworks instead of inventing equations."
        ),
        "output_format": (
            "Strict JSON: {\"exam_questions\": [{\"question\": \"string\", \"marks_weight\": \"string\", \"focus_area\": \"string\", "
            "\"answer_outline\": \"string\", \"difficulty\": \"{difficulty}\"}], "
            "\"revision_sheet\": {\"core_concepts\": [\"string\"], \"formulas_or_frameworks\": [\"string\"], "
            "\"common_pitfalls\": [\"string\"], \"quick_checklist\": [\"string\"]}}"
        ),
        "quality_constraints": (
            "- Every bullet must trace back to the uploaded lecture.\n"
            "- Actionable, concise, scannable.\n"
            "- Strictly valid JSON."
        ),
        "few_shot_examples": None,
        "is_default": True,
    },
]


def seed_prompt_templates(db: Session) -> None:
    existing_pairs = {
        (row.task_type, row.version)
        for row in db.query(PromptTemplate.task_type, PromptTemplate.version).all()
    }
    added = False
    for tpl in DEFAULT_PROMPT_TEMPLATES:
        key = (tpl["task_type"], tpl["version"])
        if key not in existing_pairs:
            db.add(PromptTemplate(**tpl))
            added = True
    if added:
        db.commit()
