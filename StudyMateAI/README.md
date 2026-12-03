# StudyMate AI – Lecture Notes to Smart Study Pack Generator

StudyMate AI is a full-stack academic SaaS application that transforms uploaded lecture materials (`.pdf`, `.pptx`, `.docx`, `.txt`) into structured, source-grounded 10-section study packs using prompt engineering and Google Gemini.

## Key Features

- **Multi-Format Document Extraction & Token-Aware Chunking**: Extracts text with page/slide/section preservation using PyMuPDF, `python-pptx`, and `python-docx`, including detection of scanned/image-only PDFs.
- **10-Section Smart Study Packs**:
  1. Executive Summary
  2. Detailed Topic-wise Notes
  3. Important Key Points
  4. Key Terms & Definitions
  5. Multiple Choice Questions (MCQs) with explanations
  6. Short-Answer Questions
  7. Long-Answer Questions
  8. Active-Recall Flashcards
  9. Important Exam Questions
  10. Last-Minute Revision Sheet
- **Dedicated Prompt Engineering Module & Prompt Lab**:
  - 7 task-specific prompt categories with versioned templates (`v1.0` vs `v2.0`) implementing role-based, contextual, instruction decomposition, few-shot, structured JSON output, CoT-free internal reasoning, grounded generation, difficulty control, self-validation, and consistency checks.
  - Side-by-side comparison on identical sample content with measured latency, token usage, JSON validity, duplicate detection, completeness checks, and clearly labeled lexical overlap heuristics.
- **Interactive Learning & Analytics**:
  - MCQ Practice Mode with instant feedback, explanations, and saved score history.
  - 3D Flip Flashcards with Known / Need Revision progress tracking.
  - Recharts Learning Analytics dashboard backed by SQLite persistence.
- **Professional Exports**:
  - Complete Study Pack PDF (ReportLab) and Word DOCX (`python-docx`)
  - Flashcards CSV & MCQs CSV
- **Demo Mode Fallback**: If `GEMINI_API_KEY` is not yet configured, StudyMate AI runs cleanly in a clearly labeled Demo Mode for UI and workflow testing without misrepresenting demo outputs as live AI.

## Quick Start (Windows)

1. Run `setup.bat` from `StudyMateAI\`.
2. *(Optional for live Gemini AI)* Open `StudyMateAI\.env` and add your API key:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
3. Run `start.bat` to launch both servers:
   - Frontend: `http://127.0.0.1:5173`
   - Backend API: `http://127.0.0.1:8000`
   - Interactive API Docs: `http://127.0.0.1:8000/docs`

## Running Automated Tests

```powershell
cd backend
.venv\Scripts\pytest.exe -v tests
```
