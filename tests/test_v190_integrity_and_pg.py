"""Regression tests for v1.9.0: P0-2 evidence/role-swap, P1-6, P1-12, P1-17, SQL metrics, PG16."""

import asyncio
import os
import random
import subprocess
import sys
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from invoice_intelligence import __version__
from invoice_intelligence.api.app import create_app
from invoice_intelligence.api.rate_limit import DatabaseRateLimiter
from invoice_intelligence.config import Settings
from invoice_intelligence.db.models import DocumentChunkRecord, DocumentRecord
from invoice_intelligence.db.session import create_engine_and_sessionmaker
from invoice_intelligence.evidence import build_invoice_evidence
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.parser import ParsedDocument, ParsedPage, PdfPageLimitError, parse_pdf
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.rag.retriever import pgvector_hybrid_retrieve
from invoice_intelligence.schemas import Invoice, LineItem, Party
from invoice_intelligence.validator import DiscrepancyReport, InvoiceValidator


def _make_pdf_bytes(lines: list[str], *, pages: int = 1) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for page_idx in range(pages):
        y = 780
        if page_idx == 0:
            for line in lines:
                c.drawString(40, y, line)
                y -= 18
        else:
            c.drawString(40, y, f"Extra page {page_idx + 1}")
        c.showPage()
    c.save()
    return buf.getvalue()


def _sample_invoice(
    *,
    number: str = "ESF-2026-1901",
    inv_date: date = date(2026, 6, 15),
    vat_mode: str = "standard_16",
    vat_amount: Decimal = Decimal("16000.00"),
    total_amount: Decimal = Decimal("116000.00"),
    seed: int = 1901,
) -> Invoice:
    rng = random.Random(seed)
    subtotal = Decimal("100000.00")
    return Invoice(
        invoice_number=number,
        invoice_date=inv_date,
        delivery_date=inv_date,
        due_date=date(inv_date.year, inv_date.month, min(28, inv_date.day + 10)),
        currency="KZT",
        supplier=Party(
            name="ТОО Поставщик",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        buyer=Party(
            name="АО Покупатель",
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
        vat_mode=vat_mode,
        vat_amount=vat_amount,
        total_amount=total_amount,
    )


def test_p02_counterparty_evidence_and_role_swap_guard() -> None:
    inv = _sample_invoice()
    ok_text = (
        f"Счет {inv.invoice_number} от {inv.invoice_date.isoformat()} "
        f"Итого {inv.total_amount} KZT НДС {inv.vat_amount}\n"
        f"Поставщик: {inv.supplier.name} БИН {inv.supplier.bin_iin} IBAN {inv.supplier.iban}\n"
        f"Покупатель: {inv.buyer.name} БИН {inv.buyer.bin_iin} IBAN {inv.buyer.iban}"
    )
    ok_parsed = ParsedDocument(
        filename="ok.pdf",
        sha256="a" * 64,
        page_count=1,
        text=ok_text,
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1, text=ok_text, char_count=len(ok_text), is_scanned_likely=False
            )
        ],
    )
    report = DiscrepancyReport(invoice_number=inv.invoice_number, is_valid=True, discrepancies=[])
    ev_ok, status_ok = build_invoice_evidence(inv, ok_parsed, report)
    assert status_ok == "auto_accepted"
    assert ev_ok["supplier.iban"].review_status == "auto_accepted"
    assert ev_ok["buyer.bin_iin"].review_status == "auto_accepted"

    # Swapped supplier/buyer BIN & IBAN -> never auto_accepted
    swapped_inv = inv.model_copy(
        update={
            "supplier": inv.supplier.model_copy(
                update={"bin_iin": inv.buyer.bin_iin, "iban": inv.buyer.iban}
            ),
            "buyer": inv.buyer.model_copy(
                update={"bin_iin": inv.supplier.bin_iin, "iban": inv.supplier.iban}
            ),
        }
    )
    ev_swap, status_swap = build_invoice_evidence(swapped_inv, ok_parsed, report)
    assert status_swap == "ambiguous"
    assert "counterparty_role_swapped" in ev_swap["supplier.bin_iin"].review_reasons
    assert "counterparty_role_swapped" in ev_swap["supplier.iban"].review_reasons

    # Ungrounded valid-checksum supplier IBAN -> needs_review (never auto_accepted)
    ghost_iban = generate_valid_kz_iban(random.Random(9999))
    ghost_inv = inv.model_copy(
        update={"supplier": inv.supplier.model_copy(update={"iban": ghost_iban})}
    )
    ev_ghost, status_ghost = build_invoice_evidence(ghost_inv, ok_parsed, report)
    assert status_ghost == "needs_review"
    assert "ungrounded" in ev_ghost["supplier.iban"].review_reasons

    # Identical supplier/buyer BIN -> ambiguous
    same_bin_inv = inv.model_copy(
        update={"buyer": inv.buyer.model_copy(update={"bin_iin": inv.supplier.bin_iin})}
    )
    ev_same, status_same = build_invoice_evidence(same_bin_inv, ok_parsed, report)
    assert status_same == "ambiguous"
    assert "identical_counterparty_bins" in ev_same["supplier.bin_iin"].review_reasons


