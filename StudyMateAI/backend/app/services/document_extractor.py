from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Tuple
import re

import fitz  # PyMuPDF
from docx import Document as DocxDocument
from pptx import Presentation


ALLOWED_EXTENSIONS = {".pdf", ".pptx", ".docx", ".txt"}


class DocumentExtractionError(Exception):
    """Raised when a document cannot be parsed, is empty, or is a scanned PDF."""


@dataclass
class ExtractedSection:
    label: str
    text: str


@dataclass
class ExtractionResult:
    file_type: str
    page_or_section_count: int
    extracted_text: str
    char_count: int
    word_count: int
    chunks: List[Dict]


def estimate_tokens(text: str) -> int:
    # Conservative approximation (~4 chars per token for English/mixed text)
    return max(1, (len(text) + 3) // 4)


def clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_pdf(file_bytes: bytes) -> Tuple[List[ExtractedSection], int]:
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise DocumentExtractionError(f"Could not open PDF file: {exc}") from exc

    if doc.page_count == 0:
        raise DocumentExtractionError("The uploaded PDF contains 0 pages.")

    sections: List[ExtractedSection] = []
    image_count = 0
    for idx, page in enumerate(doc, start=1):
        text = clean_text(page.get_text("text") or "")
        image_count += len(page.get_images(full=False))
        if text:
            sections.append(ExtractedSection(label=f"Page {idx}", text=text))

    total_chars = sum(len(s.text) for s in sections)
    if total_chars < 40:
        if image_count > 0 or doc.page_count > 0:
            raise DocumentExtractionError(
                "This PDF appears to be a scanned or image-only document with no extractable text layer. "
                "Please upload a text-based PDF, DOCX, PPTX, or TXT file."
            )
        raise DocumentExtractionError("No readable text was found in the uploaded PDF.")

    return sections, doc.page_count


def _extract_pptx(file_bytes: bytes) -> Tuple[List[ExtractedSection], int]:
    try:
        prs = Presentation(BytesIO(file_bytes))
    except Exception as exc:
        raise DocumentExtractionError(f"Could not open PowerPoint file: {exc}") from exc

    slides_count = len(prs.slides)
    if slides_count == 0:
        raise DocumentExtractionError("The uploaded PowerPoint presentation contains no slides.")

    sections: List[ExtractedSection] = []
    for idx, slide in enumerate(prs.slides, start=1):
        parts: List[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = clean_text(shape.text_frame.text)
                if txt:
                    parts.append(txt)
            if shape.has_table:
                for row in shape.table.rows:
                    row_vals = [clean_text(cell.text) for cell in row.cells if clean_text(cell.text)]
                    if row_vals:
                        parts.append(" | ".join(row_vals))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = clean_text(slide.notes_slide.notes_text_frame.text)
            if notes:
                parts.append(f"[Speaker Notes] {notes}")

        combined = "\n".join(parts).strip()
        if combined:
            sections.append(ExtractedSection(label=f"Slide {idx}", text=combined))

    if not sections or sum(len(s.text) for s in sections) < 20:
        raise DocumentExtractionError(
            "No extractable text found in the PowerPoint slides. Ensure slides contain text rather than only images."
        )

    return sections, slides_count


def _extract_docx(file_bytes: bytes) -> Tuple[List[ExtractedSection], int]:
    try:
        doc = DocxDocument(BytesIO(file_bytes))
    except Exception as exc:
        raise DocumentExtractionError(f"Could not open Word document: {exc}") from exc

    sections: List[ExtractedSection] = []
    current_label = "Section 1"
    current_lines: List[str] = []
    section_idx = 1

    for para in doc.paragraphs:
        txt = clean_text(para.text)
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading" in style_name and current_lines:
            sections.append(ExtractedSection(label=current_label, text="\n".join(current_lines)))
            section_idx += 1
            current_label = f"Section {section_idx}: {txt[:60]}"
            current_lines = [txt]
        else:
            if "heading" in style_name and not current_lines:
                current_label = f"Section {section_idx}: {txt[:60]}"
            current_lines.append(txt)

    for table in doc.tables:
        for row in table.rows:
            row_vals = [clean_text(cell.text) for cell in row.cells if clean_text(cell.text)]
            if row_vals:
                current_lines.append(" | ".join(row_vals))

    if current_lines:
        sections.append(ExtractedSection(label=current_label, text="\n".join(current_lines)))

    if not sections or sum(len(s.text) for s in sections) < 20:
        raise DocumentExtractionError("The uploaded DOCX file appears to be empty.")

    return sections, len(sections)


def _extract_txt(file_bytes: bytes) -> Tuple[List[ExtractedSection], int]:
    raw_text = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            raw_text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if raw_text is None:
        raise DocumentExtractionError("Could not decode the uploaded text file.")

    cleaned = clean_text(raw_text)
    if len(cleaned) < 20:
        raise DocumentExtractionError("The uploaded text file is empty or too short to generate a study pack.")

    # Split by logical section dividers or headings if present
    raw_blocks = re.split(r"\n={5,}\n|\n-{5,}\n", cleaned)
    sections: List[ExtractedSection] = []
    for i, block in enumerate(raw_blocks, start=1):
        block = block.strip()
        if not block:
            continue
        first_line = block.split("\n", 1)[0].strip()
        label = f"Section {i}: {first_line[:55]}" if len(raw_blocks) > 1 else "Section 1"
        sections.append(ExtractedSection(label=label, text=block))

    if not sections:
        sections = [ExtractedSection(label="Section 1", text=cleaned)]

    return sections, len(sections)


def chunk_sections(
    sections: List[ExtractedSection],
    max_tokens_per_chunk: int = 2200,
) -> List[Dict]:
    """Group extracted sections into token-aware chunks while preserving page/section metadata."""
    chunks: List[Dict] = []
    current_texts: List[str] = []
    current_labels: List[str] = []
    current_tokens = 0

    def flush_chunk():
        nonlocal current_texts, current_labels, current_tokens
        if not current_texts:
            return
        combined = "\n\n".join(current_texts).strip()
        label_summary = (
            current_labels[0]
            if len(current_labels) == 1
            else f"{current_labels[0]} to {current_labels[-1]}"
        )
        chunks.append(
            {
                "index": len(chunks) + 1,
                "label": label_summary,
                "text": combined,
                "token_estimate": estimate_tokens(combined),
            }
        )
        current_texts = []
        current_labels = []
        current_tokens = 0

    for sec in sections:
        tagged_text = f"[{sec.label}]\n{sec.text}"
        sec_tokens = estimate_tokens(tagged_text)

        if sec_tokens > max_tokens_per_chunk:
            flush_chunk()
            # Split oversized section on paragraph boundaries, and further by sentences/chars if needed
            max_chars = max_tokens_per_chunk * 4
            raw_paragraphs = [p.strip() for p in sec.text.split("\n\n") if p.strip()]
            units: List[str] = []
            for para in raw_paragraphs:
                if len(para) <= max_chars:
                    units.append(para)
                else:
                    sentences = re.split(r"(?<=[.!?])\s+", para)
                    sent_buf = ""
                    for s in sentences:
                        if len(s) > max_chars:
                            if sent_buf:
                                units.append(sent_buf.strip())
                                sent_buf = ""
                            for start in range(0, len(s), max_chars):
                                units.append(s[start : start + max_chars].strip())
                        elif len(sent_buf) + len(s) + 1 > max_chars:
                            units.append(sent_buf.strip())
                            sent_buf = s
                        else:
                            sent_buf = f"{sent_buf} {s}".strip() if sent_buf else s
                    if sent_buf:
                        units.append(sent_buf.strip())

            sub_buf: List[str] = []
            sub_tokens = 0
            part_num = 1
            for unit in units:
                u_tokens = estimate_tokens(unit)
                if sub_buf and sub_tokens + u_tokens > max_tokens_per_chunk:
                    chunks.append(
                        {
                            "index": len(chunks) + 1,
                            "label": f"{sec.label} (Part {part_num})",
                            "text": f"[{sec.label} - Part {part_num}]\n" + "\n\n".join(sub_buf),
                            "token_estimate": sub_tokens,
                        }
                    )
                    part_num += 1
                    sub_buf = [unit]
                    sub_tokens = u_tokens
                else:
                    sub_buf.append(unit)
                    sub_tokens += u_tokens
            if sub_buf:
                chunks.append(
                    {
                        "index": len(chunks) + 1,
                        "label": f"{sec.label}" + (f" (Part {part_num})" if part_num > 1 else ""),
                        "text": f"[{sec.label}]\n" + "\n\n".join(sub_buf),
                        "token_estimate": sub_tokens,
                    }
                )
            continue

        if current_texts and current_tokens + sec_tokens > max_tokens_per_chunk:
            flush_chunk()

        current_texts.append(tagged_text)
        current_labels.append(sec.label)
        current_tokens += sec_tokens

    flush_chunk()
    return chunks


def extract_document(filename: str, file_bytes: bytes, max_upload_bytes: int = 20 * 1024 * 1024) -> ExtractionResult:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentExtractionError(
            f"Unsupported file type '{ext}'. Allowed formats: PDF, PPTX, DOCX, TXT."
        )
    if not file_bytes or len(file_bytes) == 0:
        raise DocumentExtractionError("Uploaded file is empty (0 bytes).")
    if len(file_bytes) > max_upload_bytes:
        raise DocumentExtractionError(
            f"File exceeds maximum allowed size of {max_upload_bytes // (1024 * 1024)} MB."
        )

    if ext == ".pdf":
        sections, count = _extract_pdf(file_bytes)
    elif ext == ".pptx":
        sections, count = _extract_pptx(file_bytes)
    elif ext == ".docx":
        sections, count = _extract_docx(file_bytes)
    else:
        sections, count = _extract_txt(file_bytes)

    full_text = "\n\n".join(f"[{sec.label}]\n{sec.text}" for sec in sections).strip()
    words = len(re.findall(r"\b\w+\b", full_text))
    chunks = chunk_sections(sections)

    return ExtractionResult(
        file_type=ext.lstrip("."),
        page_or_section_count=count,
        extracted_text=full_text,
        char_count=len(full_text),
        word_count=words,
        chunks=chunks,
    )
