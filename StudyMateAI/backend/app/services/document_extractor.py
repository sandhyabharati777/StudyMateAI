from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re
from typing import Dict, Iterator, List, Tuple, Union
from zipfile import BadZipFile

import fitz  # PyMuPDF
from docx import Document as DocxDocument
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from pptx import Presentation


ALLOWED_EXTENSIONS = {".pdf", ".pptx", ".docx", ".txt"}
MAX_EXTRACTED_CHARS = 1_500_000


class DocumentExtractionError(Exception):
    """Raised when a document cannot be parsed, is empty, encrypted, or is a scanned PDF."""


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


def _extract_pdf(source: Union[Path, bytes]) -> Tuple[List[ExtractedSection], int]:
    try:
        if isinstance(source, Path):
            doc = fitz.open(str(source))
        else:
            doc = fitz.open(stream=source, filetype="pdf")
    except Exception as exc:
        raise DocumentExtractionError(f"Could not open PDF file: {exc}") from exc

    try:
        if doc.is_encrypted and not doc.authenticate(""):
            raise DocumentExtractionError(
                "This PDF is password-protected or encrypted. Please remove password protection before uploading."
            )

        page_count = doc.page_count
        if page_count == 0:
            raise DocumentExtractionError("The uploaded PDF contains 0 pages.")

        sections: List[ExtractedSection] = []
        total_chars = 0
        for idx, page in enumerate(doc, start=1):
            text = clean_text(page.get_text("text") or "")
            if text:
                if total_chars + len(text) > MAX_EXTRACTED_CHARS:
                    remaining = max(0, MAX_EXTRACTED_CHARS - total_chars)
                    if remaining > 200:
                        sections.append(ExtractedSection(label=f"Page {idx}", text=text[:remaining]))
                    break
                sections.append(ExtractedSection(label=f"Page {idx}", text=text))
                total_chars += len(text)

        if total_chars < 40:
            image_count = sum(len(doc[i].get_images(full=False)) for i in range(min(page_count, 10)))
            if image_count > 0 or page_count > 0:
                raise DocumentExtractionError(
                    "This PDF appears to be a scanned or image-only document with no extractable text layer. "
                    "Please upload a text-based PDF, DOCX, PPTX, or TXT file."
                )
            raise DocumentExtractionError("No readable text was found in the uploaded PDF.")

        return sections, page_count
    finally:
        doc.close()


def _extract_pptx(source: Union[Path, bytes]) -> Tuple[List[ExtractedSection], int]:
    try:
        prs = Presentation(str(source) if isinstance(source, Path) else BytesIO(source))
    except Exception as exc:
        raise DocumentExtractionError(f"Could not open PowerPoint file: {exc}") from exc

    slides_count = len(prs.slides)
    if slides_count == 0:
        raise DocumentExtractionError("The uploaded PowerPoint presentation contains no slides.")

    sections: List[ExtractedSection] = []
    total_chars = 0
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
            if total_chars + len(combined) > MAX_EXTRACTED_CHARS:
                break
            sections.append(ExtractedSection(label=f"Slide {idx}", text=combined))
            total_chars += len(combined)

    if not sections or total_chars < 20:
        raise DocumentExtractionError(
            "No extractable text found in the PowerPoint slides. Ensure slides contain text rather than only images."
        )

    return sections, slides_count


def _iter_docx_blocks(doc: DocxDocument) -> Iterator[Union[Paragraph, Table]]:
    """Yield Paragraph and Table objects in document body reading order."""
    body = doc.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def _extract_docx(source: Union[Path, bytes]) -> Tuple[List[ExtractedSection], int]:
    try:
        doc = DocxDocument(str(source) if isinstance(source, Path) else BytesIO(source))
    except (BadZipFile, PackageNotFoundError) as exc:
        raise DocumentExtractionError(
            "Could not open Word document. Ensure it is a valid .docx file (not an older .doc file or corrupted archive)."
        ) from exc
    except Exception as exc:
        raise DocumentExtractionError(f"Could not open Word document: {exc}") from exc

    sections: List[ExtractedSection] = []
    current_label = "Section 1"
    current_lines: List[str] = []
    current_words = 0
    total_chars = 0
    section_idx = 1

    def flush_section():
        nonlocal current_lines, current_words
        if current_lines:
            sections.append(ExtractedSection(label=current_label, text="\n".join(current_lines)))
            current_lines = []
            current_words = 0

    for block in _iter_docx_blocks(doc):
        if total_chars >= MAX_EXTRACTED_CHARS:
            break

        if isinstance(block, Paragraph):
            txt = clean_text(block.text)
            if not txt:
                continue
            style_name = (block.style.name or "").lower() if block.style else ""
            if "heading" in style_name and current_lines:
                flush_section()
                section_idx += 1
                current_label = f"Section {section_idx}: {txt[:60]}"
            elif "heading" in style_name and not current_lines:
                current_label = f"Section {section_idx}: {txt[:60]}"
            elif current_words >= 1200:
                flush_section()
                section_idx += 1
                current_label = f"Section {section_idx}"

            current_lines.append(txt)
            current_words += len(txt.split())
            total_chars += len(txt) + 1
        else:
            for row in block.rows:
                if total_chars >= MAX_EXTRACTED_CHARS:
                    break
                row_vals = [clean_text(cell.text) for cell in row.cells if clean_text(cell.text)]
                if row_vals:
                    row_line = " | ".join(row_vals)
                    current_lines.append(row_line)
                    current_words += len(row_line.split())
                    total_chars += len(row_line) + 1
                    if current_words >= 1200:
                        flush_section()
                        section_idx += 1
                        current_label = f"Section {section_idx}"

    flush_section()

    if not sections or sum(len(s.text) for s in sections) < 20:
        raise DocumentExtractionError("The uploaded DOCX file appears to be empty.")

    return sections, len(sections)


def _extract_txt(source: Union[Path, bytes]) -> Tuple[List[ExtractedSection], int]:
    file_bytes = source.read_bytes() if isinstance(source, Path) else source
    raw_text = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            raw_text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if raw_text is None:
        raise DocumentExtractionError("Could not decode the uploaded text file.")

    cleaned = clean_text(raw_text)[:MAX_EXTRACTED_CHARS]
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


def _run_extraction(ext: str, source: Union[Path, bytes]) -> ExtractionResult:
    if ext == ".pdf":
        sections, count = _extract_pdf(source)
    elif ext == ".pptx":
        sections, count = _extract_pptx(source)
    elif ext == ".docx":
        sections, count = _extract_docx(source)
    else:
        sections, count = _extract_txt(source)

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


def extract_document_from_path(
    filename: str,
    file_path: Path,
    max_upload_bytes: int = 20 * 1024 * 1024,
) -> ExtractionResult:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentExtractionError(
            f"Unsupported file type '{ext}'. Allowed formats: PDF, PPTX, DOCX, TXT."
        )
    if not file_path.exists():
        raise DocumentExtractionError("Uploaded file could not be read from disk.")
    size = file_path.stat().st_size
    if size == 0:
        raise DocumentExtractionError("Uploaded file is empty (0 bytes).")
    if size > max_upload_bytes:
        raise DocumentExtractionError(
            f"File exceeds maximum allowed size of {max_upload_bytes // (1024 * 1024)} MB."
        )
    return _run_extraction(ext, file_path)


def extract_document(
    filename: str,
    file_bytes: bytes,
    max_upload_bytes: int = 20 * 1024 * 1024,
) -> ExtractionResult:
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
    return _run_extraction(ext, file_bytes)
