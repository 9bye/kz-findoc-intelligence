"""PDF text extraction using pypdf with SHA-256 hashing and scan detection."""

import hashlib
from io import BytesIO
from pathlib import Path

from pydantic import BaseModel
from pypdf import PdfReader


class ParsedDocument(BaseModel):
    """Extracted text layer and metadata for a PDF document."""

    filename: str
    sha256: str
    page_count: int
    text: str
    is_scanned_likely: bool


def parse_pdf(
    source: Path | bytes,
    filename: str | None = None,
    min_chars_per_page: int = 30,
) -> ParsedDocument:
    """Extract text layer from a PDF file path or raw bytes."""
    if isinstance(source, Path):
        raw_bytes = source.read_bytes()
        resolved_name = filename or source.name
    else:
        raw_bytes = source
        resolved_name = filename or "document.pdf"

    digest = hashlib.sha256(raw_bytes).hexdigest()
    reader = PdfReader(BytesIO(raw_bytes))
    page_texts = [(page.extract_text() or "").strip() for page in reader.pages]
    combined = "\n\n".join(part for part in page_texts if part)
    page_count = len(reader.pages)
    avg_chars = len(combined.strip()) / max(page_count, 1)

    return ParsedDocument(
        filename=resolved_name,
        sha256=digest,
        page_count=page_count,
        text=combined,
        is_scanned_likely=avg_chars < min_chars_per_page,
    )
