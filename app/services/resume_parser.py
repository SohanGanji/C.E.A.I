"""Extract plain text from uploaded PDF, TXT, or Markdown resumes."""

from pathlib import Path
from pypdf import PdfReader


def extract_resume_text(file_path: Path) -> str:
    """Extract readable text from a resume file for AI role matching."""
    suffix = file_path.suffix.lower()
    if suffix in {".txt", ".md"}:
        return file_path.read_text(encoding="utf-8", errors="ignore").strip()

    if suffix == ".pdf":
        try:
            reader = PdfReader(str(file_path))
            pages = [page.extract_text() or "" for page in reader.pages]
            return "\n".join(pages).strip()
        except Exception:
            return ""

    return ""
