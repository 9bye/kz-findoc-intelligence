"""Evidence-based field grounding and transparent hard-gate human-in-the-loop statuses.

Avoids self-reported LLM confidence and avoids tuned multi-weight formulas.
"""

import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from invoice_intelligence.parser import ParsedDocument
from invoice_intelligence.pii import mask_pii
from invoice_intelligence.reconciler import ReconciliationMeta
from invoice_intelligence.schemas import ContractActExtraction, Invoice
from invoice_intelligence.validator import DiscrepancyReport

ReviewStatus = Literal["auto_accepted", "needs_review", "rejected", "missing", "ambiguous"]

_DEFAULT_MIN_OCR_CONFIDENCE = 0.85
_MAX_SNIPPET_CHARS = 160
_NON_PII_FIELDS = frozenset(
    {
        "document_number",
        "invoice_number",
        "document_date",
        "invoice_date",
        "currency",
        "total_amount",
        "unit_price",
        "vat_mode",
        "vat_amount",
    }
)
_MONTH_RU_KZ: dict[int, tuple[str, ...]] = {
    1: ("январ", "қаңтар", "jan"),
    2: ("феврал", "ақпан", "feb"),
    3: ("март", "наурыз", "mar"),
    4: ("апрел", "сәуір", "apr"),
    5: ("ма[йя]", "мамыр", "may"),
    6: ("июн", "маусым", "jun"),
    7: ("июл", "шілде", "jul"),
    8: ("август", "тамыз", "aug"),
    9: ("сентябр", "қыркүйек", "sep"),
    10: ("октябр", "қазан", "oct"),
    11: ("ноябр", "қараша", "nov"),
    12: ("декабр", "желтоқсан", "dec"),
}
_CURRENCY_PATTERNS: dict[str, str] = {
    "KZT": r"тенге|теңге|\bkzt\b|\bтг\.?|₸",
    "RUB": r"руб(?:\.|лей|ля)?|\brub\b|₽",
    "USD": r"\busd\b|\$|доллар",
    "EUR": r"\beur\b|€|евро",
    "GBP": r"\bgbp\b|£",
    "INR": r"\binr\b|\brs\.?\b|₹",
    "CNY": r"\bcny\b|¥",
}
_NUMBER_ARTIFACT_RE = re.compile(r"\d\.\d+-\d|[{}\[\]|«»()]")
_NUMBER_DATE_CLAUSE_RE = re.compile(r"\bот\s+\d{1,2}[.\-/]\d{1,2}[.\-/]\d{2,4}", re.I)
_IBAN_ANY_RE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")
_ALNUM_KZ = r"A-Za-z0-9А-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ"
_MATH_ERROR_CODES = frozenset(
    {"LINE_ITEM_MATH", "SUBTOTAL_MISMATCH", "TOTAL_MISMATCH", "VAT_MISMATCH"}
)
_SUPPLIER_ANCHOR_RE = re.compile(
    r"\b(?:поставщик|жеткізуші|supplier|исполнитель|продавец|бенефициар)\b",
    re.I,
)
_BUYER_ANCHOR_RE = re.compile(
    r"\b(?:покупатель|сатып\s+алушы|buyer|заказчик|клиент|плательщик)\b",
    re.I,
)
_ZERO_EXEMPT_VAT_TEXT_RE = re.compile(
    r"без\s+ндс|ндс\s+не\s+облагает|ққс[\s-]?сыз|ққс\s+салынбайды|"
    r"without\s+vat|vat\s+exempt|(?:ндс|ққс|vat)[^\n]{0,20}\b0\s*%",
    re.I,
)


class FieldEvidence(BaseModel):
    """Grounded provenance and review decision for a single extracted field."""

    field_name: str
    value: Any | None = None
    source_page: int | None = None
    source_bbox: tuple[float, float, float, float] | None = None
    source_text: str | None = None
    extraction_method: str = "llm"
    ocr_confidence: float | None = None
    review_status: ReviewStatus = "missing"
    review_reasons: list[str] = Field(default_factory=list)


