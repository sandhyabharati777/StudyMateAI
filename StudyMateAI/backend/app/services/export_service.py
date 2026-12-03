import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.models.db_models import StudyPack


def _safe_xml(text: str) -> str:
    return escape(str(text or "")).replace("\n", "<br/>")


def export_study_pack_pdf(pack: StudyPack) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        title=pack.title,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "StudyTitle",
        parent=styles["Title"],
        fontSize=20,
        textColor=colors.HexColor("#312E81"),
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "StudyMeta",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#4338CA"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "StudyBody",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#1F2937"),
        spaceAfter=6,
    )
    sub_style = ParagraphStyle(
        "StudySub",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        leftIndent=14,
        textColor=colors.HexColor("#374151"),
        spaceAfter=4,
    )

    story = []
    story.append(Paragraph(_safe_xml(pack.title), title_style))
    meta_line = (
        f"Difficulty: {pack.difficulty} | Summary: {pack.summary_length} | "
        f"Language: {pack.language} | Mode: {pack.generation_mode.upper()} ({pack.model_used})"
    )
    story.append(Paragraph(_safe_xml(meta_line), meta_style))

    if pack.source_grounded_warning:
        story.append(Paragraph(f"<b>Note:</b> {_safe_xml(pack.source_grounded_warning)}", sub_style))
        story.append(Spacer(1, 6))

    # 1. Executive Summary
    story.append(Paragraph("1. Executive Summary", h2_style))
    exec_sum = pack.summary.executive_summary if pack.summary else "No summary available."
    story.append(Paragraph(_safe_xml(exec_sum), body_style))

    # 2. Detailed Topic-wise Notes
    story.append(Paragraph("2. Detailed Topic-wise Notes", h2_style))
    notes = pack.summary.detailed_notes_json if pack.summary else []
    for idx, note in enumerate(notes or [], 1):
        topic = note.get("topic", f"Topic {idx}")
        sec = note.get("source_section", "")
        story.append(Paragraph(f"<b>{idx}. {_safe_xml(topic)}</b> ({_safe_xml(sec)})", body_style))
        story.append(Paragraph(_safe_xml(note.get("summary", "")), sub_style))
        for tk in note.get("key_takeaways", []):
            story.append(Paragraph(f"&bull; {_safe_xml(tk)}", sub_style))

    # 3. Important Key Points
    story.append(Paragraph("3. Important Key Points", h2_style))
    for pt in pack.key_points_json or []:
        story.append(Paragraph(f"&bull; {_safe_xml(pt)}", body_style))

    # 4. Key Terms & Definitions
    story.append(Paragraph("4. Key Terms and Definitions", h2_style))
    for kt in pack.key_terms_json or []:
        term = kt.get("term", "")
        defn = kt.get("definition", "")
        story.append(Paragraph(f"<b>{_safe_xml(term)}:</b> {_safe_xml(defn)}", body_style))

    # 5. Multiple Choice Questions
    mcqs = [q for q in pack.questions if q.question_type == "mcq"]
    story.append(Paragraph("5. Multiple Choice Questions (MCQs)", h2_style))
    for idx, q in enumerate(mcqs, 1):
        story.append(Paragraph(f"<b>Q{idx}. {_safe_xml(q.question_text)}</b>", body_style))
        for opt_idx, opt in enumerate(q.options_json or []):
            letter = chr(65 + opt_idx)
            story.append(Paragraph(f"{letter}. {_safe_xml(opt)}", sub_style))
        story.append(Paragraph(f"<i>Answer:</i> {_safe_xml(q.correct_answer)}", sub_style))
        story.append(Paragraph(f"<i>Explanation:</i> {_safe_xml(q.explanation)}", sub_style))

    # 6. Short Answer Questions
    shorts = [q for q in pack.questions if q.question_type == "short_answer"]
    story.append(Paragraph("6. Short Answer Questions", h2_style))
    for idx, q in enumerate(shorts, 1):
        story.append(Paragraph(f"<b>Q{idx}. {_safe_xml(q.question_text)}</b>", body_style))
        story.append(Paragraph(f"<i>Answer:</i> {_safe_xml(q.correct_answer)}", sub_style))

    # 7. Long Answer Questions
    longs = [q for q in pack.questions if q.question_type == "long_answer"]
    story.append(Paragraph("7. Long Answer Questions", h2_style))
    for idx, q in enumerate(longs, 1):
        story.append(Paragraph(f"<b>Q{idx}. {_safe_xml(q.question_text)}</b>", body_style))
        story.append(Paragraph(f"<i>Model Answer:</i> {_safe_xml(q.correct_answer)}", sub_style))

    # 8. Flashcards
    story.append(Paragraph("8. Flashcards", h2_style))
    for idx, fc in enumerate(pack.flashcards or [], 1):
        story.append(Paragraph(f"<b>Card {idx} Front:</b> {_safe_xml(fc.front)}", body_style))
        story.append(Paragraph(f"<b>Back:</b> {_safe_xml(fc.back)}", sub_style))

    # 9. Important Exam Questions
    story.append(Paragraph("9. Important Exam Questions", h2_style))
    for idx, eq in enumerate(pack.exam_questions_json or [], 1):
        story.append(
            Paragraph(
                f"<b>{idx}. {_safe_xml(eq.get('question', ''))}</b> [{_safe_xml(eq.get('marks_weight', '5 Marks'))}]",
                body_style,
            )
        )
        story.append(Paragraph(f"<i>Outline:</i> {_safe_xml(eq.get('answer_outline', ''))}", sub_style))

    # 10. Last-Minute Revision Sheet
    story.append(Paragraph("10. Last-Minute Revision Sheet", h2_style))
    rev = pack.revision_sheet_json or {}
    for label, field in [
        ("Core Concepts", "core_concepts"),
        ("Formulas & Frameworks", "formulas_or_frameworks"),
        ("Common Pitfalls", "common_pitfalls"),
        ("Quick Recall Checklist", "quick_checklist"),
    ]:
        items = rev.get(field) or []
        if items:
            story.append(Paragraph(f"<b>{label}</b>", body_style))
            for item in items:
                story.append(Paragraph(f"&bull; {_safe_xml(item)}", sub_style))

    doc.build(story)
    return buffer.getvalue()


