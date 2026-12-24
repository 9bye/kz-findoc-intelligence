"""PDF text extraction using pypdf with SHA-256 hashing, scan detection & optional OCR."""

import hashlib
from io import BytesIO
from pathlib import Path

from pydantic import BaseModel, Field
from pypdf import PdfReader

from invoice_intelligence.ocr import OcrEngine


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
    ocr_applied: bool = False
    ocr_pages: list[int] = Field(default_factory=list)


def apply_ocr_to_parsed(
    parsed: ParsedDocument,
    raw_bytes: bytes,
    ocr_engine: OcrEngine,
    min_chars_per_page: int = 30,
) -> ParsedDocument:
    """Run OCR strictly on pages lacking a text layer and rebuild aggregate metadata."""
    if not parsed.scanned_page_numbers:
        return parsed

    ocr_texts = ocr_engine.ocr_pdf_pages(raw_bytes, parsed.scanned_page_numbers)
    if not ocr_texts:
        return parsed

    updated_pages: list[ParsedPage] = []
    for page in parsed.pages:
        if page.page_number in ocr_texts:
            new_text = ocr_texts[page.page_number].strip()
            new_chars = len(new_text)
            updated_pages.append(
                ParsedPage(
                    page_number=page.page_number,
                    text=new_text,
                    char_count=new_chars,
                    is_scanned_likely=new_chars < min_chars_per_page,
                )
            )
        else:
            updated_pages.append(page)

    page_count = len(updated_pages)
    scanned_page_numbers = [p.page_number for p in updated_pages if p.is_scanned_likely]
    combined = "\n\n".join(p.text for p in updated_pages if p.text)
    is_scanned_likely = (
        page_count == 0
        or all(p.is_scanned_likely for p in updated_pages)
        or not combined.strip()
    )
    has_mixed_pages = 0 < len(scanned_page_numbers) < page_count

    return parsed.model_copy(
        update={
            "pages": updated_pages,
            "text": combined,
            "scanned_page_numbers": scanned_page_numbers,
            "is_scanned_likely": is_scanned_likely,
            "has_mixed_pages": has_mixed_pages,
            "ocr_applied": True,
            "ocr_pages": sorted(ocr_texts.keys()),
        }
    )


def parse_pdf(
    source: Path | bytes,
    filename: str | None = None,
    min_chars_per_page: int = 30,
    ocr_engine: OcrEngine | None = None,
) -> ParsedDocument:
    """Extract text layer page-by-page from a PDF, applying OCR only to scanned pages."""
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

    parsed = ParsedDocument(
        filename=resolved_name,
        sha256=digest,
        page_count=page_count,
        text=combined,
        is_scanned_likely=is_scanned_likely,
        pages=pages,
        scanned_page_numbers=scanned_page_numbers,
        has_mixed_pages=has_mixed_pages,
    )
    if ocr_engine is not None and parsed.scanned_page_numbers:
        return apply_ocr_to_parsed(
            parsed, raw_bytes, ocr_engine, min_chars_per_page=min_chars_per_page
        )
    return parsed
