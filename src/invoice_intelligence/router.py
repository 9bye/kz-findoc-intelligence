"""Deterministic document type router separating invoices, contracts, and acts."""

import re
from typing import Literal

from pydantic import BaseModel

from invoice_intelligence.parser import ParsedDocument

DocumentType = Literal["invoice", "contract", "act"]


class RouteDecision(BaseModel):
    """Classification decision returned by the deterministic document router."""

    document_type: DocumentType
    confidence: Literal["high", "medium", "low"]
    matched_signals: list[str]


_TITLE_SLICE_CHARS = 900
_PAGE1_BODY_CHARS = 1600
_PAGE2_BODY_CHARS = 800

_CONTRACT_REF_LINE_RE = re.compile(r"договор\s*\(\s*контракт\s*\)[^\n]*", re.I)
_CONTRACT_EMPTY_REF_RE = re.compile(r"\bcontract\s*:\s*[-–—\s]*(?:\n|$)", re.I)
_CONTRACT_PREP_REF_RE = re.compile(r"\b(?:согласно|по|к)\s+договору\b", re.I)

_STANDALONE_INVOICE_TITLE_RE = re.compile(
    r"^\s*(?:INVOICE|FACTUUR|FACTURE|СЧ[ЕЁ]Т\s+НА\s+ОПЛАТУ|СЧ[ЕЁ]Т[\s-]+ФАКТУРА)\s*$",
    re.I | re.M,
)

_PATTERNS: dict[DocumentType, list[tuple[str, re.Pattern[str]]]] = {
    "invoice": [
        ("ru_schet_na_oplatu", re.compile(r"сч[её]т\s+на\s+оплату", re.I)),
        ("ru_schet_faktura", re.compile(r"сч[её]т[\s-]+фактур", re.I)),
        ("kz_schet_payment", re.compile(r"төлем\s+шоты", re.I)),
        ("kz_shot_faktura", re.compile(r"шот[\s-]+фактур", re.I)),
        ("ru_esf", re.compile(r"\bэсф\b", re.I)),
        ("ru_payment_order", re.compile(r"образец\s+плат[её]жного\s+поручения", re.I)),
        ("en_invoice", re.compile(r"\binvoice\b", re.I)),
        (
            "en_invoice_meta",
            re.compile(r"\binvoice\s+(?:number|no\.?|date|lines|note|total)\b", re.I),
        ),
        ("en_electronic_invoice", re.compile(r"\b(?:electronic|tax)\s+invoice\b", re.I)),
        ("nl_factuur", re.compile(r"\bfactuur\b", re.I)),
        ("fr_facture", re.compile(r"\bfacture\b", re.I)),
        ("en_bill_to", re.compile(r"\bbill\s+to\b", re.I)),
    ],
    "contract": [
        ("ru_dogovor", re.compile(r"\bдоговор\b", re.I)),
        ("ru_kontrakt", re.compile(r"\bконтракт\b", re.I)),
        ("kz_kelisimshart", re.compile(r"келісімшарт", re.I)),
        ("kz_kelisim_shart_sep", re.compile(r"келісім[\s-]+шарт", re.I)),
        ("kz_turaly_shart", re.compile(r"туралы\s+шарт\w*", re.I)),
        ("kz_kosymsha_kelisim", re.compile(r"қосымша\s+келісім", re.I)),
        ("kz_shart_cost", re.compile(r"шарт(?:тың)?\s+(?:мәні|сомасы|құны)", re.I)),
        ("ru_addendum", re.compile(r"дополнительн\w+\s+соглашени", re.I)),
        ("en_contract", re.compile(r"\bcontract\b", re.I)),
        ("en_agreement", re.compile(r"\bagreement\b", re.I)),
        ("ru_subject", re.compile(r"предмет\s+договора", re.I)),
        ("ru_cost", re.compile(r"стоимость\s+договора", re.I)),
        ("ru_total_contract", re.compile(r"общая\s+сумма\s+договора", re.I)),
    ],
    "act": [
        ("ru_act_works", re.compile(r"[аa][кk][тt]\s+выполненных\s+работ", re.I)),
        ("ru_act_services", re.compile(r"[аa][кk][тt]\s+оказанных\s+услуг", re.I)),
        ("ru_act_acceptance", re.compile(r"[аa][кk][тt]\s+при[её]ма[\s-]+передачи", re.I)),
        ("ru_act_recon", re.compile(r"[аa][кk][тt]\s+сверки", re.I)),
        ("ru_act_rendering", re.compile(r"[аa][кk][тt]\s+об\s+оказании", re.I)),
        ("kz_form_r1", re.compile(r"форма\s+р[\s-]?1\b|р[\s-]?1\s+нысаны", re.I)),
        ("kz_act_works", re.compile(r"орындалған\s+жұмыстар", re.I)),
        ("kz_act_services", re.compile(r"көрсетілген\s+қызметтер", re.I)),
        ("kz_act_acceptance", re.compile(r"қабылдау[\s-]+тапсыру\s+акт", re.I)),
        (
            "kz_act_title",
            re.compile(r"(?:орындалған\s+жұмыстар|көрсетілген\s+қызметтер)\w*\s+акті", re.I),
        ),
        ("ru_act_title", re.compile(r"^\s*[аa][кk][тt]\b", re.I | re.M)),
    ],
}

