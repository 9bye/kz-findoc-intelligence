"""Page windowing and conservative token-budget guard for multi-page PDFs."""

import math
import re

from pydantic import BaseModel

from invoice_intelligence.parser import ParsedDocument, ParsedPage
from invoice_intelligence.router import DocumentType

DEFAULT_MAX_WINDOW_CHARS = 10_500

# Calibrated conservatively for noisy Cyrillic OCR (~0.49 tok/char on qwen2.5:3b;
# up to ~0.60 tok/char observed on dense Kazakh Cyrillic with qwen3:4b).
_TOKENS_PER_CHAR_UPPER_BOUND = 0.52
_KAZAKH_CYRILLIC_TOKENS_PER_CHAR = 0.62
_PROMPT_AND_OUTPUT_OVERHEAD_TOKENS = 1_950


def max_window_chars_for_ctx(num_ctx: int) -> int:
    """Compute conservative max document chars that fit safely inside ``num_ctx``."""
    doc_token_budget = max(800, num_ctx - _PROMPT_AND_OUTPUT_OVERHEAD_TOKENS)
    return int(doc_token_budget / _KAZAKH_CYRILLIC_TOKENS_PER_CHAR)

_SPEC_RE = re.compile(r"спецификац|техникалық\s+ерекшелік|ерекшелік", re.I)
_MONEY_MARKER_RE = re.compile(
    r"общая\s+сумма|стоимость\s+договора|цена\s+договора|сумма\s+договора|"
    r"жалпы\s+сомасы|шарт\s+сомасы|барлығы|"
    r"итого|всего\s+к\s+оплате|всего\s+на\s+сумму",
    re.I,
)
_REQUISITE_RE = re.compile(
    r"реквизит|юридические\s+адреса|заңды\s+мекенжай|\bбин\b|\bиин\b|\bиик\b|"
    r"\bбсн\b|\bжсн\b|\bжск\b|\biban\b",
    re.I,
)
_CURRENCY_RE = re.compile(
    r"\bндс\b|\bққс\b|тенге|теңге|рублей|\brub\b|\bkzt\b|\busd\b|\beur\b",
    re.I,
)
_FORM_MARKER_RE = re.compile(
    r"форма\b|акт\s+при[её]ма[\s-]+передачи|акт\s+оказанных\s+услуг|"
    r"қабылдау[\s-]+тапсыру\s+акт|\bзаявка\b|өтінім",
    re.I,
)
_UNDERSCORE_RUN_RE = re.compile(r"_{3,}")
_FILLED_MONEY_RE = re.compile(
    r"(?:итого|всего|сумма|сомасы|барлығы|total).{0,40}\d[\d\s]{3,}",
    re.I | re.S,
)


def _is_blank_template_page(text: str) -> bool:
    """Detect unfilled fill-in annex forms by blank-line density, independent of annex number."""
    if not _FORM_MARKER_RE.search(text):
        return False
    # Never penalize a page that actually carries a filled financial total.
    if _FILLED_MONEY_RE.search(text):
        return False
    runs = _UNDERSCORE_RUN_RE.findall(text)
    long_runs = sum(1 for r in runs if len(r) >= 4)
    return len(runs) >= 3 or long_runs >= 2


class WindowedDocument(BaseModel):
    """Windowed document text staying safely inside the model context budget."""

    text: str
    selected_pages: list[int]
    total_pages: int
    original_chars: int
    windowed_chars: int
    estimated_tokens: int
    was_truncated: bool


def estimate_tokens(text: str) -> int:
    """Conservatively estimate prompt tokens for Cyrillic/Latin OCR text."""
    return math.ceil(len(text) * _TOKENS_PER_CHAR_UPPER_BOUND)


def _score_page(page: ParsedPage, document_type: DocumentType) -> int:
    score = 0
    if page.page_number == 1:
        score += 1000
    elif page.page_number == 2:
        score += 400

    if _SPEC_RE.search(page.text):
        score += 350
    if _MONEY_MARKER_RE.search(page.text):
        score += 300
    if _REQUISITE_RE.search(page.text):
        score += 150
    if _CURRENCY_RE.search(page.text):
        score += 80
    if document_type == "contract" and _is_blank_template_page(page.text):
        score -= 250
    return score


def _format_page(page: ParsedPage, total_pages: int) -> str:
    return f"[Страница {page.page_number}/{total_pages}]\n{page.text}"


def select_page_window(
    parsed: ParsedDocument,
    document_type: DocumentType = "invoice",
    max_chars: int = DEFAULT_MAX_WINDOW_CHARS,
) -> WindowedDocument:
    """Keep short documents intact and select high-signal pages for long contracts."""
    original_chars = len(parsed.text)
    if not parsed.pages:
        if original_chars <= max_chars:
            text = parsed.text
            truncated = False
        else:
            text = parsed.text[:max_chars]
            truncated = True
        return WindowedDocument(
            text=text,
            selected_pages=[],
            total_pages=parsed.page_count,
            original_chars=original_chars,
            windowed_chars=len(text),
            estimated_tokens=estimate_tokens(text),
            was_truncated=truncated,
        )

    non_empty = [p for p in parsed.pages if p.text.strip()]
    if not non_empty:
        return WindowedDocument(
            text="",
            selected_pages=[],
            total_pages=parsed.page_count,
            original_chars=original_chars,
            windowed_chars=0,
            estimated_tokens=0,
            was_truncated=False,
        )

    if original_chars <= max_chars:
        text = "\n\n".join(p.text for p in non_empty)
        return WindowedDocument(
            text=text,
            selected_pages=[p.page_number for p in non_empty],
            total_pages=parsed.page_count,
            original_chars=original_chars,
            windowed_chars=len(text),
            estimated_tokens=estimate_tokens(text),
            was_truncated=False,
        )

    ranked = sorted(
        non_empty,
        key=lambda p: (_score_page(p, document_type), -p.page_number),
        reverse=True,
    )
    selected: list[ParsedPage] = []
    used_chars = 0

    for page in ranked:
        # Never spend truncated context budget on blank annex templates (score < 0).
        if selected and _score_page(page, document_type) < 0:
            continue
        block = _format_page(page, parsed.page_count)
        separator = 2 if selected else 0
        if not selected and len(block) > max_chars:
            # Ensure Page 1 is always represented even if a single page exceeds max_chars.
            header = f"[Страница {page.page_number}/{parsed.page_count}]\n"
            trimmed_body = page.text[: max(0, max_chars - len(header))]
            selected.append(
                page.model_copy(update={"text": trimmed_body, "char_count": len(trimmed_body)})
            )
            used_chars = len(header) + len(trimmed_body)
            break
        if used_chars + separator + len(block) <= max_chars:
            selected.append(page)
            used_chars += separator + len(block)

    selected_sorted = sorted(selected, key=lambda p: p.page_number)
    text = "\n\n".join(_format_page(p, parsed.page_count) for p in selected_sorted)
    return WindowedDocument(
        text=text,
        selected_pages=[p.page_number for p in selected_sorted],
        total_pages=parsed.page_count,
        original_chars=original_chars,
        windowed_chars=len(text),
        estimated_tokens=estimate_tokens(text),
        was_truncated=True,
    )
