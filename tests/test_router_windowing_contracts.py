"""Unit and integration tests for DocumentRouter, Page Windowing, and ContractActExtraction."""

import json
import random
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from invoice_intelligence.api.app import create_app
from invoice_intelligence.config import Settings
from invoice_intelligence.extractor import LLMExtractor, build_contract_act_schema
from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.parser import ParsedDocument, ParsedPage
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.router import classify_document
from invoice_intelligence.schemas import ContractActExtraction, ExtractedParty
from invoice_intelligence.validator import InvoiceValidator
from invoice_intelligence.windowing import DEFAULT_MAX_WINDOW_CHARS, select_page_window

_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\arial.ttf"),
    Path("/mnt/c/Windows/Fonts/arial.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
)


def _register_font() -> str:
    name = "TestKZSans"
    if name in pdfmetrics.getRegisteredFontNames():
        return name
    for cand in _FONT_CANDIDATES:
        if cand.exists():
            pdfmetrics.registerFont(TTFont(name, str(cand)))
            return name
    return "Helvetica"


def _make_parsed(page_texts: list[str]) -> ParsedDocument:
    pages = [
        ParsedPage(
            page_number=i,
            text=txt,
            char_count=len(txt),
            is_scanned_likely=len(txt) < 30,
        )
        for i, txt in enumerate(page_texts, start=1)
    ]
    return ParsedDocument(
        filename="test.pdf",
        sha256="0" * 64,
        page_count=len(pages),
        text="\n\n".join(page_texts),
        is_scanned_likely=False,
        pages=pages,
    )


def _make_pdf_bytes(lines: list[str]) -> bytes:
    font = _register_font()
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont(font, 11)
    y = 780
    for line in lines:
        c.drawString(40, y, line)
        y -= 18
    c.showPage()
    c.save()
    return buf.getvalue()


def test_classify_document_routes_invoices_contracts_and_acts() -> None:
    inv_1c = _make_parsed(
        ["Образец платежного поручения\nСчет на оплату №2026-051\nДоговор: № 07/12-2026"]
    )
    assert classify_document(inv_1c).document_type == "invoice"

    inv_r1 = _make_parsed(["Шот-фактура / Счет-фактура № 2026-114 от 15 мая 2026"])
    assert classify_document(inv_r1).document_type == "invoice"

    inv_en = _make_parsed(["Amazon Web Services Invoice\nInvoice Number: 42183017\nBill To:"])
    assert classify_document(inv_en).document_type == "invoice"

    inv_nl = _make_parsed(["FACTUUR. Coolblue B.V. Factuurnummer: 993548900"])
    assert classify_document(inv_nl).document_type == "invoice"

    # Multi-page contract whose LAST page is a blank Act annex MUST still route as "contract".
    contract = _make_parsed(
        [
            "Договор поставки № 09-2-1 от 16 января 2023 года. Предмет договора: поставка.",
            "2. Стоимость договора составляет 16 664 591,25 тенге.",
            "Приложение №2 к Договору\nАКТ ПРИЕМА-ПЕРЕДАЧИ ТОВАРА\nот ___ № ___",
        ]
    )
    decision = classify_document(contract)
    assert decision.document_type == "contract"
    assert decision.confidence == "high"

    act = _make_parsed(["Акт выполненных работ\nот 31.01.2023\nИсполнитель выполнил услуги."])
    assert classify_document(act).document_type == "act"

    unknown = _make_parsed(["Random document text without any markers."])
    fallback = classify_document(unknown)
    assert fallback.document_type == "invoice"
    assert fallback.confidence == "low"

    # Kazakh contracts & supplementary agreements -> contract.
    kz_contract = _make_parsed(
        ["Қызмет көрсету туралы шарт\n№207 2025-04-03\nТөлем шоты көрсетілген."]
    )
    assert classify_document(kz_contract).document_type == "contract"

    kz_supp = _make_parsed(
        ["Көрсетілетін қызметтерді мемлекеттік сатып алу туралы шартқа № 23 қосымша келісім"]
    )
    assert classify_document(kz_supp).document_type == "contract"

    # KZ Form R-1 with "Договор (контракт)" reference row above title -> act.
    r1_act = _make_parsed(
        [
            "Приложение 50 к приказу № 562\nФорма Р-1\n"
            + ("Заказчик ТОО Альфа адрес длинный текст " * 14)
            + "\nДоговор (контракт) Договор оферты от 01.10.2018 г.\n"
            "АКТ ВЫПОЛНЕННЫХ РАБОТ (ОКАЗАННЫХ УСЛУГ)"
        ]
    )
    assert classify_document(r1_act).document_type == "act"

    # XML-rendered EU e-invoice with "Contract: -" near top and standalone INVOICE at bottom.
    eu_inv = _make_parsed(
        [
            "Document Number\nIssue Date 2026-01-15\nReferences\nContract: -\n"
            + ("Seller address and lines " * 50)
            + "\nINVOICE\n"
        ]
    )
    assert classify_document(eu_inv).document_type == "invoice"

    # OCR homoglyph: Latin "AKT" above "приема-передачи" with contract reference -> act.
    akt_ocr = _make_parsed(
        ["Заказчик: АО Аэропорт\nAKT\nприема-передачи\nсогласно договору № 1 от 11.07.2019"]
    )
    assert classify_document(akt_ocr).document_type == "act"