_EXPLICIT_ACT_LABELS = frozenset(
    {
        "kz_form_r1",
        "ru_act_works",
        "ru_act_services",
        "ru_act_acceptance",
        "kz_act_works",
        "kz_act_services",
        "kz_act_acceptance",
        "kz_act_title",
    }
)


def _mask_contract_refs(text: str) -> str:
    """Mask secondary contract-reference fields so acts/invoices are not misrouted."""
    masked = _CONTRACT_REF_LINE_RE.sub(" ", text)
    masked = _CONTRACT_EMPTY_REF_RE.sub(" ", masked)
    return _CONTRACT_PREP_REF_RE.sub(" ", masked)


def _earliest_match_pos(
    text: str, patterns: list[tuple[str, re.Pattern[str]]], allowed: frozenset[str] | None = None
) -> int | None:
    best: int | None = None
    for label, pattern in patterns:
        if allowed is not None and label not in allowed:
            continue
        m = pattern.search(text)
        if m is not None and (best is None or m.start() < best):
            best = m.start()
    return best


def classify_document(parsed: ParsedDocument) -> RouteDecision:
    """Classify a PDF using only page 1 (and start of page 2) to avoid annex noise."""
    if parsed.pages:
        page1 = parsed.pages[0].text
        page2 = parsed.pages[1].text[:_PAGE2_BODY_CHARS] if len(parsed.pages) > 1 else ""
    else:
        page1 = parsed.text
        page2 = ""

    title_slice = page1[:_TITLE_SLICE_CHARS]
    body_slice = f"{page1[:_PAGE1_BODY_CHARS]}\n{page2}"
    masked_title = _mask_contract_refs(title_slice)
    masked_body = _mask_contract_refs(body_slice)

    scores: dict[DocumentType, int] = {"invoice": 0, "contract": 0, "act": 0}
    title_hits: dict[DocumentType, bool] = {"invoice": False, "contract": False, "act": False}
    signals: dict[DocumentType, list[str]] = {"invoice": [], "contract": [], "act": []}

    for doc_type, patterns in _PATTERNS.items():
        t_text = masked_title if doc_type == "contract" else title_slice
        b_text = masked_body if doc_type == "contract" else body_slice
        for label, pattern in patterns:
            if pattern.search(t_text):
                scores[doc_type] += 3
                title_hits[doc_type] = True
                signals[doc_type].append(f"title:{label}")
            elif pattern.search(b_text):
                scores[doc_type] += 1
                signals[doc_type].append(f"body:{label}")

    # PDF stream-order resilience: standalone invoice title boxes may appear after char 900.
    if not title_hits["invoice"] and _STANDALONE_INVOICE_TITLE_RE.search(page1):
        scores["invoice"] += 3
        title_hits["invoice"] = True
        signals["invoice"].append("page1_standalone:invoice_title")

    # Page-1 explicit act title override (never inspects page 2+ to protect contract annexes).
    act_pos = _earliest_match_pos(page1, _PATTERNS["act"], _EXPLICIT_ACT_LABELS)
    if act_pos is not None:
        masked_p1 = _mask_contract_refs(page1)
        contract_pos = _earliest_match_pos(masked_p1, _PATTERNS["contract"])
        if contract_pos is None or act_pos < contract_pos:
            if not title_hits["act"]:
                scores["act"] += 3
                title_hits["act"] = True
                signals["act"].append("page1_override:explicit_act_title")

    best_score = max(scores.values())
    if best_score == 0:
        return RouteDecision(document_type="invoice", confidence="low", matched_signals=[])

    winners = [dt for dt, sc in scores.items() if sc == best_score]
    if "invoice" in winners and "contract" in winners and title_hits["invoice"] and title_hits[
        "contract"
    ]:
        inv_pos = _earliest_match_pos(title_slice, _PATTERNS["invoice"])
        cnt_pos = _earliest_match_pos(masked_title, _PATTERNS["contract"])
        chosen: DocumentType = (
            "contract"
            if (cnt_pos is not None and (inv_pos is None or cnt_pos < inv_pos))
            else "invoice"
        )
    elif "invoice" in winners and title_hits["invoice"]:
        chosen = "invoice"
    elif "act" in winners and title_hits["act"] and not title_hits["contract"]:
        chosen = "act"
    elif act_pos is not None and title_hits["act"] and not title_hits["invoice"]:
        masked_p1 = _mask_contract_refs(page1)
        contract_pos = _earliest_match_pos(masked_p1, _PATTERNS["contract"])
        if contract_pos is None or act_pos < contract_pos:
            chosen = "act"
        elif "contract" in winners:
            chosen = "contract"
        else:
            chosen = winners[0]
    elif "contract" in winners:
        chosen = "contract"
    else:
        chosen = winners[0]

    # Prefer standalone invoice title when XML-rendered invoice puts "Contract: -" near top.
    if (
        chosen == "contract"
        and _STANDALONE_INVOICE_TITLE_RE.search(page1)
        and not title_hits["contract"]
    ):
        chosen = "invoice"

    confidence: Literal["high", "medium", "low"] = (
        "high" if scores[chosen] >= 3 else "medium"
    )
    return RouteDecision(
        document_type=chosen,
        confidence=confidence,
        matched_signals=signals[chosen],
    )