def _safe_snippet(text: str, field_name: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if field_name in _NON_PII_FIELDS:
        cleaned = mask_pii(cleaned).masked_text
    if len(cleaned) > _MAX_SNIPPET_CHARS:
        return cleaned[: _MAX_SNIPPET_CHARS - 1] + "…"
    return cleaned


def _search_pattern(
    pattern: re.Pattern[str],
    parsed: ParsedDocument,
) -> tuple[int | None, tuple[float, float, float, float] | None, str | None, float | None]:
    for page in parsed.pages:
        if page.ocr_blocks:
            for blk in page.ocr_blocks:
                if pattern.search(blk.text):
                    return page.page_number, blk.bbox, blk.text, blk.confidence
        if pattern.search(page.text):
            m = pattern.search(page.text)
            if m:
                start = max(0, m.start() - 40)
                end = min(len(page.text), m.end() + 60)
                return page.page_number, None, page.text[start:end], page.ocr_avg_confidence
    return None, None, None, None


def _build_field_pattern(field_name: str, value: Any) -> re.Pattern[str] | None:
    if value is None:
        return None
    if field_name in ("total_amount", "unit_price", "vat_amount", "subtotal"):
        try:
            d = Decimal(str(value))
            is_int_val = d == int(d)
            int_str = str(abs(int(d)))
        except Exception:
            return None
        # Group into standard 3-digit thousands chunks so "456" never matches "4 5 6".
        groups: list[str] = []
        while len(int_str) > 3:
            groups.append(int_str[-3:])
            int_str = int_str[:-3]
        groups.append(int_str)
        grouped = r"[\s\u00a0,]?".join(reversed(groups))
        if is_int_val:
            return re.compile(rf"(?<!\d){grouped}(?!\d)")
        frac = f"{abs(d):.2f}".split(".")[1]
        frac_pat = f"{frac[0]}0?" if frac.endswith("0") else frac
        return re.compile(rf"(?<!\d){grouped}[.,]{frac_pat}(?!\d)")
    if field_name == "currency":
        pat = _CURRENCY_PATTERNS.get(str(value).upper())
        return re.compile(pat, re.I) if pat else re.compile(re.escape(str(value)), re.I)
    if field_name in ("document_date", "invoice_date"):
        s = str(value)
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
        if not m:
            return re.compile(re.escape(s))
        yr, mo, dy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        month_alts = "|".join(_MONTH_RU_KZ.get(mo, ()))
        parts = [
            rf"(?<!\d)0?{dy}\.0?{mo}\.{yr}(?!\d)",
            rf"(?<!\d)0?{mo}[/\-]0?{dy}[/\-]{yr}(?!\d)",
            rf"(?<!\d)0?{dy}[/\-]0?{mo}[/\-]{yr}(?!\d)",
            rf"[«\"']\s*0?{dy}\s*[»\"']\s*{mo:02d}\s*[.\-/]?\s*{yr}",
            rf"\b{yr}-{mo:02d}-{dy:02d}\b",
        ]
        if month_alts:
            parts.append(rf"0?{dy}\s*[»\"']?\s*(?:{month_alts})\w*\s*{yr}")
            parts.append(rf"\b(?:{month_alts})\w*\.?\s+0?{dy},?\s+{yr}\b")
        return re.compile("|".join(parts), re.I)
    if field_name in ("document_number", "invoice_number"):
        s = str(value).strip()
        if not s:
            return None
        # Allow optional spaces only around dashes/slashes (not between digits).
        compact = re.sub(r"\s+", "", s)
        parts = re.split(r"([\-/])", compact)
        pat = "".join(
            rf"\s*{re.escape(part)}\s*" if part in ("-", "/") else re.escape(part)
            for part in parts
            if part
        )
        return re.compile(rf"(?<![{_ALNUM_KZ}]){pat}(?![{_ALNUM_KZ}])", re.I)
    if field_name in ("supplier.bin_iin", "buyer.bin_iin"):
        digits = re.sub(r"\D+", "", str(value))
        if len(digits) == 12:
            return re.compile(
                rf"(?<!\d)(?:{digits[:6]}[\s\-]?{digits[6:]}"
                rf"|{digits[:3]}[\s\-]?{digits[3:6]}[\s\-]?{digits[6:9]}[\s\-]?{digits[9:]})(?!\d)"
            )
        return re.compile(re.escape(str(value).strip()), re.I)
    if field_name in ("supplier.iban", "buyer.iban"):
        compact = re.sub(r"[\s\-]+", "", str(value)).upper()
        if len(compact) == 20 and compact.startswith("KZ"):
            return re.compile(
                rf"\b{re.escape(compact[:4])}[\s\-]?{re.escape(compact[4:8])}"
                rf"[\s\-]?{re.escape(compact[8:12])}[\s\-]?{re.escape(compact[12:16])}"
                rf"[\s\-]?{re.escape(compact[16:])}\b",
                re.I,
            )
        return re.compile(re.escape(compact), re.I)
    return re.compile(re.escape(str(value).strip()), re.I)


def _nearest_role_before(pos: int, anchors: list[tuple[int, str]]) -> str | None:
    role: str | None = None
    for a_pos, a_role in anchors:
        if a_pos <= pos:
            role = a_role
        else:
            break
    return role


def _detect_counterparty_role_conflicts(
    parsed: ParsedDocument,
    *,
    supplier_bin: str | None,
    buyer_bin: str | None,
    supplier_iban: str | None,
    buyer_iban: str | None,
) -> dict[str, list[str]]:
    conflicts: dict[str, list[str]] = {}

    def _flag(field: str, reason: str) -> None:
        conflicts.setdefault(field, []).append(reason)

    sup_bin_norm = re.sub(r"\D+", "", supplier_bin or "")
    buy_bin_norm = re.sub(r"\D+", "", buyer_bin or "")
    if sup_bin_norm and buy_bin_norm and sup_bin_norm == buy_bin_norm:
        _flag("supplier.bin_iin", "identical_counterparty_bins")
        _flag("buyer.bin_iin", "identical_counterparty_bins")

    sup_iban_norm = re.sub(r"[^A-Za-z0-9]+", "", supplier_iban or "").upper()
    buy_iban_norm = re.sub(r"[^A-Za-z0-9]+", "", buyer_iban or "").upper()
    if sup_iban_norm and buy_iban_norm and sup_iban_norm == buy_iban_norm:
        _flag("supplier.iban", "identical_counterparty_ibans")
        _flag("buyer.iban", "identical_counterparty_ibans")

    text = parsed.text or ""
    sup_anchors = [(m.start(), "supplier") for m in _SUPPLIER_ANCHOR_RE.finditer(text)]
    buy_anchors = [(m.start(), "buyer") for m in _BUYER_ANCHOR_RE.finditer(text)]
    if not sup_anchors or not buy_anchors:
        return conflicts

    anchors = sorted([*sup_anchors, *buy_anchors], key=lambda item: item[0])

    pairs = (
        ("supplier.bin_iin", "buyer.bin_iin", supplier_bin, buyer_bin, sup_bin_norm, buy_bin_norm),
        ("supplier.iban", "buyer.iban", supplier_iban, buyer_iban, sup_iban_norm, buy_iban_norm),
    )
    for sup_field, buy_field, sup_val, buy_val, sup_norm, buy_norm in pairs:
        if not sup_norm or not buy_norm or sup_norm == buy_norm:
            continue
        sup_pat = _build_field_pattern(sup_field, sup_val)
        buy_pat = _build_field_pattern(buy_field, buy_val)
        if sup_pat is None or buy_pat is None:
            continue
        sup_roles = [
            r for m in sup_pat.finditer(text) if (r := _nearest_role_before(m.start(), anchors))
        ]
        buy_roles = [
            r for m in buy_pat.finditer(text) if (r := _nearest_role_before(m.start(), anchors))
        ]
        if (
            sup_roles
            and buy_roles
            and all(r == "buyer" for r in sup_roles)
            and all(r == "supplier" for r in buy_roles)
        ):
            _flag(sup_field, "counterparty_role_swapped")
            _flag(buy_field, "counterparty_role_swapped")

    return conflicts


def _evaluate_field(
    *,
    field_name: str,
    value: Any | None,
    parsed: ParsedDocument,
    error_fields: set[str],
    conflicts: dict[str, list[str]],
    method: str,
    is_optional_null: bool = False,
    min_ocr_conf: float = _DEFAULT_MIN_OCR_CONFIDENCE,
) -> FieldEvidence:
    if value is None:
        return FieldEvidence(
            field_name=field_name,
            value=None,
            extraction_method=method,
            review_status="missing" if not is_optional_null else "auto_accepted",
            review_reasons=[] if is_optional_null else ["missing_value"],
        )

    reasons: list[str] = []
    page_no: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    snippet: str | None = None
    ocr_conf: float | None = None

    pat = _build_field_pattern(field_name, value)
    if pat is not None:
        page_no, bbox, raw_snip, ocr_conf = _search_pattern(pat, parsed)
        if raw_snip is not None:
            snippet = _safe_snippet(raw_snip, field_name)
        else:
            reasons.append("ungrounded")

    if field_name in ("document_number", "invoice_number"):
        s_val = str(value).strip()
        if (
            _NUMBER_ARTIFACT_RE.search(s_val)
            or len(s_val) > 40
            or len(s_val.split()) >= 3
            or not any(ch.isdigit() for ch in s_val)
            or _NUMBER_DATE_CLAUSE_RE.search(s_val)
            or _IBAN_ANY_RE.match(re.sub(r"\s+", "", s_val).upper())
        ):
            reasons.append("structural_artifact")

    if ocr_conf is not None and ocr_conf < min_ocr_conf:
        reasons.append("low_ocr_confidence")

    field_conflicts = conflicts.get(field_name, [])
    if field_conflicts:
        reasons.extend(field_conflicts)

    if field_name in error_fields:
        status: ReviewStatus = "rejected"
        reasons.append("validation_error")
    elif field_conflicts:
        status = "ambiguous"
    elif reasons:
        status = "needs_review"
    else:
        status = "auto_accepted"

    return FieldEvidence(
        field_name=field_name,
        value=str(value) if isinstance(value, Decimal) else value,
        source_page=page_no,
        source_bbox=bbox,
        source_text=snippet,
        extraction_method=method,
        ocr_confidence=ocr_conf,
        review_status=status,
        review_reasons=reasons,
    )


def _aggregate_doc_review_status(
    validation: DiscrepancyReport | None,
    evidence: dict[str, FieldEvidence],
    critical_fields: tuple[str, ...],
) -> ReviewStatus:
    if validation is not None and not validation.is_valid:
        return "rejected"

    statuses = [evidence[f].review_status for f in critical_fields if f in evidence]
    if any(s == "rejected" for s in statuses):
        return "rejected"
    if any(s == "ambiguous" for s in statuses):
        return "ambiguous"
    if any(s in ("needs_review", "missing") for s in statuses):
        return "needs_review"
    return "auto_accepted"


def build_contract_evidence(
    extracted: ContractActExtraction,
    parsed: ParsedDocument,
    validation: DiscrepancyReport,
    reconcile_meta: ReconciliationMeta | None = None,
    *,
    window_truncated: bool = False,
    unread_scanned_pages: list[int] | None = None,
) -> tuple[dict[str, FieldEvidence], ReviewStatus]:
    """Build grounded FieldEvidence and document-level review_status for a contract or act."""
    error_fields = {d.field for d in validation.discrepancies if d.severity == "error"}
    conflicts = reconcile_meta.conflicts if reconcile_meta else {}
    methods = reconcile_meta.field_methods if reconcile_meta else {}

    doc_num_optional = extracted.document_type == "act" and extracted.document_number is None
    evidence: dict[str, FieldEvidence] = {
        "document_number": _evaluate_field(
            field_name="document_number",
            value=extracted.document_number,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=conflicts,
            method=methods.get("document_number", "llm"),
            is_optional_null=doc_num_optional,
        ),
        "document_date": _evaluate_field(
            field_name="document_date",
            value=str(extracted.document_date) if extracted.document_date else None,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=conflicts,
            method=methods.get("document_date", "llm"),
        ),
        "currency": _evaluate_field(
            field_name="currency",
            value=extracted.currency,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=conflicts,
            method=methods.get("currency", "llm"),
        ),
        "total_amount": _evaluate_field(
            field_name="total_amount",
            value=extracted.total_amount,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=conflicts,
            method=methods.get("total_amount", "llm"),
        ),
        "unit_price": _evaluate_field(
            field_name="unit_price",
            value=extracted.unit_price,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=conflicts,
            method=methods.get("unit_price", "llm"),
            is_optional_null=True,
        ),
        "vat_mode": _evaluate_field(
            field_name="vat_mode",
            value=extracted.vat_mode,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=conflicts,
            method=methods.get("vat_mode", "llm"),
            is_optional_null=True,
        ),
    }

    # Note: for unit_price_only_demoted, total_amount=None is intentional yet still needs review.
    if reconcile_meta and reconcile_meta.unit_price_only_demoted:
        evidence["total_amount"] = evidence["total_amount"].model_copy(
            update={
                "review_status": "needs_review",
                "review_reasons": ["unit_price_only_contract"],
            }
        )

    critical = ("document_number", "document_date", "currency", "total_amount")
    doc_status = _aggregate_doc_review_status(validation, evidence, critical)
    if doc_status == "auto_accepted" and (window_truncated or bool(unread_scanned_pages)):
        doc_status = "needs_review"
    return evidence, doc_status


def build_invoice_evidence(
    invoice: Invoice,
    parsed: ParsedDocument,
    validation: DiscrepancyReport,
    *,
    window_truncated: bool = False,
    unread_scanned_pages: list[int] | None = None,
) -> tuple[dict[str, FieldEvidence], ReviewStatus]:
    """Build grounded FieldEvidence and document-level review_status for an Invoice."""
    error_fields = {d.field for d in validation.discrepancies if d.severity == "error"}
    role_conflicts = _detect_counterparty_role_conflicts(
        parsed,
        supplier_bin=invoice.supplier.bin_iin,
        buyer_bin=invoice.buyer.bin_iin,
        supplier_iban=invoice.supplier.iban,
        buyer_iban=invoice.buyer.iban,
    )
    evidence: dict[str, FieldEvidence] = {
        "invoice_number": _evaluate_field(
            field_name="invoice_number",
            value=invoice.invoice_number,
            parsed=parsed,
            error_fields=error_fields,
            conflicts={},
            method="llm",
        ),
        "invoice_date": _evaluate_field(
            field_name="invoice_date",
            value=str(invoice.invoice_date),
            parsed=parsed,
            error_fields=error_fields,
            conflicts={},
            method="llm",
        ),
        "currency": _evaluate_field(
            field_name="currency",
            value=invoice.currency,
            parsed=parsed,
            error_fields=error_fields,
            conflicts={},
            method="llm",
        ),
        "total_amount": _evaluate_field(
            field_name="total_amount",
            value=invoice.total_amount,
            parsed=parsed,
            error_fields=error_fields,
            conflicts={},
            method="llm",
        ),
        "vat_amount": _evaluate_field(
            field_name="vat_amount",
            value=invoice.vat_amount,
            parsed=parsed,
            error_fields=error_fields,
            conflicts={},
            method="llm",
        ),
        "supplier.bin_iin": _evaluate_field(
            field_name="supplier.bin_iin",
            value=invoice.supplier.bin_iin,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=role_conflicts,
            method="llm",
            is_optional_null=(invoice.currency != "KZT"),
        ),
        "supplier.iban": _evaluate_field(
            field_name="supplier.iban",
            value=invoice.supplier.iban,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=role_conflicts,
            method="llm",
            is_optional_null=(invoice.supplier.iban is None),
        ),
        "buyer.bin_iin": _evaluate_field(
            field_name="buyer.bin_iin",
            value=invoice.buyer.bin_iin,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=role_conflicts,
            method="llm",
            is_optional_null=(invoice.currency != "KZT"),
        ),
        "buyer.iban": _evaluate_field(
            field_name="buyer.iban",
            value=invoice.buyer.iban,
            parsed=parsed,
            error_fields=error_fields,
            conflicts=role_conflicts,
            method="llm",
            is_optional_null=(invoice.buyer.iban is None),
        ),
    }
    has_math_error = any(
        d.severity == "error" and d.code in _MATH_ERROR_CODES
        for d in validation.discrepancies
    )
    if (
        invoice.vat_mode in ("exempt", "zero_0")
        and invoice.vat_amount == Decimal("0")
        and "ungrounded" in evidence["vat_amount"].review_reasons
        and "vat_amount" not in error_fields
    ):
        p_no, bbox, raw_snip, ocr_conf = _search_pattern(_ZERO_EXEMPT_VAT_TEXT_RE, parsed)
        if raw_snip is not None:
            remaining_reasons = [
                r for r in evidence["vat_amount"].review_reasons if r != "ungrounded"
            ]
            evidence["vat_amount"] = evidence["vat_amount"].model_copy(
                update={
                    "source_page": p_no,
                    "source_bbox": bbox,
                    "source_text": _safe_snippet(raw_snip, "vat_amount"),
                    "ocr_confidence": ocr_conf,
                    "review_reasons": remaining_reasons,
                    "review_status": "needs_review" if remaining_reasons else "auto_accepted",
                }
            )
    if has_math_error and evidence["total_amount"].review_status == "auto_accepted":
        evidence["total_amount"] = evidence["total_amount"].model_copy(
            update={
                "review_status": "needs_review",
                "review_reasons": [*evidence["total_amount"].review_reasons, "invoice_math_error"],
            }
        )

    critical = (
        "invoice_number",
        "invoice_date",
        "currency",
        "total_amount",
        "vat_amount",
        "supplier.bin_iin",
        "supplier.iban",
        "buyer.bin_iin",
    )
    doc_status = _aggregate_doc_review_status(validation, evidence, critical)
    if doc_status == "auto_accepted" and (window_truncated or bool(unread_scanned_pages)):
        doc_status = "needs_review"
    return evidence, doc_status