def test_select_page_window_preserves_short_and_windows_long_contracts() -> None:
    short = _make_parsed(["Счет на оплату №1 на сумму 100 000 тенге"])
    win_short = select_page_window(short, document_type="invoice")
    assert win_short.was_truncated is False
    assert win_short.selected_pages == [1]
    assert win_short.windowed_chars == win_short.original_chars

    boilerplate = "Общие положения о форс-мажоре и порядке урегулирования споров. " * 60
    pages = [
        "Договор поставки № 09-02-35 от 06.09.2022 г. г. Астана. " + ("Стороны " * 120),
        "2. Предмет договора и порядок оплаты. Стоимость договора указана в приложении. "
        + ("Условия " * 120),
        boilerplate,
        "Приложение №1 к Договору № 09-02-35. СПЕЦИФИКАЦИЯ. Итого: 1 500 000 тенге. "
        + ("Позиция " * 80),
        boilerplate,
        boilerplate,
        "Приложение №2. АКТ ПРИЕМА-ПЕРЕДАЧИ от ___ № ___ _________",
    ]
    long_doc = _make_parsed(pages)
    assert len(long_doc.text) > DEFAULT_MAX_WINDOW_CHARS

    win = select_page_window(long_doc, document_type="contract", max_chars=9500)
    assert win.was_truncated is True
    assert win.windowed_chars <= 9500
    assert win.estimated_tokens <= 5500
    assert 1 in win.selected_pages
    assert 4 in win.selected_pages  # Specification + Итого page must survive!
    assert 7 not in win.selected_pages  # Blank annex template should be skipped.
    assert win.selected_pages == sorted(win.selected_pages)
    assert "[Страница 1/7]" in win.text
    assert "[Страница 4/7]" in win.text


