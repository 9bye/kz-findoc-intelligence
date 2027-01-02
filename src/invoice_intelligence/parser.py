"""PDF text extraction using pdfplumber (layout/tables) with pypdf fallback & optional OCR."""

import hashlib
import logging
import re
from io import BytesIO
from pathlib import Path
from typing import Any, Literal, Protocol

import pdfplumber
from pydantic import BaseModel, Field
from pypdf import PdfReader

logger = logging.getLogger(__name__)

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


def _normalize_table_cell(value: str | None) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"\s*\n\s*", " ", value.strip())
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.replace("|", r"\|")


def _format_markdown_table(raw_table: list[list[str | None]]) -> str:
    """Format a pdfplumber extracted table as compact Markdown, collapsing wrapped numbers."""
    rows = [[_normalize_table_cell(cell) for cell in row] for row in raw_table]
    rows = [row for row in rows if any(cell for cell in row)]
    if len(rows) < 2:
        return ""

    max_cols = max(len(row) for row in rows)
    padded = [row + [""] * (max_cols - len(row)) for row in rows]
    non_empty_cols = [c for c in range(max_cols) if any(row[c] for row in padded)]
    if len(non_empty_cols) < 2:
        return ""

    compact = [[row[c] for c in non_empty_cols] for row in padded]
    header = "| " + " | ".join(compact[0]) + " |"
    separator = "| " + " | ".join("---" for _ in compact[0]) + " |"
    body = ["| " + " | ".join(row) + " |" for row in compact[1:]]
    return "\n".join([header, separator, *body])


def _is_point_inside_bbox(
    x: float,
    y: float,
    bbox: tuple[float, float, float, float],
    pad: float = 1.0,
) -> bool:
    x0, top, x1, bottom = bbox
    return (x0 - pad) <= x <= (x1 + pad) and (top - pad) <= y <= (bottom + pad)


def _extract_non_table_blocks(
    plumber_page: Any,
    bboxes: list[tuple[float, float, float, float]],
) -> list[tuple[float, str]]:
    """Extract text lines located outside detected table bboxes, keyed by vertical top."""

    def _keep_outside(obj: dict[str, Any]) -> bool:
        if obj.get("object_type") != "char":
            return True
        cx = (float(obj.get("x0", 0.0)) + float(obj.get("x1", 0.0))) / 2.0
        cy = (float(obj.get("top", 0.0)) + float(obj.get("bottom", 0.0))) / 2.0
        return not any(_is_point_inside_bbox(cx, cy, bbox) for bbox in bboxes)

    filtered = plumber_page.filter(_keep_outside)
    lines = filtered.extract_text_lines(x_tolerance=2, y_tolerance=3) or []
    blocks: list[tuple[float, str]] = []
    cur_top: float | None = None
    cur_bottom: float = 0.0
    cur_lines: list[str] = []

    for line in sorted(lines, key=lambda ln: (float(ln.get("top", 0.0)), float(ln.get("x0", 0.0)))):
        txt = (line.get("text") or "").strip()
        if not txt:
            continue
        top = float(line.get("top", 0.0))
        bottom = float(line.get("bottom", top))
        if cur_top is None:
            cur_top = top
            cur_bottom = bottom
            cur_lines = [txt]
        elif top - cur_bottom <= 14.0:
            cur_lines.append(txt)
            cur_bottom = max(cur_bottom, bottom)
        else:
            blocks.append((cur_top, "\n".join(cur_lines)))
            cur_top = top
            cur_bottom = bottom
            cur_lines = [txt]

    if cur_top is not None and cur_lines:
        blocks.append((cur_top, "\n".join(cur_lines)))
    return blocks


def _extract_page_text_pdfplumber(plumber_page: Any) -> str:
    """Extract layout-aware text and Markdown tables from a single pdfplumber page."""
    detected = plumber_page.find_tables() or []
    table_items: list[tuple[float, tuple[float, float, float, float], str]] = []
    for tbl in detected:
        md = _format_markdown_table(tbl.extract() or [])
        if md:
            bbox = tuple(float(v) for v in tbl.bbox)
            table_items.append((bbox[1], bbox, md))  # type: ignore[arg-type]

    if not table_items:
        return (plumber_page.extract_text(x_tolerance=2, y_tolerance=3) or "").strip()

    bboxes = [item[1] for item in table_items]
    elements: list[tuple[float, str]] = _extract_non_table_blocks(plumber_page, bboxes)
    elements.extend((top, md) for top, _, md in table_items)
    elements.sort(key=lambda item: item[0])
    return "\n\n".join(text for _, text in elements if text.strip()).strip()


def parse_pdf(
    source: Path | bytes,
    filename: str | None = None,
    min_chars_per_page: int = 30,
    ocr_engine: _BasicOcrEngine | None = None,
    max_pages: int | None = None,
) -> ParsedDocument:
    """Extract layout-aware text and Markdown tables from a PDF, with pypdf fallback & OCR."""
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

    plumber_texts: list[str] | None = None
    try:
        with pdfplumber.open(BytesIO(raw_bytes)) as pdf:
            plumber_texts = [_extract_page_text_pdfplumber(page) for page in pdf.pages]
    except Exception as exc:
        logger.warning(
            "pdfplumber layout extraction failed for %s (%s); falling back to pypdf",
            resolved_name,
            type(exc).__name__,
        )

    pages: list[ParsedPage] = []
    for idx, page in enumerate(reader.pages, start=1):
        pypdf_text = (page.extract_text() or "").strip()
        if plumber_texts is not None and idx - 1 < len(plumber_texts):
            candidate = plumber_texts[idx - 1].strip()
            page_text = candidate if candidate else pypdf_text
        else:
            page_text = pypdf_text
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
