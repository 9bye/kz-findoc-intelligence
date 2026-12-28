"""PDF text extraction using pypdf with SHA-256 hashing, scan detection & optional OCR."""

import hashlib
import re
from io import BytesIO
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, Field
from pypdf import PdfReader

_LAT_CHAR_RE = re.compile(r"[A-Za-z]")
_CYR_CHAR_RE = re.compile(r"[А-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ]")
_ALPHA_DIGIT_MIX_RE = re.compile(
    r"[A-Za-zА-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ]\d+[A-Za-zА-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ]"
)
_STRUCTURED_CODE_PREFIX_RE = re.compile(
    r"^(?:KZ\d|ESF-|INV|№|N|20\d\d|1C|B2B|A4|P1|Р1)",
    re.IGNORECASE,
)
_WEIRD_MID_PUNCT_RE = re.compile(
    r"[A-Za-zА-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ][{}$|~^<>\\][A-Za-zА-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ]"
)
_STRIP_PUNCT_CHARS = ".,;:!?()[]{}«»\"'—–-№#/*"


def is_garbled_ocr_text(text: str) -> bool:
    """Detect severely corrupted embedded OCR text layers using universal token checks.

    Checks for digits glued inside alphabetic words, mixed Latin+Cyrillic letters within a
    single token, and OCR symbol artifacts inside words.
    """
    tokens = [tok for tok in text.split() if len(tok) >= 3]
    if len(tokens) < 15:
        return False

    alpha_digit_mix = 0
    symbol_corrupted = 0
    for tok in tokens:
        core = tok.strip(_STRIP_PUNCT_CHARS)
        if len(core) < 3:
            continue
        if _ALPHA_DIGIT_MIX_RE.search(core) and not _STRUCTURED_CODE_PREFIX_RE.match(core):
            alpha_digit_mix += 1
        has_lat = bool(_LAT_CHAR_RE.search(core))
        has_cyr = bool(_CYR_CHAR_RE.search(core))
        if (has_lat and has_cyr) or _WEIRD_MID_PUNCT_RE.search(core):
            symbol_corrupted += 1

    total = len(tokens)
    return (alpha_digit_mix / total >= 0.055) or (
        (alpha_digit_mix + symbol_corrupted) / total >= 0.08
    )


class OcrBlock(BaseModel):
    """Single OCR text line with bounding box, confidence score, and reading order."""

    text: str
    bbox: tuple[float, float, float, float]
    polygon: list[tuple[float, float]] | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    page_number: int
    line_number: int
    reading_order: int


class OcrPageOutput(BaseModel):
    """Structured OCR output for a single PDF page (1-based)."""

    page_number: int
    text: str
    width: int | None = None
    height: int | None = None
    rotation_applied: Literal[0, 90, 180, 270] = 0
    blocks: list[OcrBlock] = Field(default_factory=list)
    avg_confidence: float | None = None
    latency_ms: float | None = None


class _BasicOcrEngine(Protocol):
    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]: ...


class ParsedPage(BaseModel):
    """Extracted text, scan heuristic, and optional OCR layout blocks for a single PDF page."""

    page_number: int
    text: str
    char_count: int
    is_scanned_likely: bool
    has_garbled_text: bool = False
    width: int | None = None
    height: int | None = None
    rotation_applied: Literal[0, 90, 180, 270] = 0
    ocr_blocks: list[OcrBlock] = Field(default_factory=list)
    ocr_avg_confidence: float | None = None
    ocr_latency_ms: float | None = None


class ParsedDocument(BaseModel):
    """Extracted text layer, per-page scan/OCR metadata, and SHA-256 digest for a PDF."""

    filename: str
    sha256: str
    page_count: int
    text: str
    is_scanned_likely: bool
    pages: list[ParsedPage] = Field(default_factory=list)
    scanned_page_numbers: list[int] = Field(default_factory=list)
    garbled_page_numbers: list[int] = Field(default_factory=list)
    has_mixed_pages: bool = False
    ocr_applied: bool = False
    ocr_pages: list[int] = Field(default_factory=list)
    ocr_engine: str | None = None
    ocr_dpi: int | None = None
    ocr_lang: str | None = None
    ocr_total_latency_ms: float | None = None


