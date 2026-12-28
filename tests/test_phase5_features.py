"""Unit and integration tests for Phase 5 eval_suite, reconciler, evidence, DB/API & Alembic."""

import random
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx
from alembic.config import Config
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from alembic import command
from invoice_intelligence import __version__
from invoice_intelligence.api.app import create_app
from invoice_intelligence.config import Settings
from invoice_intelligence.eval_suite import (
    char_error_rate,
    evaluate_suite,
    normalized_edit_distance,
    wilson_ci_95,
)
from invoice_intelligence.evidence import build_contract_evidence
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.parser import ParsedDocument, ParsedPage
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.reconciler import reconcile_contract_act
from invoice_intelligence.schemas import (
    ContractActExtraction,
    ExtractedParty,
    Invoice,
    LineItem,
    Party,
)
from invoice_intelligence.validator import InvoiceValidator


def _make_pdf(pages: list[str | None]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for txt in pages:
        if txt:
            c.drawString(50, 750, txt)
        c.showPage()
    c.save()
    return buf.getvalue()


def _sample_invoice(num: str = "INV-P5-1") -> Invoice:
    rng = random.Random(505)
    return Invoice(
        invoice_number=num,
        invoice_date=date(2026, 9, 10),
        currency="KZT",
        supplier=Party(
            name="Test P5 LLP",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        buyer=Party(
            name="Test Buyer JSC",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        line_items=[
            LineItem(
                description="Audit Service",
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


class _CountingFakeOcr:
    engine_name = "fake_ocr"
    dpi = 200
    lang = "cyrillic"

    def __init__(self, text: str) -> None:
        self.text = text
        self.call_count = 0

    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
        self.call_count += 1
        return {p: self.text for p in page_numbers}


def test_eval_suite_metrics_and_regression_detection() -> None:
    assert char_error_rate("D9-2-1", "09-2-1") == round(1 / 6, 4) or abs(
        char_error_rate("D9-2-1", "09-2-1") - 1 / 6
    ) < 1e-6
    assert normalized_edit_distance("09-2-1", "09-2-1") == 0.0
    lo, hi = wilson_ci_95(6, 20)
    assert 0.14 < lo < 0.15 and 0.51 < hi < 0.53

    ref = [
        {
            "filename": "doc1.pdf",
            "document_number": "A-1",
            "document_date": "2025-01-10",
            "currency": "KZT",
            "total_amount": "1000.00",
        },
        {
            "filename": "kz_ext_02.pdf",
            "document_number": "B-2",
            "document_date": "2025-02-15",
            "currency": "KZT",
            "total_amount": None,
        },
    ]
    base_preds = [
        {
            "filename": "doc1.pdf",
            "status": "processed",
            "review_status": "auto_accepted",
            "pred": {
                "document_number": "A-1",
                "document_date": "2025-01-10",
                "currency": "KZT",
                "total_amount": "1000",
            },
            "ocr_ms": 1000,
            "llm_ms": 2000,
        },
        {
            "filename": "kz_ext_02.pdf",
            "status": "processed",
            "review_status": "needs_review",
            "pred": {
                "document_number": "B-2",
                "document_date": "2025-02-15",
                "currency": "KZT",
                "total_amount": "500",
            },
            "ocr_ms": 1000,
            "llm_ms": 2000,
        },
    ]
    base_rep = evaluate_suite(ref, base_preds, label="base")
    assert base_rep.document_exact_match_count == 1
    assert base_rep.null_tp == 0 and base_rep.null_fp == 1
    assert base_rep.no_invented_total_02 is False
    assert base_rep.doc_coverage == 0.5 and base_rep.doc_far == 0.0

    cand_preds = [
        {
            "filename": "doc1.pdf",
            "status": "processed",
            "review_status": "auto_accepted",
            "pred": {
                "document_number": "A-9",
                "document_date": "2025-01-10",
                "currency": "KZT",
                "total_amount": "1000",
            },
        },
        {
            "filename": "kz_ext_02.pdf",
            "status": "processed",
            "review_status": "needs_review",
            "pred": {
                "document_number": "B-2",
                "document_date": "2025-02-15",
                "currency": "KZT",
                "total_amount": None,
            },
        },
    ]
    cand_rep = evaluate_suite(ref, cand_preds, label="cand", baseline_report=base_rep)
    assert cand_rep.no_invented_total_02 is True
    assert cand_rep.null_specificity == 1.0
    assert cand_rep.doc_far == 1.0  # doc1 was auto_accepted with wrong number!
    assert cand_rep.regressions == ["doc1.pdf:document_number"]


def test_reconciler_vat_ids_cross_page_and_evidence_statuses() -> None:
    parsed = ParsedDocument(
        filename="contract.pdf",
        sha256="b" * 64,
        page_count=2,
        text=(
            "Договор поставки № 9-02-35\n«О2» августа 2022 года\n"
            "Общая сумма 10 000 000 тенге. НДС не облагается.\n\n"
            "Приложение №1 к Договору № 09-02-35 от 02.08.2022\nСПЕЦИФИКАЦИЯ"
        ),
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text=(
                    "Договор поставки № 9-02-35\n«О2» августа 2022 года\n"
                    "Общая сумма 10 000 000 тенге. НДС не облагается."
                ),
                char_count=100,
                is_scanned_likely=False,
            ),
            ParsedPage(
                page_number=2,
                text="Приложение №1 к Договору № 09-02-35 от 02.08.2022\nСПЕЦИФИКАЦИЯ",
                char_count=65,
                is_scanned_likely=False,
            ),
        ],
    )
    raw = ContractActExtraction(
        document_type="contract",
        document_number="9-02-35",
        document_date=date(2022, 8, 16),  # wrong day!
        currency="KZT",
        total_amount=Decimal("10000000"),
        vat_mode="included_12",  # wrong default!
        vat_amount=Decimal("12000000"),  # hallucinated > total!
        supplier=ExtractedParty(name="ТОО Тест", bin_iin="220 140 006 999", iban="HSBKKZKX"),
        buyer=ExtractedParty(name="ОФ Тест", bin_iin="KZ97601A871001692501", iban="user@mail.kz"),
    )
    rec, meta = reconcile_contract_act(raw, parsed)
    assert rec.document_number == "09-02-35"
    assert rec.document_date == date(2022, 8, 2)
    assert rec.vat_mode == "exempt"
    assert rec.vat_amount is None
    assert rec.supplier.bin_iin == "220140006999"
    assert rec.supplier.iban is None  # BIC stripped
    assert rec.buyer.bin_iin is None  # IBAN moved out of bin_iin
    assert rec.buyer.iban == "KZ97601A871001692501"

    val = InvoiceValidator().validate_contract_act(rec)
    evidence, doc_status = build_contract_evidence(rec, parsed, val, reconcile_meta=meta)
    assert evidence["document_number"].extraction_method == "cross_page_reconciled"
    assert evidence["document_date"].review_status == "auto_accepted"
    assert doc_status in ("auto_accepted", "rejected")  # rejected if synthetic BIN fails mod-11


async def test_api_non_blocking_ocr_and_versioned_force_reprocess(tmp_path: Path) -> None:
    db_path = tmp_path / "phase5_api.db"
    inv_v1 = _sample_invoice("INV-V1")
    inv_v2 = _sample_invoice("INV-V2")
    responses = [inv_v1, inv_v2]
    call_idx = {"i": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        inv = responses[min(call_idx["i"], len(responses) - 1)]
        call_idx["i"] += 1
        return httpx.Response(
            200,
            json={
                "message": {"content": inv.model_dump_json()},
                "prompt_eval_count": 100,
                "eval_count": 60,
            },
        )

    fake_ocr = _CountingFakeOcr(
        "Invoice INV-V1 Date 2026-09-10 Total 112000.00 KZT VAT 12% 12000.00"
    )
    scan_pdf = _make_pdf([None])
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        ocr_enabled=True,
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        pipeline = InvoicePipeline(
            settings=settings,
            extractor=LLMExtractor(settings=settings, http_client=mock_client, max_attempts=1),
            ocr_engine=fake_ocr,
        )
        app = create_app(settings=settings, pipeline=pipeline, auto_create_tables=True)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                # First upload (sync=false): background task runs OCR once.
                r1 = await client.post(
                    "/documents?sync=false",
                    files={"file": ("scan.pdf", scan_pdf, "application/pdf")},
                )
                assert r1.status_code == 202
                doc_id = r1.json()["document_id"]
                assert fake_ocr.call_count == 1  # ASGITransport awaits BackgroundTasks

                # Duplicate upload MUST return 200 idempotent replay with ZERO extra OCR calls!
                r2 = await client.post(
                    "/documents?sync=false",
                    files={"file": ("scan.pdf", scan_pdf, "application/pdf")},
                )
                assert r2.status_code == 200
                assert r2.json()["idempotent_replay"] is True
                assert fake_ocr.call_count == 1

                # Force reprocess creates run_version=2 and flips is_current.
                r3 = await client.post(
                    "/documents?sync=true&force_reprocess=true",
                    files={"file": ("scan.pdf", scan_pdf, "application/pdf")},
                )
                assert r3.status_code == 201
                assert r3.json()["document_id"] == doc_id
                assert r3.json()["idempotent_replay"] is False

                detail = (await client.get(f"/documents/{doc_id}")).json()
                assert detail["document_type"] == "invoice"
                assert detail["review_status"] is not None
                assert detail["ocr_applied"] is True
                assert detail["ocr_pages"] == [1]
                assert detail["extracted"]["invoice_number"] == "INV-V2"
                assert detail["invoice"]["invoice_number"] == "INV-V2"
                assert detail["evidence"] is not None
                runs = detail["extraction_runs"]
                assert len(runs) == 2
                assert [r["run_version"] for r in runs] == [1, 2]
                assert [r["is_current"] for r in runs] == [False, True]
                assert runs[1]["ocr_engine"] == "fake_ocr"
                assert runs[1]["pipeline_version"] == __version__


def test_reconciler_prefix_strip_ocr_date_boundary_and_ungrounded_date() -> None:
    parsed = ParsedDocument(
        filename="annex_fix.pdf",
        sha256="c" * 64,
        page_count=2,
        text=(
            "Договор поставки № 9 - 11\nг. Астана\nОбщая сумма 100 000 тенге.\n\n"
            "Приложение №1 к Договору № 09-02- 35 от _06.09.2022r\nСПЕЦИФИКАЦИЯ"
        ),
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text="Договор поставки № 9 - 11\nг. Астана\nОбщая сумма 100 000 тенге.",
                char_count=62,
                is_scanned_likely=False,
            ),
            ParsedPage(
                page_number=2,
                text="Приложение №1 к Договору № 09-02- 35 от _06.09.2022r\nСПЕЦИФИКАЦИЯ",
                char_count=66,
                is_scanned_likely=False,
            ),
        ],
    )
    raw = ContractActExtraction(
        document_type="contract",
        document_number="Договор № 9 - 11",
        document_date=date(2023, 1, 1),  # completely ungrounded hallucination!
        currency="KZT",
        total_amount=Decimal("100000"),
        vat_mode="unknown",
        supplier=ExtractedParty(name="ТОО Поставщик"),
        buyer=ExtractedParty(name="ТОО Покупатель"),
    )
    rec, meta = reconcile_contract_act(raw, parsed)
    assert rec.document_number == "9-11"
    assert rec.document_date == date(2022, 9, 6)
    assert "document_date_replaced_ungrounded_with_annex" in meta.notes

    # Annex with hyphen-spaced number completes shorter prefix-stripped ID.
    parsed_num = parsed.model_copy(
        update={
            "pages": [
                ParsedPage(
                    page_number=1,
                    text="Договор поставки № 9-02-35\nг. Астана\nОбщая сумма 100 000 тенге.",
                    char_count=64,
                    is_scanned_likely=False,
                ),
                parsed.pages[1],
            ]
        }
    )
    raw_num = raw.model_copy(update={"document_number": "Договор № 9-02-35"})
    rec_num, _ = reconcile_contract_act(raw_num, parsed_num)
    assert rec_num.document_number == "09-02-35"

    # Ungrounded date with NO annex date MUST be cleared to None.
    no_annex = ParsedDocument(
        filename="no_annex.pdf",
        sha256="d" * 64,
        page_count=1,
        text="Договор № 12-A\nг. Астана\nОбщая сумма 50 000 тенге.",
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text="Договор № 12-A\nг. Астана\nОбщая сумма 50 000 тенге.",
                char_count=50,
                is_scanned_likely=False,
            )
        ],
    )
    raw_hall = raw.model_copy(
        update={"document_number": "12-A", "document_date": date(2023, 1, 1)}
    )
    rec_hall, meta_hall = reconcile_contract_act(raw_hall, no_annex)
    assert rec_hall.document_date is None
    assert "document_date_ungrounded_rejected" in meta_hall.notes

    # Glued OCR numeric date («28»022022г.) and missing space («15июня 2022 года) MUST ground.
    glued_num = no_annex.model_copy(
        update={
            "pages": [
                ParsedPage(
                    page_number=1,
                    text="Акт выполненных работ от «28»022022г. Итого 50 000 тенге.",
                    char_count=58,
                    is_scanned_likely=False,
                )
            ],
            "text": "Акт выполненных работ от «28»022022г. Итого 50 000 тенге.",
        }
    )
    raw_glued_num = raw.model_copy(
        update={"document_type": "act", "document_number": None, "document_date": date(2022, 2, 28)}
    )
    rec_gn, meta_gn = reconcile_contract_act(raw_glued_num, glued_num)
    assert rec_gn.document_date == date(2022, 2, 28)
    ev_gn, _ = build_contract_evidence(
        rec_gn, glued_num, InvoiceValidator().validate_contract_act(rec_gn), reconcile_meta=meta_gn
    )
    assert ev_gn["document_date"].review_status == "auto_accepted"

    glued_txt = no_annex.model_copy(
        update={
            "pages": [
                ParsedPage(
                    page_number=1,
                    text="ДОГОВОР № 07-01-13\n«15июня 2022 года\nСумма 50 000 тенге.",
                    char_count=58,
                    is_scanned_likely=False,
                )
            ],
            "text": "ДОГОВОР № 07-01-13\n«15июня 2022 года\nСумма 50 000 тенге.",
        }
    )
    raw_glued_txt = raw.model_copy(
        update={"document_number": "07-01-13", "document_date": date(2022, 6, 15)}
    )
    rec_gt, meta_gt = reconcile_contract_act(raw_glued_txt, glued_txt)
    assert rec_gt.document_date == date(2022, 6, 15)
    ev_gt, _ = build_contract_evidence(
        rec_gt, glued_txt, InvoiceValidator().validate_contract_act(rec_gt), reconcile_meta=meta_gt
    )
    assert ev_gt["document_date"].review_status == "auto_accepted"


def test_alembic_0001_0002_0003_round_trip_sqlite(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "alembic_p5.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    monkeypatch.setenv("DATABASE_URL", db_url)

    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_evidence_boundaries_multilingual_dates_and_math_error_propagation() -> None:
    from invoice_intelligence.evidence import build_invoice_evidence

    parsed_bad = ParsedDocument(
        filename="boundaries.pdf",
        sha256="e" * 64,
        page_count=1,
        text="от 20 декабря 2012 года № 562. Колонки: 1 2 3 4 5 6 7 8 9. Итого 50 000 тг.",
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text="от 20 декабря 2012 года № 562. Колонки: 1 2 3 4 5 6 7 8 9. Итого 50 000 тг.",
                char_count=75,
                is_scanned_likely=False,
            )
        ],
    )
    ext_bad = ContractActExtraction(
        document_type="contract",
        document_number="12",  # must NOT match "2012"
        document_date=date(2012, 12, 20),
        currency="KZT",  # MUST match "тг."
        total_amount=Decimal("456"),  # must NOT match "1 2 3 4 5 6 7 8 9"
        vat_mode="unknown",
        supplier=ExtractedParty(name="ТОО Поставщик"),
        buyer=ExtractedParty(name="ТОО Покупатель"),
    )
    ev_bad, _ = build_contract_evidence(
        ext_bad, parsed_bad, InvoiceValidator().validate_contract_act(ext_bad)
    )
    assert "ungrounded" in ev_bad["total_amount"].review_reasons
    assert "ungrounded" in ev_bad["document_number"].review_reasons
    assert ev_bad["currency"].review_status == "auto_accepted"

    # Prose document_number -> structural_artifact.
    ext_prose = ext_bad.model_copy(update={"document_number": "оферты от 01.10.2018 г."})
    ev_prose, _ = build_contract_evidence(
        ext_prose, parsed_bad, InvoiceValidator().validate_contract_act(ext_prose)
    )
    assert "structural_artifact" in ev_prose["document_number"].review_reasons
    assert ev_prose["document_number"].review_status != "auto_accepted"

    # IBAN stuffed into invoice_number -> structural_artifact, never auto_accepted.
    inv_iban = _sample_invoice("DE00000000000000000000").model_copy(
        update={
            "currency": "EUR",
            "total_amount": Decimal("119.00"),
            "subtotal": Decimal("100.00"),
            "vat_mode": "other_tax",
            "vat_amount": Decimal("19.00"),
        }
    )
    parsed_iban = ParsedDocument(
        filename="iban_num.pdf",
        sha256="1" * 64,
        page_count=1,
        text="INVOICE DE00000000000000000000 Total 119.00 EUR",
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text="INVOICE DE00000000000000000000 Total 119.00 EUR",
                char_count=49,
                is_scanned_likely=False,
            )
        ],
    )
    ev_iban, _ = build_invoice_evidence(
        inv_iban, parsed_iban, InvoiceValidator().validate(inv_iban)
    )
    assert "structural_artifact" in ev_iban["invoice_number"].review_reasons
    assert ev_iban["invoice_number"].review_status != "auto_accepted"

    # Comma-grouped amount + English/slash dates.
    parsed_en = ParsedDocument(
        filename="en.pdf",
        sha256="f" * 64,
        page_count=1,
        text="Invoice INV-1. Invoice Date Sep 15, 2026. Alt: 11/15/2019. Total 1,000.00 USD.",
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text=(
                    "Invoice INV-1. Invoice Date Sep 15, 2026. Alt: 11/15/2019. Total 1,000.00 USD."
                ),
                char_count=78,
                is_scanned_likely=False,
            )
        ],
    )
    inv_en = _sample_invoice("INV-1").model_copy(
        update={
            "invoice_date": date(2026, 9, 15),
            "currency": "USD",
            "total_amount": Decimal("1000.00"),
            "subtotal": Decimal("1000.00"),
            "vat_mode": "exempt",
            "vat_amount": Decimal("0.00"),
        }
    )
    ev_en, _ = build_invoice_evidence(
        inv_en, parsed_en, InvoiceValidator().validate(inv_en)
    )
    assert ev_en["invoice_date"].review_status == "auto_accepted"
    assert ev_en["total_amount"].review_status == "needs_review"  # math error from 100000 line
    assert "invoice_math_error" in ev_en["total_amount"].review_reasons

    # Slash date grounding check.
    inv_slash = inv_en.model_copy(
        update={
            "invoice_date": date(2019, 11, 15),
            "subtotal": Decimal("1000.00"),
            "line_items": [
                LineItem(
                    description="Svc",
                    quantity=Decimal("1"),
                    unit_price=Decimal("1000.00"),
                    line_total=Decimal("1000.00"),
                )
            ],
        }
    )
    ev_slash, _ = build_invoice_evidence(
        inv_slash, parsed_en, InvoiceValidator().validate(inv_slash)
    )
    assert ev_slash["invoice_date"].review_status == "auto_accepted"
    assert ev_slash["total_amount"].review_status == "auto_accepted"


def test_ollama_payload_sets_num_predict_per_schema() -> None:
    import json

    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append(body)
        if len(captured) == 1:
            content = _sample_invoice("INV-NP").model_dump_json()
        else:
            content = ContractActExtraction(
                document_type="contract",
                document_number="C-1",
                document_date=date(2025, 1, 10),
                currency="KZT",
                total_amount=Decimal("1000.00"),
                vat_mode="unknown",
                supplier=ExtractedParty(name="S"),
                buyer=ExtractedParty(name="B"),
            ).model_dump_json()
        return httpx.Response(
            200,
            json={"message": {"content": content}, "prompt_eval_count": 10, "eval_count": 10},
        )

    settings = Settings(_env_file=None, llm_provider="local")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        ext = LLMExtractor(settings=settings, http_client=client, max_attempts=1)
        ext.extract("Invoice INV-NP")
        ext.extract_contract_act("Contract C-1")

    assert captured[0]["options"]["num_predict"] == 2048
    assert captured[1]["options"]["num_predict"] == 1024
