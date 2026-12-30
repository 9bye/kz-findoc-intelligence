"""Regression tests for v1.10.0 self-review bug fixes."""

import random
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from invoice_intelligence import __version__
from invoice_intelligence.api.app import create_app
from invoice_intelligence.config import Settings
from invoice_intelligence.evidence import build_invoice_evidence
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.parser import ParsedDocument, ParsedPage
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.rag.qa import _canonical_number, verify_citation
from invoice_intelligence.rag.retriever import build_pg_or_tsquery
from invoice_intelligence.schemas import Invoice, LineItem, Party
from invoice_intelligence.validator import DiscrepancyReport


def _make_pdf_bytes(text: str) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(40, 780, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def _sample_invoice(
    *,
    vat_mode: str = "standard_16",
    vat_amount: Decimal = Decimal("16000.00"),
    total_amount: Decimal = Decimal("116000.00"),
) -> Invoice:
    rng = random.Random(1100)
    subtotal = Decimal("100000.00")
    return Invoice(
        invoice_number="ESF-2026-1100",
        invoice_date=date(2026, 7, 10),
        delivery_date=date(2026, 7, 9),
        due_date=date(2026, 7, 25),
        currency="KZT",
        supplier=Party(
            name="TOO Supplier",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        buyer=Party(
            name="AO Buyer",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        line_items=[
            LineItem(
                description="Advisory",
                quantity=Decimal("1"),
                unit_price=subtotal,
                line_total=subtotal,
            )
        ],
        subtotal=subtotal,
        vat_mode=vat_mode,
        vat_amount=vat_amount,
        total_amount=total_amount,
    )


def test_exempt_invoice_vat_amount_zero_is_auto_accepted() -> None:
    inv = _sample_invoice(
        vat_mode="exempt",
        vat_amount=Decimal("0.00"),
        total_amount=Decimal("100000.00"),
    )
    # Intentionally contains NO standalone "0" — only "Без НДС".
    text = (
        f"Счет {inv.invoice_number} от {inv.invoice_date.isoformat()} "
        f"Итого 100 000 KZT Без НДС\n"
        f"Поставщик БИН {inv.supplier.bin_iin} IBAN {inv.supplier.iban}\n"
        f"Покупатель БИН {inv.buyer.bin_iin} IBAN {inv.buyer.iban}"
    )
    parsed = ParsedDocument(
        filename="exempt.pdf",
        sha256="e" * 64,
        page_count=1,
        text=text,
        is_scanned_likely=False,
        pages=[
            ParsedPage(page_number=1, text=text, char_count=len(text), is_scanned_likely=False)
        ],
    )
    report = DiscrepancyReport(invoice_number=inv.invoice_number, is_valid=True, discrepancies=[])
    evidence, doc_status = build_invoice_evidence(inv, parsed, report)
    assert evidence["vat_amount"].review_status == "auto_accepted"
    assert "ungrounded" not in evidence["vat_amount"].review_reasons
    assert doc_status == "auto_accepted"


@pytest.mark.asyncio
async def test_switching_hitl_from_edited_to_approved_restores_extracted_fields(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "v110_hitl.db"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        rag_enabled=False,
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    inv = _sample_invoice()

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": inv.model_dump_json()}})

    with httpx.Client(transport=httpx.MockTransport(_handler)) as http_client:
        extractor = LLMExtractor(settings=settings, http_client=http_client)
        pipeline = InvoicePipeline(settings=settings, extractor=extractor)
        app = create_app(settings=settings, pipeline=pipeline, auto_create_tables=True)
        assert app.version == __version__ == "1.10.0"

        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                pdf = _make_pdf_bytes(f"Invoice {inv.invoice_number} total 116000.00 KZT")
                r_up = await client.post(
                    "/documents?sync=true",
                    files={"file": ("inv.pdf", pdf, "application/pdf")},
                )
                assert r_up.status_code == 201
                doc_id = r_up.json()["document_id"]

                r_edit = await client.patch(
                    f"/documents/{doc_id}/review",
                    json={
                        "decision": "edited",
                        "reviewer": "auditor@kz.test",
                        "overrides": {"total_amount": "999999.00"},
                    },
                )
                assert r_edit.status_code == 200
                assert r_edit.json()["human_overrides"] == {"total_amount": "999999.00"}

                r_app = await client.patch(
                    f"/documents/{doc_id}/review",
                    json={"decision": "approved", "reviewer": "lead@kz.test"},
                )
                assert r_app.status_code == 200
                body = r_app.json()
                assert body["human_review_decision"] == "approved"
                assert body["human_overrides"] is None

                listed = (await client.get("/documents")).json()["items"]
                row = next(item for item in listed if item["document_id"] == doc_id)
                assert Decimal(str(row["total_amount"])) == Decimal("116000.00")


def test_qa_canonical_number_english_comma_thousands_and_empty_tsquery() -> None:
    assert _canonical_number("100,000.00") == "100000"
    assert _canonical_number("1,500,000") == "1500000"
    assert _canonical_number("0,1") == "0.1"
    assert verify_citation("100,000.00 USD", "Total: 100 000 USD") is True
    assert build_pg_or_tsquery("???") == ""
