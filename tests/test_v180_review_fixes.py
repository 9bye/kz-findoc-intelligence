"""Regression tests for v1.8.0 fixes from external code review (P1-1..P1-10)."""

import logging
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from alembic.config import Config
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import update

from alembic import command
from invoice_intelligence.api.app import create_app
from invoice_intelligence.config import Settings
from invoice_intelligence.db.models import DocumentRecord
from invoice_intelligence.db.session import (
    LATEST_ALEMBIC_REVISION,
    get_alembic_head_revision,
)
from invoice_intelligence.evidence import build_contract_evidence, build_invoice_evidence
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.parser import ParsedDocument, ParsedPage
from invoice_intelligence.pii import mask_pii
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.rag import (
    ContractQAEngine,
    RetrievedChunk,
    chunk_parsed_document,
    verify_citation,
)
from invoice_intelligence.rag.qa import _RawQAAnswer, _RawQACitation
from invoice_intelligence.rag.retriever import build_pg_or_tsquery
from invoice_intelligence.reconciler import reconcile_contract_act
from invoice_intelligence.schemas import (
    ContractActExtraction,
    ExtractedParty,
    Invoice,
    LineItem,
    Party,
)
from invoice_intelligence.validator import DiscrepancyReport


def _make_pdf_bytes(text: str) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(40, 780, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def _sample_invoice(
    number: str = "INV-2026-1801", total: Decimal = Decimal("116000.00")
) -> Invoice:
    rng = random.Random(1801)
    subtotal = Decimal("100000.00")
    vat = Decimal("16000.00")
    return Invoice(
        invoice_number=number,
        invoice_date=date(2026, 6, 10),
        delivery_date=date(2026, 6, 9),
        due_date=date(2026, 6, 25),
        currency="KZT",
        supplier=Party(
            name="TOO Test Supplier",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        buyer=Party(
            name="AO Test Buyer",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        line_items=[
            LineItem(
                description="Cloud services",
                quantity=Decimal("1"),
                unit_price=subtotal,
                line_total=subtotal,
            )
        ],
        subtotal=subtotal,
        vat_mode="standard_16",
        vat_amount=vat,
        total_amount=total,
    )


def test_alembic_head_is_0006_and_preserves_existing_loggers(tmp_path: Path) -> None:
    assert get_alembic_head_revision() == "0006_rate_limit_events"
    assert LATEST_ALEMBIC_REVISION == "0006_rate_limit_events"

    api_logger = logging.getLogger("invoice_intelligence.api")
    api_logger.disabled = False

    db_file = tmp_path / "alembic_log_check.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    command.upgrade(cfg, "head")

    assert api_logger.disabled is False


@pytest.mark.asyncio
async def test_ready_endpoint_stale_recovery_and_failed_reprocess_preserves_review(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "v180_api.db"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        rag_enabled=False,
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    inv = _sample_invoice()
    fail_flag = {"fail": False}

    def _handler(request: httpx.Request) -> httpx.Response:
        if fail_flag["fail"]:
            return httpx.Response(503, json={"error": "upstream unavailable"})
        return httpx.Response(200, json={"message": {"content": inv.model_dump_json()}})

    transport = httpx.MockTransport(_handler)
    with httpx.Client(transport=transport) as client_http:
        extractor = LLMExtractor(settings=settings, http_client=client_http)
        pipeline = InvoicePipeline(settings=settings, extractor=extractor)
        app = create_app(settings=settings, pipeline=pipeline, auto_create_tables=True)

        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                # 1. /ready returns 200 ready
                r_ready = await client.get("/ready")
                assert r_ready.status_code == 200
                assert r_ready.json()["status"] == "ready"
                assert r_ready.json()["database"] == "ok"

                # 2. Upload & approve a document
                pdf = _make_pdf_bytes("Invoice INV-2026-1801 date 2026-06-10 total 116000.00 KZT")
                r_up = await client.post(
                    "/documents?sync=true",
                    files={"file": ("inv.pdf", pdf, "application/pdf")},
                )
                assert r_up.status_code == 201
                doc_id = r_up.json()["document_id"]

                r_rev = await client.patch(
                    f"/documents/{doc_id}/review",
                    json={
                        "decision": "edited",
                        "reviewer": "auditor@kz.test",
                        "notes": "Confirmed override",
                        "overrides": {"total_amount": "120000.00"},
                    },
                )
                assert r_rev.status_code == 200
                assert r_rev.json()["human_review_decision"] == "edited"

                # 3. Failed reprocess must preserve human review & overrides
                fail_flag["fail"] = True
                r_reproc = await client.post(
                    "/documents?sync=true&force_reprocess=true",
                    files={"file": ("inv.pdf", pdf, "application/pdf")},
                )
                assert r_reproc.status_code == 201
                assert r_reproc.json()["status"] == "failed"

                detail = (await client.get(f"/documents/{doc_id}")).json()
                assert detail["human_review_decision"] == "edited"
                assert detail["reviewed_by"] == "auditor@kz.test"
                assert detail["human_overrides"] == {"total_amount": "120000.00"}
                assert detail["review_status"] == "approved"

                # 4. Fresh processing doc is NOT reclaimed
                pdf_stale = _make_pdf_bytes(
                    "Invoice INV-STALE-1 date 2026-06-10 total 50000.00 KZT"
                )
                fail_flag["fail"] = False
                async with app.state.session_factory() as session:
                    from invoice_intelligence.parser import parse_pdf

                    parsed_stale = parse_pdf(pdf_stale, filename="stale.pdf")
                    rec, _ = await app.state.repository.create_or_get_by_sha256(
                        session,
                        filename="stale.pdf",
                        content_sha256=parsed_stale.sha256,
                        page_count=1,
                        is_scanned_likely=False,
                        status="processing",
                    )
                    stale_id = rec.id

                r_fresh = await client.post(
                    "/documents?sync=true&retry=true",
                    files={"file": ("stale.pdf", pdf_stale, "application/pdf")},
                )
                assert r_fresh.status_code == 200
                assert r_fresh.json()["idempotent_replay"] is True
                assert r_fresh.json()["status"] == "processing"

                # 5. Stale processing doc (>300s) IS reclaimed on retry
                old_ts = datetime.now(UTC) - timedelta(seconds=600)
                async with app.state.session_factory() as session:
                    await session.execute(
                        update(DocumentRecord)
                        .where(DocumentRecord.id == stale_id)
                        .values(updated_at=old_ts)
                    )
                    await session.commit()

                r_reclaimed = await client.post(
                    "/documents?sync=true&retry=true",
                    files={"file": ("stale.pdf", pdf_stale, "application/pdf")},
                )
                assert r_reclaimed.status_code == 201
                assert r_reclaimed.json()["idempotent_replay"] is False
                assert r_reclaimed.json()["status"] == "processed"


def test_reconciler_preserves_standard_16_with_cost_without_vat_phrase() -> None:
    text = (
        "Договор № 10-2026 от 15.02.2026\n"
        "Стоимость без НДС 1 000 000 тенге, дополнительно начисляется 16% НДС. "
        "Общая сумма 1 160 000 тенге."
    )
    parsed = ParsedDocument(
        filename="contract16.pdf",
        sha256="1" * 64,
        page_count=1,
        text=text,
        is_scanned_likely=False,
        pages=[ParsedPage(page_number=1, text=text, char_count=len(text), is_scanned_likely=False)],
    )
    raw = ContractActExtraction(
        document_type="contract",
        document_number="10-2026",
        document_date=date(2026, 2, 15),
        currency="KZT",
        total_amount=Decimal("1160000"),
        vat_mode="standard_16",
        vat_amount=Decimal("160000"),
        supplier=ExtractedParty(name="ТОО Поставщик"),
        buyer=ExtractedParty(name="АО Покупатель"),
    )
    reconciled, _ = reconcile_contract_act(raw, parsed)
    assert reconciled.vat_mode == "standard_16"
    assert reconciled.vat_amount == Decimal("160000")


def test_evidence_downgrades_auto_accepted_on_truncation_or_unread_scans() -> None:
    inv = _sample_invoice()
    text = (
        f"Счет {inv.invoice_number} от {inv.invoice_date.isoformat()} "
        f"Итого {inv.total_amount} {inv.currency} НДС {inv.vat_amount} "
        f"Поставщик БИН {inv.supplier.bin_iin} IBAN {inv.supplier.iban} "
        f"Покупатель БИН {inv.buyer.bin_iin} IBAN {inv.buyer.iban}"
    )
    parsed = ParsedDocument(
        filename="trunc.pdf",
        sha256="2" * 64,
        page_count=2,
        text=text,
        is_scanned_likely=False,
        pages=[ParsedPage(page_number=1, text=text, char_count=len(text), is_scanned_likely=False)],
    )
    report = DiscrepancyReport(
        invoice_number=inv.invoice_number,
        is_valid=True,
        discrepancies=[],
    )

    _, status_ok = build_invoice_evidence(inv, parsed, report)
    assert status_ok == "auto_accepted"

    _, status_trunc = build_invoice_evidence(inv, parsed, report, window_truncated=True)
    assert status_trunc == "needs_review"

    _, status_scan = build_invoice_evidence(inv, parsed, report, unread_scanned_pages=[2])
    assert status_scan == "needs_review"

    contract = ContractActExtraction(
        document_type="contract",
        document_number="C-2026-1",
        document_date=date(2026, 2, 15),
        currency="KZT",
        total_amount=Decimal("1000000"),
        vat_mode="standard_16",
        vat_amount=Decimal("160000"),
    )
    c_text = "Договор C-2026-1 от 15.02.2026 сумма 1 000 000 KZT НДС 160 000"
    c_parsed = ParsedDocument(
        filename="c.pdf",
        sha256="3" * 64,
        page_count=2,
        text=c_text,
        is_scanned_likely=False,
        pages=[
            ParsedPage(page_number=1, text=c_text, char_count=len(c_text), is_scanned_likely=False)
        ],
    )
    c_report = DiscrepancyReport(invoice_number="C-2026-1", is_valid=True, discrepancies=[])
    _, c_status_trunc = build_contract_evidence(contract, c_parsed, c_report, window_truncated=True)
    assert c_status_trunc == "needs_review"
    _, c_status_scan = build_contract_evidence(
        contract, c_parsed, c_report, unread_scanned_pages=[2]
    )
    assert c_status_scan == "needs_review"


def test_pg_or_tsquery_drops_stopwords_and_joins_with_or() -> None:
    q = build_pg_or_tsquery("Какая итоговая сумма и режим НДС?")
    assert " | " in q
    assert "какая" not in q
    assert "итоговая" in q
    assert "сумма" in q
    assert "режим" in q
    assert "ндс" in q


def test_pii_masking_spaced_iban_bin_landline_and_chunker_doc_scope() -> None:
    raw = (
        "IBAN KZ10 EURK 2310 2080 7702, БИН 041040 334323, тел 8 7172 55-66-77, "
        "повтор KZ10EURK231020807702 и 041040334323."
    )
    res = mask_pii(raw)
    assert "KZ10 EURK 2310 2080 7702" not in res.masked_text
    assert "KZ10EURK231020807702" not in res.masked_text
    assert "041040 334323" not in res.masked_text
    assert "041040334323" not in res.masked_text
    assert "8 7172 55-66-77" not in res.masked_text
    assert res.masked_text.count("[KZ_IBAN_1]") == 2
    assert res.masked_text.count("[KZ_BIN_IIN_1]") == 2
    assert "[KZ_PHONE_1]" in res.masked_text

    parsed = ParsedDocument(
        filename="two_page_bins.pdf",
        sha256="4" * 64,
        page_count=2,
        text="",
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text="Поставщик: ТОО Первый, БИН 041040334323, адрес г. Астана.",
                char_count=56,
                is_scanned_likely=False,
            ),
            ParsedPage(
                page_number=2,
                text="Покупатель: АО Второй, БИН 190660252032, адрес г. Алматы.",
                char_count=56,
                is_scanned_likely=False,
            ),
        ],
    )
    chunks = chunk_parsed_document(parsed, mask_pii_enabled=True)
    assert len(chunks) == 2
    assert "[KZ_BIN_IIN_1]" in chunks[0].content
    assert "[KZ_BIN_IIN_2]" in chunks[1].content
    assert "[KZ_BIN_IIN_1]" not in chunks[1].content


def test_qa_citation_and_answer_reject_hallucinated_numbers() -> None:
    chunk_text = "Общая стоимость услуг составляет 1 500 000 тенге, срок оплаты 15 дней."
    assert verify_citation("9 700 000 тенге", chunk_text) is False
    assert verify_citation("стоимость услуг составляет 1 500 000 тенге", chunk_text) is True

    cfg = Settings(_env_file=None, app_env="testing")
    retrieved = [
        RetrievedChunk(
            chunk_id=1,
            chunk_index=0,
            page_number=2,
            section_heading="Оплата",
            content=chunk_text,
            rrf_score=0.05,
        )
    ]

    bad_answer_engine = ContractQAEngine(
        cfg,
        llm_callable=lambda s, u: _RawQAAnswer(
            answered=True,
            answer="Общая сумма составляет 9 700 000 тенге, пеня 5% в день (стр. 2).",
            citations=[
                _RawQACitation(
                    chunk_index=0,
                    page_number=2,
                    quote="срок оплаты 15 дней",
                )
            ],
        ),
    )
    resp = bad_answer_engine.answer_question(
        document_id="doc-x",
        question="Какая сумма и пеня?",
        retrieved=retrieved,
        retrieval_mode="lexical_only",
    )
    assert resp.answered is False
    assert resp.grounding_verified is False
    assert resp.citations == []

    good_engine = ContractQAEngine(
        cfg,
        llm_callable=lambda s, u: _RawQAAnswer(
            answered=True,
            answer="Стоимость услуг — 1 500 000 тенге, срок оплаты 15 дней (стр. 2).",
            citations=[
                _RawQACitation(
                    chunk_index=0,
                    page_number=2,
                    quote="Общая стоимость услуг составляет 1 500 000 тенге",
                )
            ],
        ),
    )
    ok_resp = good_engine.answer_question(
        document_id="doc-x",
        question="Какая сумма?",
        retrieved=retrieved,
        retrieval_mode="lexical_only",
    )
    assert ok_resp.answered is True
    assert ok_resp.grounding_verified is True
