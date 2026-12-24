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


_TITLE_SLICE_CHARS = 450
_PAGE1_BODY_CHARS = 1600
_PAGE2_BODY_CHARS = 800

_PATTERNS: dict[DocumentType, list[tuple[str, re.Pattern[str]]]] = {
    "invoice": [
        ("ru_schet_na_oplatu", re.compile(r"сч[её]т\s+на\s+оплату", re.I)),
        ("ru_schet_faktura", re.compile(r"сч[её]т[\s-]+фактур", re.I)),
        ("kz_schet_payment", re.compile(r"төлем\s+шоты", re.I)),
        ("kz_shot_faktura", re.compile(r"шот[\s-]+фактур", re.I)),
        ("ru_esf", re.compile(r"\bэсф\b", re.I)),
        ("ru_payment_order", re.compile(r"образец\s+плат[её]жного\s+поручения", re.I)),
        ("en_invoice", re.compile(r"\binvoice\b", re.I)),
        ("nl_factuur", re.compile(r"\bfactuur\b", re.I)),
        ("fr_facture", re.compile(r"\bfacture\b", re.I)),
        ("en_bill_to", re.compile(r"\bbill\s+to\b", re.I)),
    ],
    "contract": [
        ("ru_dogovor", re.compile(r"\bдоговор\b", re.I)),
        ("ru_kontrakt", re.compile(r"\bконтракт\b", re.I)),
        ("kz_kelisimshart", re.compile(r"келісімшарт", re.I)),
        ("ru_addendum", re.compile(r"дополнительн\w+\s+соглашени", re.I)),
        ("en_contract", re.compile(r"\bcontract\b", re.I)),
        ("en_agreement", re.compile(r"\bagreement\b", re.I)),
        ("ru_subject", re.compile(r"предмет\s+договора", re.I)),
        ("ru_cost", re.compile(r"стоимость\s+договора", re.I)),
        ("ru_total_contract", re.compile(r"общая\s+сумма\s+договора", re.I)),
    ],
    "act": [
        ("ru_act_works", re.compile(r"акт\s+выполненных\s+работ", re.I)),
        ("ru_act_services", re.compile(r"акт\s+оказанных\s+услуг", re.I)),
        ("ru_act_acceptance", re.compile(r"акт\s+при[её]ма[\s-]+передачи", re.I)),
        ("ru_act_recon", re.compile(r"акт\s+сверки", re.I)),
        ("ru_act_rendering", re.compile(r"акт\s+об\s+оказании", re.I)),
        ("kz_act_works", re.compile(r"орындалған\s+жұмыстар", re.I)),
        ("kz_act_services", re.compile(r"көрсетілген\s+қызметтер", re.I)),
        ("kz_act_acceptance", re.compile(r"қабылдау[\s-]+тапсыру\s+акт", re.I)),
        ("ru_act_title", re.compile(r"^\s*акт\b", re.I | re.M)),
    ],
}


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

    scores: dict[DocumentType, int] = {"invoice": 0, "contract": 0, "act": 0}
    title_hits: dict[DocumentType, bool] = {"invoice": False, "contract": False, "act": False}
    signals: dict[DocumentType, list[str]] = {"invoice": [], "contract": [], "act": []}

    for doc_type, patterns in _PATTERNS.items():
        for label, pattern in patterns:
            if pattern.search(title_slice):
                scores[doc_type] += 3
                title_hits[doc_type] = True
                signals[doc_type].append(f"title:{label}")
            elif pattern.search(body_slice):
                scores[doc_type] += 1
                signals[doc_type].append(f"body:{label}")

    best_score = max(scores.values())
    if best_score == 0:
        return RouteDecision(document_type="invoice", confidence="low", matched_signals=[])

    winners = [dt for dt, sc in scores.items() if sc == best_score]
    if "invoice" in winners and title_hits["invoice"]:
        chosen: DocumentType = "invoice"
    elif "act" in winners and title_hits["act"] and not title_hits["contract"]:
        chosen = "act"
    elif "contract" in winners:
        chosen = "contract"
    else:
        chosen = winners[0]

    confidence: Literal["high", "medium", "low"] = (
        "high" if scores[chosen] >= 3 else "medium"
    )
    return RouteDecision(
        document_type=chosen,
        confidence=confidence,
        matched_signals=signals[chosen],
    )
