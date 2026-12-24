"""Offline unit and integration tests for pluggable page-level OCR fallback."""

import random
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from invoice_intelligence.api.app import create_app
from invoice_intelligence.config import Settings
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.schemas import Invoice, LineItem, Party


class _FakeOcrEngine:
    def __init__(self, page_texts: dict[int, str]) -> None:
        self.page_texts = page_texts
        self.calls: list[list[int]] = []

    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
        self.calls.append(list(page_numbers))
        return {p: self.page_texts[p] for p in page_numbers if p in self.page_texts}


def _sample_invoice() -> Invoice:
    rng = random.Random(88)
    return Invoice(
        invoice_number="INV-OCR-1",
        invoice_date=date(2026, 9, 1),
        currency="KZT",
        supplier=Party(
            name="Test OCR LLP",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        buyer=Party(
            name="Test Bank JSC",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        line_items=[
            LineItem(
                description="OCR Service",
                quantity=Decimal("1"),
                unit_price=Decimal("100000.00"),
                line_total=Decimal("100000.00"),
            )
        ],
        subtotal=Decimal("100000.00"),
        vat_mode="standard_12",
        vat_amount=Decimal("12000.00"),
        total_amount=Decimal("112000.00"),
    )


def _make_pdf(pages: list[str | None]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for txt in pages:
        if txt:
            c.drawString(50, 750, txt)
        c.showPage()
    c.save()
    return buf.getvalue()


def test_scan_with_ocr_disabled_never_calls_ocr_or_llm() -> None:
    blank_pdf = _make_pdf([None])

    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError("LLM must not be called when OCR is disabled")

    settings = Settings(_env_file=None, llm_provider="local", ocr_enabled=False)
    with httpx.Client(transport=httpx.MockTransport(fail_if_called)) as client:
        pipeline = InvoicePipeline(
            settings=settings,
            extractor=LLMExtractor(settings=settings, http_client=client, max_attempts=1),
        )
        res = pipeline.process_pdf(blank_pdf, filename="scan.pdf")

    assert res.status == "scanned_needs_ocr"
    assert res.parsed.ocr_applied is False
    assert res.parsed.ocr_pages == []


def test_pure_scan_with_ocr_enabled_processes_end_to_end() -> None:
    invoice = _sample_invoice()
    blank_pdf = _make_pdf([None])
    ocr = _FakeOcrEngine(
        {1: "Invoice INV-OCR-1 Date 2026-09-01 Total 112000.00 KZT VAT 12%"}
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": invoice.model_dump_json()},
                "prompt_eval_count": 120,
                "eval_count": 80,
            },
        )

    settings = Settings(_env_file=None, llm_provider="local", ocr_enabled=True)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        pipeline = InvoicePipeline(
            settings=settings,
            extractor=LLMExtractor(settings=settings, http_client=client, max_attempts=1),
            ocr_engine=ocr,
        )
        res = pipeline.process_pdf(blank_pdf, filename="scan.pdf")

    assert ocr.calls == [[1]]
    assert res.parsed.ocr_applied is True
    assert res.parsed.ocr_pages == [1]
    assert res.parsed.is_scanned_likely is False
    assert res.status == "processed"
    assert res.extraction is not None
    assert res.extraction.invoice.invoice_number == "INV-OCR-1"


def test_mixed_pdf_ocrs_only_scanned_pages() -> None:
    invoice = _sample_invoice()
    mixed_pdf = _make_pdf(
        [
            "Invoice INV-OCR-1 Date 2026-09-01 Supplier Test OCR LLP digital header",
            None,
        ]
    )
    ocr = _FakeOcrEngine(
        {
            1: "MUST NOT BE USED FOR DIGITAL PAGE 1",
            2: "Attachment page OCR text: Total 112000.00 KZT VAT 12% 12000.00",
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": invoice.model_dump_json()},
                "prompt_eval_count": 150,
                "eval_count": 85,
            },
        )

    settings = Settings(_env_file=None, llm_provider="local", ocr_enabled=True)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        pipeline = InvoicePipeline(
            settings=settings,
            extractor=LLMExtractor(settings=settings, http_client=client, max_attempts=1),
            ocr_engine=ocr,
        )
        res = pipeline.process_pdf(mixed_pdf, filename="mixed.pdf")

    assert ocr.calls == [[2]]
    assert res.parsed.ocr_applied is True
    assert res.parsed.ocr_pages == [2]
    assert res.parsed.has_mixed_pages is False
    assert "digital header" in res.parsed.text
    assert "Attachment page OCR text" in res.parsed.text
    assert "MUST NOT BE USED" not in res.parsed.text
    assert res.status == "processed"


async def test_api_retry_upgrades_scanned_doc_after_ocr_enabled(tmp_path: Path) -> None:
    invoice = _sample_invoice()
    blank_pdf = _make_pdf([None])
    db_path = tmp_path / "ocr_api.db"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": invoice.model_dump_json()},
                "prompt_eval_count": 140,
                "eval_count": 90,
            },
        )

    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        ocr_enabled=False,
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        pipeline = InvoicePipeline(
            settings=settings,
            extractor=LLMExtractor(settings=settings, http_client=mock_client, max_attempts=1),
        )
        app = create_app(settings=settings, pipeline=pipeline, auto_create_tables=True)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                first = await client.post(
                    "/documents?sync=true",
                    files={"file": ("scan_api.pdf", blank_pdf, "application/pdf")},
                )
                assert first.status_code == 201
                doc_id = first.json()["document_id"]
                assert first.json()["status"] == "scanned_needs_ocr"

                # Enable OCR engine and retry -> transitions scanned_needs_ocr -> processed.
                fake_ocr = _FakeOcrEngine(
                    {1: "Invoice INV-OCR-1 Date 2026-09-01 Total 112000.00 KZT VAT 12%"}
                )
                app.state.pipeline.ocr_engine = fake_ocr
                retried = await client.post(
                    "/documents?sync=true&retry=true",
                    files={"file": ("scan_api.pdf", blank_pdf, "application/pdf")},
                )
                assert retried.status_code == 201
                assert retried.json()["document_id"] == doc_id
                assert retried.json()["idempotent_replay"] is False
                assert retried.json()["status"] == "processed"
                assert fake_ocr.calls == [[1]]
