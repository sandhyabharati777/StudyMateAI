from dataclasses import dataclass
import re
from typing import Any, Dict, Optional
from app.models.db_models import PromptTemplate


_PLACEHOLDER_PATTERN = re.compile(r"\{([a-z_]+)\}")


def _render_placeholders(template_text: str, variables: Dict[str, Any]) -> str:
    """Substitute only known template placeholders while preserving literal JSON braces."""
    return _PLACEHOLDER_PATTERN.sub(
        lambda m: str(variables[m.group(1)]) if m.group(1) in variables else m.group(0),
        template_text,
    )


@dataclass
class BuiltPrompt:
    system_instruction: str
    user_prompt: str
    template_name: str
    version: str
    task_type: str


def build_prompt_from_template(
    template: PromptTemplate,
    *,
    title: str,
    content: str,
    difficulty: str = "Intermediate",
    summary_length: str = "Medium",
    language: str = "English",
    count: int = 5,
) -> BuiltPrompt:
    """Compose a full structured prompt from a PromptTemplate record."""
    fmt_vars = {
        "title": title,
        "content": content,
        "difficulty": difficulty,
        "summary_length": summary_length,
        "language": language,
        "count": count,
    }

    user_context = _render_placeholders(template.user_context_template, fmt_vars)
    task_inst = _render_placeholders(template.task_instructions, fmt_vars)
    output_fmt = _render_placeholders(template.output_format, fmt_vars)
    constraints = _render_placeholders(template.quality_constraints, fmt_vars)

    sections = [
        "### USER CONTEXT",
        user_context,
        "\n### TASK INSTRUCTIONS",
        task_inst,
        "\n### OUTPUT FORMAT",
        output_fmt,
        "\n### QUALITY CONSTRAINTS",
        constraints,
    ]

    if template.few_shot_examples:
        sections.extend(["\n### FEW-SHOT REFERENCE EXAMPLE", template.few_shot_examples])

    return BuiltPrompt(
        system_instruction=template.system_instructions,
        user_prompt="\n".join(sections),
        template_name=template.name,
        version=template.version,
        task_type=template.task_type,
    )


def build_custom_prompt(
    *,
    system_instruction: str,
    user_context: str,
    task_instructions: str,
    output_format: str,
    quality_constraints: str,
    few_shot_examples: Optional[str] = None,
    template_name: str = "Custom",
    version: str = "custom",
    task_type: str = "custom",
) -> BuiltPrompt:
    parts = [
        "### USER CONTEXT",
        user_context,
        "\n### TASK INSTRUCTIONS",
        task_instructions,
        "\n### OUTPUT FORMAT",
        output_format,
        "\n### QUALITY CONSTRAINTS",
        quality_constraints,
    ]
    if few_shot_examples:
        parts.extend(["\n### FEW-SHOT REFERENCE EXAMPLE", few_shot_examples])

    return BuiltPrompt(
        system_instruction=system_instruction,
        user_prompt="\n".join(parts),
        template_name=template_name,
        version=version,
        task_type=task_type,
    )
