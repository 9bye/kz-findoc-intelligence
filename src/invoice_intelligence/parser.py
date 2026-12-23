"""PDF text extraction using pypdf with SHA-256 hashing and page-level scan detection."""

import hashlib
from io import BytesIO
from pathlib import Path

from pydantic import BaseModel, Field
from pypdf import PdfReader


class ParsedPage(BaseModel):
    """Extracted text and scan heuristic for a single PDF page (1-based)."""

    page_number: int
    text: str
    char_count: int
    is_scanned_likely: bool


class ParsedDocument(BaseModel):
    """Extracted text layer, per-page scan metadata, and SHA-256 digest for a PDF."""

    filename: str
    sha256: str
    page_count: int
    text: str
    is_scanned_likely: bool
    pages: list[ParsedPage] = Field(default_factory=list)
    scanned_page_numbers: list[int] = Field(default_factory=list)
    has_mixed_pages: bool = False


def parse_pdf(
    source: Path | bytes,
    filename: str | None = None,
    min_chars_per_page: int = 30,
) -> ParsedDocument:
    """Extract text layer page-by-page from a PDF file path or raw bytes."""
    if isinstance(source, Path):
        raw_bytes = source.read_bytes()
        resolved_name = filename or source.name
    else:
        raw_bytes = source
        resolved_name = filename or "document.pdf"

    digest = hashlib.sha256(raw_bytes).hexdigest()
    reader = PdfReader(BytesIO(raw_bytes))

    pages: list[ParsedPage] = []
    for idx, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        char_count = len(page_text)
        pages.append(
            ParsedPage(
                page_number=idx,
                text=page_text,
                char_count=char_count,
                is_scanned_likely=char_count < min_chars_per_page,
            )
        )

    page_count = len(pages)
    scanned_page_numbers = [p.page_number for p in pages if p.is_scanned_likely]
    combined = "\n\n".join(p.text for p in pages if p.text)
    is_scanned_likely = (
        page_count == 0
        or all(p.is_scanned_likely for p in pages)
        or not combined.strip()
    )
    has_mixed_pages = 0 < len(scanned_page_numbers) < page_count

    return ParsedDocument(
        filename=resolved_name,
        sha256=digest,
        page_count=page_count,
        text=combined,
        is_scanned_likely=is_scanned_likely,
        pages=pages,
        scanned_page_numbers=scanned_page_numbers,
        has_mixed_pages=has_mixed_pages,
    )