def test_p16_vat_rate_date_mismatch_warnings() -> None:
    validator = InvoiceValidator()

    inv_12_in_2026 = _sample_invoice(
        inv_date=date(2026, 6, 1),
        vat_mode="standard_12",
        vat_amount=Decimal("12000.00"),
        total_amount=Decimal("112000.00"),
    )
    rep_12 = validator.validate(inv_12_in_2026)
    assert rep_12.is_valid is True
    assert "VAT_RATE_DATE_MISMATCH" in {d.code for d in rep_12.discrepancies}

    inv_16_in_2025 = _sample_invoice(inv_date=date(2025, 6, 1), vat_mode="standard_16")
    assert "VAT_RATE_DATE_MISMATCH" in {
        d.code for d in validator.validate(inv_16_in_2025).discrepancies
    }

    inv_5_in_2027 = _sample_invoice(
        inv_date=date(2027, 2, 1),
        vat_mode="standard_5",
        vat_amount=Decimal("5000.00"),
        total_amount=Decimal("105000.00"),
    )
    assert "VAT_RATE_DATE_MISMATCH" in {
        d.code for d in validator.validate(inv_5_in_2027).discrepancies
    }

    inv_16_in_2026 = _sample_invoice(inv_date=date(2026, 6, 1), vat_mode="standard_16")
    assert not any(
        d.code == "VAT_RATE_DATE_MISMATCH" for d in validator.validate(inv_16_in_2026).discrepancies
    )

    inv_12_in_2025 = _sample_invoice(
        inv_date=date(2025, 6, 1),
        vat_mode="standard_12",
        vat_amount=Decimal("12000.00"),
        total_amount=Decimal("112000.00"),
    )
    assert not any(
        d.code == "VAT_RATE_DATE_MISMATCH" for d in validator.validate(inv_12_in_2025).discrepancies
    )


def test_early_page_limit_avoids_extract_text() -> None:
    pdf_3p = _make_pdf_bytes(["Hello page 1"], pages=3)
    with patch("pypdf._page.PageObject.extract_text") as mock_extract:
        with pytest.raises(PdfPageLimitError) as exc_info:
            parse_pdf(pdf_3p, filename="three.pdf", max_pages=2)
    assert exc_info.value.page_count == 3
    mock_extract.assert_not_called()