def export_study_pack_docx(pack: StudyPack) -> bytes:
    doc = DocxDocument()

    title_p = doc.add_heading(pack.title, level=0)
    if title_p.runs:
        title_p.runs[0].font.color.rgb = RGBColor(49, 46, 129)

    meta = doc.add_paragraph(
        f"Difficulty: {pack.difficulty} | Summary Length: {pack.summary_length} | "
        f"Language: {pack.language} | Mode: {pack.generation_mode.upper()} ({pack.model_used})"
    )
    meta.runs[0].font.size = Pt(10)

    if pack.source_grounded_warning:
        warn = doc.add_paragraph()
        r = warn.add_run(f"Note: {pack.source_grounded_warning}")
        r.italic = True

    doc.add_heading("1. Executive Summary", level=1)
    doc.add_paragraph(pack.summary.executive_summary if pack.summary else "No summary available.")

    doc.add_heading("2. Detailed Topic-wise Notes", level=1)
    for idx, note in enumerate((pack.summary.detailed_notes_json if pack.summary else []) or [], 1):
        doc.add_heading(f"{idx}. {note.get('topic', 'Topic')} ({note.get('source_section', '')})", level=2)
        doc.add_paragraph(note.get("summary", ""))
        for tk in note.get("key_takeaways", []):
            doc.add_paragraph(tk, style="List Bullet")

    doc.add_heading("3. Important Key Points", level=1)
    for pt in pack.key_points_json or []:
        doc.add_paragraph(str(pt), style="List Bullet")

    doc.add_heading("4. Key Terms and Definitions", level=1)
    for kt in pack.key_terms_json or []:
        p = doc.add_paragraph()
        r = p.add_run(f"{kt.get('term', '')}: ")
        r.bold = True
        p.add_run(str(kt.get("definition", "")))

    mcqs = [q for q in pack.questions if q.question_type == "mcq"]
    doc.add_heading("5. Multiple Choice Questions (MCQs)", level=1)
    for idx, q in enumerate(mcqs, 1):
        p = doc.add_paragraph()
        r = p.add_run(f"Q{idx}. {q.question_text}")
        r.bold = True
        for opt_idx, opt in enumerate(q.options_json or []):
            doc.add_paragraph(f"{chr(65 + opt_idx)}. {opt}")
        doc.add_paragraph(f"Correct Answer: {q.correct_answer}")
        doc.add_paragraph(f"Explanation: {q.explanation}")

    shorts = [q for q in pack.questions if q.question_type == "short_answer"]
    doc.add_heading("6. Short Answer Questions", level=1)
    for idx, q in enumerate(shorts, 1):
        p = doc.add_paragraph()
        p.add_run(f"Q{idx}. {q.question_text}").bold = True
        doc.add_paragraph(f"Answer: {q.correct_answer}")

    longs = [q for q in pack.questions if q.question_type == "long_answer"]
    doc.add_heading("7. Long Answer Questions", level=1)
    for idx, q in enumerate(longs, 1):
        p = doc.add_paragraph()
        p.add_run(f"Q{idx}. {q.question_text}").bold = True
        doc.add_paragraph(f"Model Answer: {q.correct_answer}")

    doc.add_heading("8. Flashcards", level=1)
    for idx, fc in enumerate(pack.flashcards or [], 1):
        p = doc.add_paragraph()
        p.add_run(f"Card {idx} — Front: ").bold = True
        p.add_run(fc.front)
        p2 = doc.add_paragraph()
        p2.add_run("Back: ").bold = True
        p2.add_run(fc.back)

    doc.add_heading("9. Important Exam Questions", level=1)
    for idx, eq in enumerate(pack.exam_questions_json or [], 1):
        p = doc.add_paragraph()
        p.add_run(f"{idx}. {eq.get('question', '')} [{eq.get('marks_weight', '5 Marks')}]").bold = True
        doc.add_paragraph(f"Outline: {eq.get('answer_outline', '')}")

    doc.add_heading("10. Last-Minute Revision Sheet", level=1)
    rev = pack.revision_sheet_json or {}
    for label, field in [
        ("Core Concepts", "core_concepts"),
        ("Formulas & Frameworks", "formulas_or_frameworks"),
        ("Common Pitfalls", "common_pitfalls"),
        ("Quick Recall Checklist", "quick_checklist"),
    ]:
        items = rev.get(field) or []
        if items:
            doc.add_heading(label, level=2)
            for item in items:
                doc.add_paragraph(str(item), style="List Bullet")

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def export_flashcards_csv(pack: StudyPack) -> bytes:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Order", "Topic", "Front", "Back", "Status", "Review Count"])
    for idx, fc in enumerate(pack.flashcards or [], 1):
        writer.writerow([idx, fc.topic or "", fc.front, fc.back, fc.status, fc.review_count])
    return output.getvalue().encode("utf-8-sig")


def export_mcqs_csv(pack: StudyPack) -> bytes:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Order", "Question", "Option A", "Option B", "Option C", "Option D", "Correct Answer", "Explanation", "Difficulty", "Source Reference"]
    )
    mcqs = [q for q in pack.questions if q.question_type == "mcq"]
    for idx, q in enumerate(mcqs, 1):
        opts = (q.options_json or []) + ["", "", "", ""]
        writer.writerow(
            [
                idx,
                q.question_text,
                opts[0],
                opts[1],
                opts[2],
                opts[3],
                q.correct_answer,
                q.explanation,
                q.difficulty,
                q.source_reference or "",
            ]
        )
    return output.getvalue().encode("utf-8-sig")
