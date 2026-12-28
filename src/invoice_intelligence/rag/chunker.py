"""Page-scoped, PII-masked document chunking with section heading tracking."""

import re

from pydantic import BaseModel

from invoice_intelligence.parser import ParsedDocument
from invoice_intelligence.pii import PIIMasker

_CLAUSE_SPLIT_RE = re.compile(r"\n+(?=\s*(?:\d+\.\d+\.?|\d+\)\s+))")
_HEADING_RE = re.compile(
    r"^\s*(?:"
    r"(?:раздел|глава|статья|приложение|бөлім|тарау|қосымша|section|article|appendix|annex)"
    r"\s*(?:№\s*)?\d+[^\n]{0,120}"
    r"|"
    r"\d{1,2}\.\s+[A-ZА-ЯЁӘІҢҒҮҰҚӨҺ][^\n]{2,140}"
    r")\s*$",
    re.IGNORECASE,
)


class DocumentChunk(BaseModel):
    """Single page-bound chunk derived from PII-masked document text."""

    chunk_index: int
    page_number: int
    section_heading: str | None = None
    content: str
    token_estimate: int


def _is_section_heading(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 4 or len(stripped) > 160:
        return False
    # Exclude ordinary sentence clauses ending with ';' or containing long legal prose.
    if stripped.endswith((";", ",")):
        return False
    if _HEADING_RE.match(stripped):
        # Avoid matching numbered clauses like "1.1. Орындаушы..." (already excluded)
        # or long numbered sentences containing multiple commas.
        return stripped.count(",") <= 2
    letters = [ch for ch in stripped if ch.isalpha()]
    if len(letters) >= 6 and sum(ch.isupper() for ch in letters) / len(letters) >= 0.85:
        return len(stripped.split()) <= 12
    return False


def _split_paragraphs(page_text: str) -> list[str]:
    blocks: list[str] = []
    for raw_para in re.split(r"\n\s*\n+", page_text):
        cleaned_para = raw_para.strip()
        if not cleaned_para:
            continue
        sub_blocks = _CLAUSE_SPLIT_RE.split(cleaned_para)
        for sub in sub_blocks:
            item = sub.strip()
            if item:
                blocks.append(item)
    return blocks


def _hard_split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    pieces: list[str] = []
    start = 0
    step_floor = max(1, chunk_size - chunk_overlap)
    n = len(text)
    while start < n:
        end = min(n, start + chunk_size)
        if end < n:
            split_at = text.rfind(" ", start + max(1, chunk_size // 2), end)
            if split_at > start:
                end = split_at
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= n:
            break
        next_start = max(end - chunk_overlap, start + step_floor)
        # Align overlap start cleanly to a word boundary when possible.
        if next_start > start:
            ws = text.find(" ", next_start, end)
            if ws != -1 and ws + 1 < end:
                next_start = ws + 1
        start = next_start
    return pieces


def _tail_overlap(text: str, overlap: int) -> str:
    if overlap <= 0 or not text:
        return ""
    if len(text) <= overlap:
        return text
    tail = text[-overlap:]
    ws = tail.find(" ")
    if ws != -1 and ws + 1 < len(tail):
        return tail[ws + 1 :].strip()
    return tail.strip()


def chunk_parsed_document(
    parsed: ParsedDocument,
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 180,
    mask_pii_enabled: bool = True,
) -> list[DocumentChunk]:
    """Split a ParsedDocument into page-scoped, optionally PII-masked chunks.

    Chunks never cross page boundaries so citations always map to an exact ``page_number``.
    """
    if chunk_size < 100:
        raise ValueError("chunk_size must be at least 100 characters.")
    effective_overlap = max(0, min(chunk_overlap, chunk_size // 2))

    chunks: list[DocumentChunk] = []
    current_heading: str | None = None
    next_index = 0
    masker = PIIMasker() if mask_pii_enabled else None

    for page in parsed.pages:
        raw_text = (page.text or "").strip()
        if len("".join(raw_text.split())) < 20:
            continue

        page_text = masker.mask(raw_text).masked_text if masker is not None else raw_text
        paragraphs = _split_paragraphs(page_text)
        if not paragraphs:
            continue

        buffer = ""
        buffer_heading = current_heading

        def _flush(text: str, heading: str | None, page_num: int) -> None:
            nonlocal next_index
            cleaned = text.strip()
            if not cleaned:
                return
            chunks.append(
                DocumentChunk(
                    chunk_index=next_index,
                    page_number=page_num,
                    section_heading=heading[:255] if heading else None,
                    content=cleaned,
                    token_estimate=max(1, len(cleaned) // 4),
                )
            )
            next_index += 1

        for para in paragraphs:
            first_line = para.splitlines()[0].strip() if para.splitlines() else ""
            para_heading = first_line if _is_section_heading(first_line) else None
            if para_heading and not buffer:
                current_heading = para_heading
                buffer_heading = current_heading

            if len(para) > chunk_size:
                if buffer:
                    _flush(buffer, buffer_heading, page.page_number)
                    buffer = ""
                if para_heading:
                    current_heading = para_heading
                for piece in _hard_split_text(para, chunk_size, effective_overlap):
                    _flush(piece, current_heading, page.page_number)
                buffer_heading = current_heading
                continue

            candidate = f"{buffer}\n\n{para}" if buffer else para
            if len(candidate) <= chunk_size:
                if not buffer:
                    buffer_heading = para_heading or current_heading
                buffer = candidate
                if para_heading:
                    current_heading = para_heading
            else:
                _flush(buffer, buffer_heading, page.page_number)
                overlap = _tail_overlap(buffer, effective_overlap)
                if para_heading:
                    current_heading = para_heading
                    buffer = para
                    buffer_heading = current_heading
                elif overlap and len(overlap) + 2 + len(para) <= chunk_size:
                    buffer = f"{overlap}\n\n{para}"
                    buffer_heading = current_heading
                else:
                    buffer = para
                    buffer_heading = current_heading

        if buffer:
            _flush(buffer, buffer_heading, page.page_number)

    return chunks
