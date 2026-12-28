"""Generalized deterministic reconciliation for contract/act extraction.

Applies universal/domain-level KZ (RU/KZ/EN) rules without benchmark literals
or aggressive letter-to-digit rewriting of alphanumeric document identifiers.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from invoice_intelligence.parser import ParsedDocument
from invoice_intelligence.schemas import ContractActExtraction, ExtractedParty

_MONTH_STEMS: list[tuple[str, int]] = [
    # Russian
    ("январ", 1),
    ("феврал", 2),
    ("март", 3),
    ("апрел", 4),
    ("мая", 5),
    ("май", 5),
    ("июн", 6),
    ("июл", 7),
    ("август", 8),
    ("сентябр", 9),
    ("октябр", 10),
    ("ноябр", 11),
    ("декабр", 12),
    # Kazakh
    ("қаңтар", 1),
    ("ақпан", 2),
    ("наурыз", 3),
    ("сәуір", 4),
    ("мамыр", 5),
    ("маусым", 6),
    ("шілде", 7),
    ("тамыз", 8),
    ("қыркүйек", 9),
    ("қазан", 10),
    ("қараша", 11),
    ("желтоқсан", 12),
]

_MONTH_ALT = "|".join(stem for stem, _ in _MONTH_STEMS)

_PER_UNIT_RE = re.compile(
    r"за\s+(?:одну\s+)?единиц|за\s+1\s*(?:шт|упак|флак|ед|метр|кг|литр)|"
    r"цена\s+за\s+(?:1\s+)?ед|стоимость\s+(?:одной\s+)?(?:единиц|упаковк|флакон)|"
    r"бірлік\s+бағасы|бір\s+(?:дана|бірлік)|per\s+unit|unit\s+price",
    re.I,
)
_AGG_TOTAL_RE = re.compile(
    r"общая\s+(?:сумма|стоимость)|всего(?:\s+(?:на\s+сумму|к\s+оплате))?|"
    r"\bитого\b|жалпы\s+сомасы|барлығы|grand\s+total|total\s+contract\s+value|"
    r"total\s+to\s+be\s+paid|total\s+amount|\btotal\s*:",
    re.I,
)
_TABLE_HEADER_COLS_RE = re.compile(
    r"\b(?:кол-во|количество|саны|qty|сумма|сомасы|total\s+price|"
    r"стоимость\s+с\s+ндс|ед\.?\s*изм)\b",
    re.I,
)
_CONTRACT_PRICE_RE = re.compile(
    r"(?:цена|стоимость|сумма)\s+договора|шарт(?:тың)?\s+сомасы|contract\s+(?:price|value)",
    re.I,
)
_OPEN_QTY_RE = re.compile(
    r"согласно\s+приложени|по\s+заявк|определяется\s+заявк|"
    r"қосымшаға\s+сәйкес|өтінім(?:ге)?\s+сәйкес|as\s+per\s+order|to\s+be\s+ordered",
    re.I,
)
_QTY_ONE_RE = re.compile(r"(?:количество|кол-во|саны|qty)[^\n]{0,20}\b1(?:\.00)?\b", re.I)

_NET_BEFORE_VAT_RE = re.compile(
    r"(?:стоимость|цена|сумма|подытог|итого|всего)\s+без\s+ндс",
    re.I,
)
_VAT_EXEMPT_RE = re.compile(
    r"без\s+ндс|ндс\s+не\s+облагает|не\s+является\s+плательщиком\s+ндс|"
    r"ққс[\s-]?сыз|ққс\s+салынбайды|without\s+vat|vat\s+exempt",
    re.I,
)
_VAT_ZERO_RE = re.compile(
    r"(?:ставка|размер)\s+ндс[^\n]{0,20}\b0\s*%|ндс\s*(?:\(|:)?\s*0\s*%|"
    r"ққс\s*(?:\(|:)?\s*0\s*%|vat\s*(?:\(|:)?\s*0\s*%",
    re.I,
)
_VAT_ANY_RE = re.compile(r"\bндс\b|\bққс\b|\bvat\b|\bbtw\b|\btva\b|\bgst\b", re.I)
_VAT_POS_RATE_RE = re.compile(
    r"(?:(?:ндс|ққс|vat)[^\n]{0,20}\b(?:5|10|12|16|20|21)\s*%"
    r"|\b(?:5|10|12|16|20|21)\s*%\s*(?:ндс|ққс|vat)\b)",
    re.I,
)


def _has_true_vat_exempt(text: str) -> bool:
    """Detect VAT-exempt clauses while ignoring net-amount labels like 'стоимость без НДС'."""
    cleaned = _NET_BEFORE_VAT_RE.sub(" ", text)
    return bool(_VAT_EXEMPT_RE.search(cleaned))

_IBAN_RE = re.compile(r"^KZ\d{2}[A-Z0-9]{16}$")
_BIC_RE = re.compile(r"^[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?$")
_KBE_RE = re.compile(r"^(?:kbe|кбе)\s*\d*$", re.I)
_TWELVE_DIGITS_RE = re.compile(r"^\d{12}$")

_TITLE_ANCHOR_RE = re.compile(
    r"\bдоговор\b|\bкелісім[\s-]?шарт\b|туралы\s+шарт\w*|қосымша\s+келісім|"
    r"\bконтракт\b|\bакт\b|\bсч[её]т\b|\binvoice\b",
    re.I,
)
_ANNEX_HEADER_RE = re.compile(
    r"(?:приложение|қосымша)\s*(?:№|N|#)?\s*\d*[^\n]{0,60}"
    r"(?:к\s+договору|келісімшартқа|договор[ау])",
    re.I,
)
_PREAMBLE_DISTRACTOR_RE = re.compile(
    r"(?:протокол|письм[оа]|доверенност|распоряжени|решени|постановлени|"
    r"приказ|свидетельств|закон|кодекс|заң\w*|хаттама|сенімхат|бұйрық|қаулы|хат)",
    re.I,
)
_STATUTORY_NUM_RE = re.compile(
    r"\b(?:заң\w*|закон\w*|кодекс\w*|приказ\w*|бұйрық\w*|қаулы\w*|постановлени\w*)\b",
    re.I,
)
_SAFE_DATE_HOMOGLYPH_RE = re.compile(
    rf"([«\"']\s*)[ОоO](\d\s*[»\"']\s+(?:{_MONTH_ALT})\w*\s+\d{{4}})",
    re.I,
)
_TEXT_DATE_RE = re.compile(
    rf"[«\"']?\s*(\d{{1,2}})\s*[»\"']?\s*((?:{_MONTH_ALT})\w*)\s*(\d{{4}})",
    re.I,
)
_QUOTED_NUMERIC_DATE_RE = re.compile(
    r"[«\"']\s*(\d{1,2})\s*[»\"']\s*(\d{2})\s*[.\-/]?\s*(\d{4})"
)
_NUMERIC_DATE_RE = re.compile(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.(\d{4})(?!\d)")
_ISO_DATE_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_ID_CHAR = r"A-Za-zА-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ0-9"
_HEADER_NUM_RE = re.compile(
    rf"(?:№|N|#)\s*([{_ID_CHAR}](?:[{_ID_CHAR}/]|\s*-\s*(?=[{_ID_CHAR}])){{1,32}})",
    re.I,
)
_DOC_PREFIX_RE = re.compile(
    r"^\s*(?:договор(?:\s+поставки(?:\s+товаров)?)?|келісімшарт|контракт|"
    r"акт(?:\s+выполненных\s+работ|\s+оказанных\s+услуг)?|"
    r"сч[её]т(?:\s+на\s+оплату)?)\s*",
    re.I,
)
_NUM_SIGN_PREFIX_RE = re.compile(r"^\s*[№#]\s*")
_ACT_PERIOD_RE = re.compile(
    rf"\bза\s+((?:{_MONTH_ALT})\w*)\s+(?:месяц\s+)?(\d{{4}})\s*(?:год|г\.?)?",
    re.I,
)
_AMOUNT_TOKEN_RE = re.compile(r"(?<!\d)(\d{1,3}(?:[\s\u00a0]\d{3})+|\d+)(?:[.,](\d{1,2}))?(?!\d)")


ExtractionMethod = Literal[
    "llm",
    "ocr_regex",
    "hybrid_agreed",
    "cross_page_reconciled",
    "deterministic_rule",
]


class ReconciliationMeta(BaseModel):
    """Audit metadata emitted by deterministic contract/act reconciliation."""

    notes: list[str] = Field(default_factory=list)
    field_methods: dict[str, ExtractionMethod] = Field(default_factory=dict)
    conflicts: dict[str, list[str]] = Field(default_factory=dict)
    unit_price_only_demoted: bool = False
    ocr_confidence_overrides: dict[str, float] = Field(default_factory=dict)


def _month_from_word(word: str) -> int | None:
    low = word.lower()
    for stem, num in _MONTH_STEMS:
        if low.startswith(stem):
            return num
    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    if year < 1990 or year > 2050:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def normalize_date_homoglyphs(text: str) -> str:
    """Fix Cyrillic/Latin O->0 ONLY inside strict quoted date patterns («О2» августа 2022)."""
    return _SAFE_DATE_HOMOGLYPH_RE.sub(r"\g<1>0\2", text)


def _sentence_window(txt: str, start: int, end: int, pad: int = 140) -> str:
    """Return surrounding sentence/clause without crossing hard sentence boundaries."""
    left_lim = max(0, start - pad)
    right_lim = min(len(txt), end + pad)
    left_chunk = txt[left_lim:start]
    right_chunk = txt[end:right_lim]
    # Break at sentence-ending period followed by whitespace + uppercase letter, or blank line.
    left_breaks = list(re.finditer(r"(?:\.\s+(?=[А-ЯЁA-ZӘІҢҒҮҰҚӨҺ])|\n{2,}|;\s*\n)", left_chunk))
    if left_breaks:
        left_lim = left_lim + left_breaks[-1].end()
    right_break = re.search(r"(?:\.\s+(?=[А-ЯЁA-ZӘІҢҒҮҰҚӨҺ])|\n{2,}|;\s*\n)", right_chunk)
    if right_break:
        right_lim = end + right_break.start() + 1
    return txt[left_lim:right_lim]


def _find_amount_line_contexts(
    value: Decimal, parsed: ParsedDocument
) -> list[tuple[str, str, str]]:
    """Find (line_text, prev_line, sentence_window) for each literal occurrence of an amount."""
    target = value.quantize(Decimal("0.01"))
    contexts: list[tuple[str, str, str]] = []
    for page in parsed.pages:
        txt = page.text
        for m in _AMOUNT_TOKEN_RE.finditer(txt):
            int_part = re.sub(r"[\s\u00a0]+", "", m.group(1))
            frac = m.group(2) or "00"
            if len(frac) == 1:
                frac += "0"
            try:
                cand = Decimal(f"{int_part}.{frac}")
            except Exception:
                continue
            if cand == target:
                line_start = txt.rfind("\n", 0, m.start()) + 1
                line_end = txt.find("\n", m.end())
                if line_end == -1:
                    line_end = len(txt)
                line_text = txt[line_start:line_end]
                if line_start > 0:
                    prev_end = line_start - 1
                    prev_start = txt.rfind("\n", 0, prev_end) + 1
                    prev_line = txt[prev_start:prev_end]
                else:
                    prev_line = ""
                contexts.append((line_text, prev_line, _sentence_window(txt, m.start(), m.end())))
    return contexts


def reconcile_contract_amounts(
    extracted: ContractActExtraction,
    parsed: ParsedDocument,
) -> tuple[ContractActExtraction, list[str], bool]:
    """Demote unit-price-only amounts out of ``total_amount`` without overfitting to doc IDs.

    Preserves ``total_amount == unit_price`` when an explicit aggregate total or qty == 1
    total exists in the document, and ignores multi-column table header lines.
    """
    notes: list[str] = []
    if extracted.total_amount is None:
        return extracted, notes, False

    if extracted.unit_price is not None and extracted.unit_price.quantize(
        Decimal("0.01")
    ) != extracted.total_amount.quantize(Decimal("0.01")):
        return extracted, notes, False

    contexts = _find_amount_line_contexts(extracted.total_amount, parsed)
    if not contexts:
        return extracted, notes, False

    full_text = parsed.text
    has_per_unit_ctx = False
    has_clean_agg_ctx = False

    for line_text, prev_line, win in contexts:
        alpha_count = sum(1 for ch in line_text if ch.isalpha())
        local_ctx = f"{prev_line}\n{line_text}" if alpha_count < 3 else line_text
        if _AGG_TOTAL_RE.search(local_ctx) and not _PER_UNIT_RE.search(line_text):
            has_clean_agg_ctx = True
            continue

        # Strip multi-column table header lines so "Цена за ед. | Сумма" never taints totals.
        clean_win = "\n".join(
            ln
            for ln in win.splitlines()
            if not (_PER_UNIT_RE.search(ln) and _TABLE_HEADER_COLS_RE.search(ln))
        )
        per_unit_here = bool(_PER_UNIT_RE.search(clean_win))
        agg_here = bool(_AGG_TOTAL_RE.search(clean_win))
        contract_price_here = bool(_CONTRACT_PRICE_RE.search(clean_win))
        if per_unit_here:
            has_per_unit_ctx = True
            # Even if the sentence starts with "Стоимость договора ... X ... за единицу",
            # a per-unit qualifier disqualifies it as a standalone aggregate total.
            continue
        if agg_here or contract_price_here:
            has_clean_agg_ctx = True

    if has_per_unit_ctx and not has_clean_agg_ctx:
        # Preserve valid qty=1 total if the spec clearly states qty == 1 without open-ended qty.
        has_open_qty = bool(_OPEN_QTY_RE.search(full_text))
        has_qty_one = bool(_QTY_ONE_RE.search(full_text))
        if has_qty_one and not has_open_qty:
            return extracted, notes, False

        notes.append("unit_price_only_demoted")
        updated = extracted.model_copy(
            update={
                "unit_price": extracted.unit_price or extracted.total_amount,
                "total_amount": None,
            }
        )
        return updated, notes, True

    return extracted, notes, False


def reconcile_contract_vat(
    extracted: ContractActExtraction,
    parsed: ParsedDocument,
) -> tuple[ContractActExtraction, list[str], dict[str, str]]:
    """Apply deterministic RU/KZ/EN VAT marker resolution and hallucination sanity checks."""
    notes: list[str] = []
    methods: dict[str, str] = {}
    text = parsed.text
    updates: dict[str, object] = {}

    has_exempt = _has_true_vat_exempt(text)
    has_zero = bool(_VAT_ZERO_RE.search(text))
    has_pos_rate = bool(_VAT_POS_RATE_RE.search(text))
    has_any_vat = bool(_VAT_ANY_RE.search(text))

    if has_zero and not has_pos_rate:
        if extracted.vat_mode != "zero_0":
            updates["vat_mode"] = "zero_0"
            updates["vat_amount"] = Decimal("0")
            notes.append("vat_mode_rule_zero_0")
            methods["vat_mode"] = "deterministic_rule"
    elif has_exempt and not has_pos_rate:
        if extracted.vat_mode != "exempt":
            updates["vat_mode"] = "exempt"
            updates["vat_amount"] = None
            notes.append("vat_mode_rule_exempt")
            methods["vat_mode"] = "deterministic_rule"
    elif not has_any_vat and extracted.vat_mode != "unknown":
        updates["vat_mode"] = "unknown"
        updates["vat_amount"] = None
        notes.append("vat_mode_rule_unknown")
        methods["vat_mode"] = "deterministic_rule"

    final_vat_amount = updates.get("vat_amount", extracted.vat_amount)
    if (
        extracted.total_amount is not None
        and isinstance(final_vat_amount, Decimal)
        and final_vat_amount >= extracted.total_amount
    ):
        updates["vat_amount"] = None
        notes.append("vat_amount_exceeds_total_cleared")

    if not updates:
        return extracted, notes, methods
    return extracted.model_copy(update=updates), notes, methods


def _clean_party(party: ExtractedParty) -> tuple[ExtractedParty, bool]:
    changed = False
    bin_val = party.bin_iin
    iban_val = party.iban

    if bin_val is not None:
        compact_bin = re.sub(r"\s+", "", bin_val).upper()
        if _IBAN_RE.match(compact_bin):
            iban_is_junk = (
                not iban_val
                or "@" in iban_val
                or bool(_KBE_RE.match(iban_val.strip()))
                or bool(_BIC_RE.match(iban_val.replace(" ", "").upper()))
            )
            if iban_is_junk:
                iban_val = compact_bin
            bin_val = None
            changed = True
        elif _TWELVE_DIGITS_RE.match(compact_bin):
            if compact_bin != bin_val:
                bin_val = compact_bin
                changed = True
        elif not compact_bin.isdigit():
            bin_val = None
            changed = True

    if iban_val is not None:
        stripped = iban_val.strip()
        compact_iban = re.sub(r"\s+", "", stripped).upper()
        # Strip trailing currency annotations like "(KZT)" only if prefix is a valid IBAN.
        compact_iban = re.sub(r"\([A-Z]{3}\)$", "", compact_iban)
        if "@" in stripped or _KBE_RE.match(stripped) or _BIC_RE.match(compact_iban):
            iban_val = None
            changed = True
        elif re.match(r"^KZT\d", compact_iban):
            # Common 1C/OCR artifact where currency code KZT sits immediately before digits.
            iban_val = None
            changed = True
        elif compact_iban != iban_val:
            iban_val = compact_iban
            changed = True

    if not changed:
        return party, False
    return ExtractedParty(name=party.name, bin_iin=bin_val, iban=iban_val), True


def reconcile_party_identifiers(
    extracted: ContractActExtraction,
) -> tuple[ContractActExtraction, list[str]]:
    """Normalize BIN/IIN spacing and strip obviously misplaced BIC/email/KBE tokens."""
    notes: list[str] = []
    sup, sup_changed = _clean_party(extracted.supplier)
    buy, buy_changed = _clean_party(extracted.buyer)
    if sup_changed:
        notes.append("supplier_id_normalized")
    if buy_changed:
        notes.append("buyer_id_normalized")
    if not (sup_changed or buy_changed):
        return extracted, notes
    return extracted.model_copy(update={"supplier": sup, "buyer": buy}), notes


def _extract_dates_from_text(text: str) -> list[date]:
    norm = normalize_date_homoglyphs(text)
    found: list[date] = []
    for m in _TEXT_DATE_RE.finditer(norm):
        month = _month_from_word(m.group(2))
        if month is not None:
            d = _safe_date(int(m.group(3)), month, int(m.group(1)))
            if d is not None:
                found.append(d)
    for m in _NUMERIC_DATE_RE.finditer(norm):
        d = _safe_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if d is not None:
            found.append(d)
    for m in _QUOTED_NUMERIC_DATE_RE.finditer(norm):
        d = _safe_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if d is not None:
            found.append(d)
    for m in _ISO_DATE_RE.finditer(norm):
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d is not None:
            found.append(d)
    return found


def _extract_number_from_header(text: str) -> str | None:
    for m in _HEADER_NUM_RE.finditer(text):
        ctx = text[max(0, m.start() - 30) : min(len(text), m.end() + 25)]
        if _STATUTORY_NUM_RE.search(ctx):
            continue
        raw = re.sub(r"\s*-\s*", "-", m.group(1).strip()).rstrip(".,;:")
        # Strip trailing glued OCR preposition suffixes like "OT" / "OR" / "ОТ".
        raw = re.sub(r"(?:OT|OR|ОТ)$", "", raw)
        if len(raw) >= 2 and any(ch.isdigit() for ch in raw):
            return raw
    return None


def _collect_anchored_header_text(page_text: str, max_chars: int = 450) -> str:
    """Locate header window anchored on document title (not hardcoded y-coordinate)."""
    m = _TITLE_ANCHOR_RE.search(page_text[:1200])
    if not m:
        return page_text[:max_chars]
    start = max(0, m.start() - 40)
    end = min(len(page_text), m.end() + 360)
    # Stop before preamble legal body if recognizable.
    slice_text = page_text[start:end]
    preamble_cut = re.search(
        r"\b(?:мы,\s*нижеподписавшиеся|товарищество\s+с\s+ограниченной|"
        r"акционерное\s+общество|акционерлік\s+қоғамы|ақ|бұдан\s+әрі|"
        r"общественный\s+фонд|государственное\s+учреждение|"
        r"индивидуальный\s+предприниматель|именуем\w+\s+в\s+дальнейшем|"
        r"сенімхат|доверенност\w+|"
        r"тоо|ао|ип|ооо|жшс|жауапкершілігі\s+шектеулі)\b",
        slice_text,
        re.I,
    )
    if preamble_cut and preamble_cut.start() >= 10:
        slice_text = slice_text[: preamble_cut.start()]
    return slice_text


def _find_annex_header_candidates(
    parsed: ParsedDocument,
) -> tuple[list[tuple[int, str]], list[tuple[int, date]]]:
    """Collect contract number & date candidates from attachment reference headers."""
    numbers: list[tuple[int, str]] = []
    dates: list[tuple[int, date]] = []
    for page in parsed.pages[1:]:
        for m in _ANNEX_HEADER_RE.finditer(page.text):
            start = m.start()
            end = min(len(page.text), m.end() + 140)
            snippet = page.text[start:end]
            # Restrict to lines before the attachment title itself (e.g. СПЕЦИФИКАЦИЯ / АКТ).
            num = _extract_number_from_header(snippet[m.end() - start - 5 :])
            if num:
                numbers.append((page.page_number, num))
            for dt in _extract_dates_from_text(snippet):
                dates.append((page.page_number, dt))
    return numbers, dates


def _find_preamble_distractor_dates(parsed: ParsedDocument) -> set[date]:
    distractors: set[date] = set()
    if not parsed.pages:
        return distractors
    p1 = parsed.pages[0].text
    for m in _PREAMBLE_DISTRACTOR_RE.finditer(p1):
        snippet = p1[max(0, m.start() - 40) : min(len(p1), m.end() + 100)]
        for dt in _extract_dates_from_text(snippet):
            distractors.add(dt)
    return distractors


_NOISY_DOC_NUMBER_RE = re.compile(
    r"^\s*\(контракт\)|\bоферты\s+от\b|\bприложени\w+\s*№",
    re.I,
)


def _is_noisy_doc_number(val: str) -> bool:
    return (
        len(val) > 45
        or len(val.split()) >= 4
        or "«" in val
        or "»" in val
        or bool(_NOISY_DOC_NUMBER_RE.search(val))
    )


def _is_clean_number(val: str) -> bool:
    if not any(ch.isdigit() for ch in val):
        return False
    return not bool(re.search(r"[^A-Za-zА-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ0-9\-/]", val))


def _number_matches_suffix(short_num: str, long_num: str) -> bool:
    a = re.sub(r"\s+", "", short_num).upper()
    b = re.sub(r"\s+", "", long_num).upper()
    return len(b) > len(a) and (b.endswith(a) or (len(a) >= 3 and a in b))


def reconcile_header_date_and_number(
    extracted: ContractActExtraction,
    parsed: ParsedDocument,
) -> tuple[ContractActExtraction, list[str], dict[str, str], dict[str, list[str]]]:
    """Cross-check header date/number against anchored P1, annex headers, and preamble distractors.

    NEVER rewrites letters inside ``document_number`` (preserves genuine IDs like D-402/26).
    """
    notes: list[str] = []
    methods: dict[str, str] = {}
    conflicts: dict[str, list[str]] = {}
    updates: dict[str, object] = {}

    if not parsed.pages:
        return extracted, notes, methods, conflicts

    p1_header = _collect_anchored_header_text(parsed.pages[0].text)
    p1_num = _extract_number_from_header(p1_header)
    annex_nums, annex_dates = _find_annex_header_candidates(parsed)
    distractors = _find_preamble_distractor_dates(parsed)
    p1_dates = [d for d in _extract_dates_from_text(p1_header) if d not in distractors]

    # --- Date reconciliation ---
    # Unique dates found in primary P1 header or annex reference headers.
    trusted_date_pool: set[date] = set(p1_dates) | {d for _, d in annex_dates}
    all_doc_dates: set[date] = set(_extract_dates_from_text(parsed.text))
    unique_annex_dates = sorted({d for _, d in annex_dates})

    # Check act body period ("за март месяц 2022 года").
    if extracted.document_type == "act":
        pm = _ACT_PERIOD_RE.search(parsed.pages[0].text)
        if pm and extracted.document_date is not None:
            p_month = _month_from_word(pm.group(1))
            p_year = int(pm.group(2))
            if p_month is not None and (
                extracted.document_date.month != p_month or extracted.document_date.year != p_year
            ):
                # Allow next-month early act signing if date is from header (day <= 15).
                next_yr = extracted.document_date.year
                next_mo = extracted.document_date.month
                is_next_month_early = (
                    (p_year == next_yr and next_mo == p_month + 1)
                    or (p_month == 12 and next_yr == p_year + 1 and next_mo == 1)
                ) and extracted.document_date.day <= 15
                if not is_next_month_early:
                    conflicts.setdefault("document_date", []).append("act_period_mismatch")
                    notes.append("act_period_date_mismatch")

    cur_date = extracted.document_date
    if p1_dates:
        # Clean P1 header date takes priority over noisy LLM substitution (e.g. «О2» августа 2022).
        if len(set(p1_dates)) == 1 and cur_date != p1_dates[0]:
            updates["document_date"] = p1_dates[0]
            cur_date = p1_dates[0]
            notes.append("document_date_from_p1_header")
            methods["document_date"] = "ocr_regex"
        elif cur_date in p1_dates:
            methods["document_date"] = "hybrid_agreed"
    elif cur_date is not None and cur_date in distractors and cur_date not in trusted_date_pool:
        # LLM grabbed a protocol/letter/POA date instead of null!
        if len(unique_annex_dates) == 1:
            updates["document_date"] = unique_annex_dates[0]
            cur_date = unique_annex_dates[0]
            notes.append("document_date_replaced_distractor_with_annex")
            methods["document_date"] = "cross_page_reconciled"
        elif len(unique_annex_dates) > 1:
            updates["document_date"] = None
            cur_date = None
            conflicts.setdefault("document_date", []).append("conflicting_annex_dates")
            notes.append("document_date_distractor_rejected_ambiguous")
        else:
            updates["document_date"] = None
            cur_date = None
            notes.append("document_date_distractor_rejected")
    elif cur_date is not None and cur_date not in all_doc_dates:
        # Pure LLM hallucination: date does not appear anywhere in the document text.
        if len(unique_annex_dates) == 1:
            updates["document_date"] = unique_annex_dates[0]
            cur_date = unique_annex_dates[0]
            notes.append("document_date_replaced_ungrounded_with_annex")
            methods["document_date"] = "cross_page_reconciled"
        else:
            updates["document_date"] = None
            cur_date = None
            notes.append("document_date_ungrounded_rejected")
            if len(unique_annex_dates) > 1:
                conflicts.setdefault("document_date", []).append("conflicting_annex_dates")
    elif cur_date is None and annex_dates:
        if len(unique_annex_dates) == 1:
            updates["document_date"] = unique_annex_dates[0]
            cur_date = unique_annex_dates[0]
            notes.append("document_date_filled_from_annex")
            methods["document_date"] = "cross_page_reconciled"
        else:
            conflicts.setdefault("document_date", []).append("conflicting_annex_dates")

    # Detect cross-page conflicts between P1 header and annex dates.
    if len(trusted_date_pool) > 1:
        conflicts.setdefault("document_date", []).append("cross_page_date_conflict")

    # --- Number reconciliation (strictly NO letter->digit homoglyph rewriting!) ---
    cur_num = extracted.document_number
    if cur_num is not None:
        stripped_num = _DOC_PREFIX_RE.sub("", cur_num)
        stripped_num = _NUM_SIGN_PREFIX_RE.sub("", stripped_num)
        compact_num = re.sub(r"\s*-\s*", "-", stripped_num.strip())
        if compact_num != cur_num:
            updates["document_number"] = compact_num or None
            cur_num = compact_num or None
            notes.append("document_number_prefix_or_ws_normalized")

    if cur_num is not None and _is_noisy_doc_number(cur_num):
        if extracted.document_type == "contract" and p1_num and _is_clean_number(p1_num):
            updates["document_number"] = p1_num
            cur_num = p1_num
            notes.append("document_number_noisy_replaced_with_p1")
            methods["document_number"] = "ocr_regex"
        else:
            updates["document_number"] = None
            cur_num = None
            notes.append("document_number_noisy_clause_cleared")

    if cur_num is not None and annex_nums:
        clean_annex = [n for _, n in annex_nums if _is_clean_number(n)]
        # Upgrade only when the annex clearly holds a strictly more complete matching ID
        # (e.g. "9-02-35" -> "09-02-35"), never overwriting unrelated identifiers.
        for cand in clean_annex:
            if _number_matches_suffix(cur_num, cand):
                updates["document_number"] = cand
                cur_num = cand
                notes.append("document_number_completed_from_annex")
                methods["document_number"] = "cross_page_reconciled"
                break
        p1_cmp = re.sub(r"\s+", "", p1_num).upper() if p1_num else None
        cur_cmp = re.sub(r"\s+", "", cur_num).upper() if cur_num else None
        if p1_cmp and cur_cmp and p1_cmp == cur_cmp:
            methods.setdefault("document_number", "hybrid_agreed")
    elif cur_num is None and p1_num and _is_clean_number(p1_num):
        if extracted.document_type == "contract":
            updates["document_number"] = p1_num
            notes.append("document_number_filled_from_p1")
            methods["document_number"] = "ocr_regex"

    if not updates:
        return extracted, notes, methods, conflicts
    return extracted.model_copy(update=updates), notes, methods, conflicts


def reconcile_contract_act(
    extracted: ContractActExtraction,
    parsed: ParsedDocument,
) -> tuple[ContractActExtraction, ReconciliationMeta]:
    """Run all generalized deterministic reconciliation passes on a ContractActExtraction."""
    meta = ReconciliationMeta()

    cur, amt_notes, demoted = reconcile_contract_amounts(extracted, parsed)
    meta.notes.extend(amt_notes)
    meta.unit_price_only_demoted = demoted
    if demoted:
        meta.field_methods["total_amount"] = "deterministic_rule"
        meta.field_methods["unit_price"] = "deterministic_rule"

    cur, vat_notes, vat_methods = reconcile_contract_vat(cur, parsed)
    meta.notes.extend(vat_notes)
    for k, v in vat_methods.items():
        meta.field_methods[k] = v  # type: ignore[assignment]

    cur, id_notes = reconcile_party_identifiers(cur)
    meta.notes.extend(id_notes)

    cur, hdr_notes, hdr_methods, hdr_conflicts = reconcile_header_date_and_number(cur, parsed)
    meta.notes.extend(hdr_notes)
    for k, v in hdr_methods.items():
        meta.field_methods[k] = v  # type: ignore[assignment]
    for k, vals in hdr_conflicts.items():
        meta.conflicts.setdefault(k, []).extend(vals)

    return cur, meta