@pytest.mark.asyncio
async def test_business_duplicate_upload_limits_sql_metrics_and_unified_version(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "v190_api.db"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        rag_enabled=False,
        max_upload_bytes=100_000,
        max_upload_pages=2,
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    inv = _sample_invoice()

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": inv.model_dump_json()}})

    with httpx.Client(transport=httpx.MockTransport(_handler)) as http_client:
        extractor = LLMExtractor(settings=settings, http_client=http_client)
        pipeline = InvoicePipeline(settings=settings, extractor=extractor)
        app = create_app(settings=settings, pipeline=pipeline, auto_create_tables=True)
        assert app.version == __version__ == "1.9.0"

        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                lines = [
                    f"Invoice {inv.invoice_number} date {inv.invoice_date.isoformat()}",
                    f"Total {inv.total_amount} KZT VAT {inv.vat_amount}",
                    f"Supplier BIN {inv.supplier.bin_iin} IBAN {inv.supplier.iban}",
                    f"Buyer BIN {inv.buyer.bin_iin} IBAN {inv.buyer.iban}",
                ]
                pdf_a = _make_pdf_bytes(lines)
                pdf_b = _make_pdf_bytes([*lines, "Re-exported copy with different bytes"])

                r1 = await client.post(
                    "/documents?sync=true",
                    files={"file": ("inv_a.pdf", pdf_a, "application/pdf")},
                )
                assert r1.status_code == 201
                assert r1.json()["status"] == "processed"

                r2 = await client.post(
                    "/documents?sync=true",
                    files={"file": ("inv_b.pdf", pdf_b, "application/pdf")},
                )
                assert r2.status_code == 201
                doc2_id = r2.json()["document_id"]
                assert doc2_id != r1.json()["document_id"]

                d2 = (await client.get(f"/documents/{doc2_id}")).json()
                assert d2["review_status"] == "needs_review"
                assert any(
                    item["code"] == "DUPLICATE_DOCUMENT"
                    for item in d2["validation_summary"]["discrepancies"]
                )
                assert d2["extraction_runs"][0]["pipeline_version"] == __version__

                # Early page limit -> 413
                pdf_3p = _make_pdf_bytes(["Too many pages"], pages=3)
                r_pages = await client.post(
                    "/documents?sync=true",
                    files={"file": ("3p.pdf", pdf_3p, "application/pdf")},
                )
                assert r_pages.status_code == 413

                # Oversized upload -> 413
                oversized = b"%PDF-1.4\n" + (b"0" * 105_000)
                r_big = await client.post(
                    "/documents?sync=true",
                    files={"file": ("big.pdf", oversized, "application/pdf")},
                )
                assert r_big.status_code == 413

                # SQL aggregate /metrics/summary
                m = (await client.get("/metrics/summary")).json()
                assert m["total_documents"] == 2
                assert m["processed_count"] == 2
                assert m["by_status"]["processed"] == 2
                assert m["validation_pass_rate"] == 1.0
                assert m["avg_llm_latency_ms"] is not None


@pytest.mark.asyncio
async def test_postgres_fts_or_and_atomic_rate_limiter() -> None:
    pg_url = os.getenv("TEST_POSTGRES_URL")
    if not pg_url:
        pytest.skip("TEST_POSTGRES_URL not set; skipping live PostgreSQL 16 test")

    repo_root = Path(__file__).resolve().parents[1]
    script = (
        "from alembic import command; "
        "from alembic.config import Config; "
        f"cfg = Config({str(repo_root / 'alembic.ini')!r}); "
        f"cfg.set_main_option('sqlalchemy.url', {pg_url!r}); "
        "command.upgrade(cfg, 'head')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Alembic PG upgrade failed: {proc.stderr}"

    engine, session_factory = create_engine_and_sessionmaker(pg_url)
    try:
        # 1. Atomic rate limiter allows exactly 5 of 12 concurrent requests
        limiter = DatabaseRateLimiter(window_seconds=3600)
        key = f"pg-concurrent-{random.randint(100000, 999999)}"
        outcomes = await asyncio.gather(
            *[limiter.check(session_factory, "upload", key, 5) for _ in range(12)]
        )
        allowed_count = sum(1 for ok, _ in outcomes if ok)
        assert allowed_count == 5, f"Expected exactly 5 allowed, got {allowed_count}"

        # 2. Postgres FTS OR finds Russian clause on natural question with stopwords
        doc_id = f"pg-fts-{random.randint(100000, 999999)}"
        async with session_factory() as session:
            session.add(
                DocumentRecord(
                    id=doc_id,
                    filename="pg_fts.pdf",
                    content_sha256=f"{random.getrandbits(256):064x}",
                    status="processed",
                    page_count=1,
                    is_scanned_likely=False,
                )
            )
            session.add(
                DocumentChunkRecord(
                    document_id=doc_id,
                    chunk_index=0,
                    page_number=1,
                    section_heading="Оплата",
                    content="Итоговая сумма договора 1 500 000 тенге, режим НДС standard_16.",
                    token_estimate=16,
                    embedding_model="test-1024",
                    embedding_dim=1024,
                    embedding_json=[0.01] * 1024,
                )
            )
            await session.commit()
            from sqlalchemy import text as sa_text

            vec_lit = "[" + ",".join(["0.01000000"] * 1024) + "]"
            await session.execute(
                sa_text(
                    "UPDATE document_chunks SET embedding = CAST(:v AS vector) "
                    "WHERE document_id = :d"
                ),
                {"v": vec_lit, "d": doc_id},
            )
            await session.commit()

            results, mode = await pgvector_hybrid_retrieve(
                session,
                doc_id,
                "Какая итоговая сумма и режим НДС?",
                [0.01] * 1024,
                top_k=5,
            )
            assert mode == "hybrid_pgvector"
            assert len(results) == 1
            assert results[0].lexical_score is not None and results[0].lexical_score > 0
    finally:
        await engine.dispose()