def apply_ocr_to_parsed(
    parsed: ParsedDocument,
    raw_bytes: bytes,
    ocr_engine: _BasicOcrEngine,
    min_chars_per_page: int = 30,
) -> ParsedDocument:
    """Run OCR strictly on pages lacking a clean text layer and rebuild aggregate metadata."""
    target_pages = sorted(set(parsed.scanned_page_numbers) | set(parsed.garbled_page_numbers))
    if not target_pages:
        return parsed

    structured_fn = getattr(ocr_engine, "ocr_pdf_pages_structured", None)
    ocr_structured: dict[int, OcrPageOutput] = {}
    ocr_texts: dict[int, str] = {}

    if callable(structured_fn):
        ocr_structured = structured_fn(raw_bytes, target_pages)
        ocr_texts = {pno: out.text for pno, out in ocr_structured.items()}
    else:
        ocr_texts = ocr_engine.ocr_pdf_pages(raw_bytes, target_pages)

    if not ocr_texts:
        return parsed

    updated_pages: list[ParsedPage] = []
    total_ocr_ms = 0.0
    has_latency = False
    for page in parsed.pages:
        if page.page_number in ocr_structured:
            out = ocr_structured[page.page_number]
            new_text = out.text.strip()
            new_chars = len(new_text)
            if out.latency_ms is not None:
                total_ocr_ms += out.latency_ms
                has_latency = True
            updated_pages.append(
                ParsedPage(
                    page_number=page.page_number,
                    text=new_text,
                    char_count=new_chars,
                    is_scanned_likely=new_chars < min_chars_per_page,
                    has_garbled_text=False,
                    width=out.width,
                    height=out.height,
                    rotation_applied=out.rotation_applied,
                    ocr_blocks=out.blocks,
                    ocr_avg_confidence=out.avg_confidence,
                    ocr_latency_ms=out.latency_ms,
                )
            )
        elif page.page_number in ocr_texts:
            new_text = ocr_texts[page.page_number].strip()
            new_chars = len(new_text)
            updated_pages.append(
                ParsedPage(
                    page_number=page.page_number,
                    text=new_text,
                    char_count=new_chars,
                    is_scanned_likely=new_chars < min_chars_per_page,
                    has_garbled_text=False,
                )
            )
        else:
            updated_pages.append(page)

    page_count = len(updated_pages)
    scanned_page_numbers = [p.page_number for p in updated_pages if p.is_scanned_likely]
    garbled_page_numbers = [p.page_number for p in updated_pages if p.has_garbled_text]
    combined = "\n\n".join(p.text for p in updated_pages if p.text)
    is_scanned_likely = (
        page_count == 0
        or all(p.is_scanned_likely for p in updated_pages)
        or not combined.strip()
    )
    has_mixed_pages = 0 < len(scanned_page_numbers) < page_count

    engine_name = getattr(ocr_engine, "engine_name", type(ocr_engine).__name__)
    dpi = getattr(ocr_engine, "dpi", None)
    lang = getattr(ocr_engine, "lang", None)

    return parsed.model_copy(
        update={
            "pages": updated_pages,
            "text": combined,
            "scanned_page_numbers": scanned_page_numbers,
            "garbled_page_numbers": garbled_page_numbers,
            "is_scanned_likely": is_scanned_likely,
            "has_mixed_pages": has_mixed_pages,
            "ocr_applied": True,
            "ocr_pages": sorted(ocr_texts.keys()),
            "ocr_engine": str(engine_name) if engine_name is not None else None,
            "ocr_dpi": int(dpi) if isinstance(dpi, int) else None,
            "ocr_lang": str(lang) if isinstance(lang, str) else None,
            "ocr_total_latency_ms": round(total_ocr_ms, 2) if has_latency else None,
        }
    )


class PdfPageLimitError(ValueError):
    """Raised when a PDF exceeds the configured maximum page count before text extraction."""

    def __init__(self, page_count: int, max_pages: int) -> None:
        self.page_count = page_count
        self.max_pages = max_pages
        super().__init__(f"PDF has {page_count} pages, exceeding maximum {max_pages}.")


def parse_pdf(
    source: Path | bytes,
    filename: str | None = None,
    min_chars_per_page: int = 30,
    ocr_engine: _BasicOcrEngine | None = None,
    max_pages: int | None = None,
) -> ParsedDocument:
    """Extract text layer page-by-page from a PDF, applying OCR to scanned or garbled pages."""
    if isinstance(source, Path):
        raw_bytes = source.read_bytes()
        resolved_name = filename or source.name
    else:
        raw_bytes = source
        resolved_name = filename or "document.pdf"

    digest = hashlib.sha256(raw_bytes).hexdigest()
    reader = PdfReader(BytesIO(raw_bytes))
    page_total = len(reader.pages)
    if max_pages is not None and page_total > max_pages:
        raise PdfPageLimitError(page_total, max_pages)

    pages: list[ParsedPage] = []
    for idx, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        char_count = len(page_text)
        is_scanned = char_count < min_chars_per_page
        has_garbled = (not is_scanned) and is_garbled_ocr_text(page_text)
        pages.append(
            ParsedPage(
                page_number=idx,
                text=page_text,
                char_count=char_count,
                is_scanned_likely=is_scanned,
                has_garbled_text=has_garbled,
            )
        )

    page_count = len(pages)
    scanned_page_numbers = [p.page_number for p in pages if p.is_scanned_likely]
    garbled_page_numbers = [p.page_number for p in pages if p.has_garbled_text]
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
        garbled_page_numbers=garbled_page_numbers,
        has_mixed_pages=has_mixed_pages,
    )
    if ocr_engine is not None and (parsed.scanned_page_numbers or parsed.garbled_page_numbers):
        return apply_ocr_to_parsed(
            parsed, raw_bytes, ocr_engine, min_chars_per_page=min_chars_per_page
        )
    return parsed