def test_contract_extraction_schema_and_validation_rules() -> None:
    schema = build_contract_act_schema()
    assert {"document_number", "document_date", "total_amount", "unit_price"} <= set(
        schema["required"]
    )
    assert schema["additionalProperties"] is False
    assert "per-unit price" in schema["properties"]["total_amount"]["description"]

    rng = random.Random(303)
    valid_bin = generate_valid_kz_bin_iin(rng)
    bad_bin = f"{valid_bin[:-1]}{(int(valid_bin[-1]) + 1) % 10}"
    valid_iban = generate_valid_kz_iban(rng)

    # Unit-price-only contract (kz_ext_02 pattern): missing total produces warning, NOT error.
    doc_unit_only = ContractActExtraction(
        document_type="contract",
        document_number="09-2",
        document_date=date(2022, 5, 11),
        currency="KZT",
        total_amount=None,
        unit_price=Decimal("9000000.00"),
        vat_mode="unknown",
        supplier=ExtractedParty(name="ТОО Экзоскелет", bin_iin=valid_bin, iban=valid_iban),
        buyer=ExtractedParty(name="ОФ Қазақстан халқына"),
    )
    validator = InvoiceValidator()
    rep = validator.validate_contract_act(doc_unit_only)
    assert rep.is_valid is True
    assert [d.code for d in rep.discrepancies] == ["MISSING_TOTAL_AMOUNT"]

    # Invalid BIN + inverted expiration_date produce errors.
    bad_contract = doc_unit_only.model_copy(
        update={
            "document_number": None,
            "expiration_date": date(2022, 5, 1),
            "supplier": ExtractedParty(name="ТОО Плохой БИН", bin_iin=bad_bin),
        }
    )
    bad_rep = validator.validate_contract_act(bad_contract)
    assert bad_rep.is_valid is False
    codes = {d.code for d in bad_rep.discrepancies}
    assert {"MISSING_DOCUMENT_NUMBER", "DATE_ORDER_INVALID", "INVALID_SUPPLIER_BIN"} <= codes


async def test_contract_pipeline_cloud_pii_and_api_persistence(tmp_path: Path) -> None:
    rng = random.Random(404)
    sup_bin = generate_valid_kz_bin_iin(rng)
    sup_iban = generate_valid_kz_iban(rng)

    pdf_bytes = _make_pdf_bytes(
        [
            "Договор поставки № 09-2 от 11.05.2022",
            "Предмет договора: поставка оборудования, цена за единицу 9 000 000 тенге.",
            f"Поставщик ТОО Тест БИН {sup_bin} ИИК {sup_iban}",
            "Общая сумма договора не указана.",
        ]
    )
    captured_body = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_body
        captured_body = request.content.decode("utf-8")
        payload = {
            "document_type": "contract",
            "document_number": "09-2",
            "document_date": "2022-05-11",
            "currency": "KZT",
            "total_amount": None,
            "unit_price": "9000000.00",
            "vat_mode": "unknown",
            "vat_amount": None,
            "supplier": {
                "name": "ТОО Тест",
                "bin_iin": "[KZ_BIN_IIN_1]",
                "iban": "[KZ_IBAN_1]",
            },
            "buyer": {"name": "ОФ Тест", "bin_iin": None, "iban": None},
            "effective_date": None,
            "expiration_date": None,
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 180, "completion_tokens": 90},
            },
        )

    db_path = tmp_path / "contracts.db"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="openai",
        openai_api_key="sk-test",
        pii_masking_enabled=True,
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        pipeline = InvoicePipeline(
            settings=settings,
            extractor=LLMExtractor(
                settings=settings, http_client=mock_client, max_attempts=1, retry_wait_seconds=0
            ),
        )
        app = create_app(settings=settings, pipeline=pipeline, auto_create_tables=True)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.post(
                    "/documents?sync=true",
                    files={"file": ("contract_02.pdf", pdf_bytes, "application/pdf")},
                )
                assert res.status_code == 201
                doc_id = res.json()["document_id"]
                assert res.json()["status"] == "processed"

                # Verify cloud request masked BIN/IBAN.
                assert sup_bin not in captured_body
                assert sup_iban not in captured_body
                assert "[KZ_BIN_IIN_1]" in captured_body
                assert "[KZ_IBAN_1]" in captured_body

                detail = (await client.get(f"/documents/{doc_id}")).json()
                assert detail["invoice"]["document_type"] == "contract"
                assert detail["invoice"]["document_number"] == "09-2"
                assert detail["invoice"]["total_amount"] is None
                assert detail["invoice"]["unit_price"] == "9000000.00"
                assert detail["invoice"]["supplier"]["bin_iin"] == sup_bin
                assert detail["validation_summary"]["is_valid"] is True
                assert len(detail["extraction_runs"]) == 1
