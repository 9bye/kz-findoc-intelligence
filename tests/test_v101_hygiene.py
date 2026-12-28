"""Regression tests for v1.0.1 universal hygiene fixes."""

from datetime import date
from decimal import Decimal
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from invoice_intelligence.config import Settings
from invoice_intelligence.parser import (
    ParsedDocument,
    ParsedPage,
    is_garbled_ocr_text,
    parse_pdf,
)
from invoice_intelligence.reconciler import reconcile_header_date_and_number
from invoice_intelligence.schemas import (
    ContractActExtraction,
    ExtractedParty,
    Invoice,
    LineItem,
    Party,
)
from invoice_intelligence.validator import InvoiceValidator


def _make_pdf_bytes(lines: list[str]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 780
    for line in lines:
        c.drawString(40, y, line)
        y -= 16
    c.showPage()
    c.save()
    return buf.getvalue()


class _FakeOcrEngine:
    engine_name = "fake-ocr"
    dpi = 200
    lang = "cyrillic"

    def __init__(self) -> None:
        self.requested_pages: list[int] = []

    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
        self.requested_pages = list(page_numbers)
        return {
            pno: (
                "Договор на оказание услуг № 13/09 от 13 сентября 2025 года. "
                "Сумма договора составляет 20 000 тенге ежемесячно."
            )
            for pno in page_numbers
        }


def test_is_garbled_ocr_text_detects_corrupted_layers_without_false_positives() -> None:
    garbled_contract = (
        "floronop Ha ona3anf,e yeryr 4enxeercqnx IE13/09 "
        "r9o I4cnolunreJrb B Jrrqe Ar{peKropa Aeficrnytoqefo Ha ocHoB:tHHI,I "
        "1'1' I{cnonHrrreJlB npoBoAl'r npo$r,uanrnrecKr{e 4esaH$exqzoHrrbre pa6oru "
        "B coorBercrBr{H c HopMaTIIBHBIMII AoKyMerrraMil BbrnoJrHeHHr Pa6or "
        "r,r3 npotfunanurvecKr.rx u acrpe6rrreJrbrrbrx pa6or o6reqa BbrnoJrHeHr4r"
    )
    garbled_invoice = (
        "Cqer Ha onnary Ne 0000000130 or 25 aerycra 2022 r "
        "BHuMaHue! Onnara AaHHoro cqera o3Haqaer cornacue c ycnoBuFMI nocraBKrl roBapa "
        "llocraeulhr BVH 791020300014 l,ll-l Kepraee r ArutpayAaaHrapA A Ng6 KB Ns94 "
        "l4roro 6es H[C 41 000.00 Bcero nanrrlenoeaFrili 1 na cyvttvty 41 000,00 KZT"
    )
    clean_ru_kk = (
        "Қызметтерді сатып алу жөніндегі шарт № 12345 от 14 августа 2024 года. "
        "Поставщик ТОО Тест Сервис, БИН 190640012345, обязуется оказать услуги "
        "полиграфии в срок до 30 сентября 2024 года. Общая сумма составляет 475 000 тенге. "
        "Оплата производится в течение 30 календарных дней после подписания акта."
    )
    clean_en_esf = (
        "INVOICE INV-2026-0042 Date 2026-09-15 Due Date 2026-10-15. "
        "Supplier Example Systems Ltd. Payment terms net 30 days. "
        "ESF-210440900044-20251219-90882504 Subtotal 1000.00 USD Tax 120.00 USD Total 1120.00 USD."
    )

    assert is_garbled_ocr_text(garbled_contract) is True
    assert is_garbled_ocr_text(garbled_invoice) is True
    assert is_garbled_ocr_text(clean_ru_kk) is False
    assert is_garbled_ocr_text(clean_en_esf) is False
    assert is_garbled_ocr_text("short text") is False


def test_parse_pdf_re_ocrs_garbled_pages_without_blocking_ocr_off() -> None:
    pdf_bytes = _make_pdf_bytes(
        [
            "floronop Ha ona3anf,e yeryr 4enxeercqnx IE13/09",
            "I4cnolunreJrb npoBoAl'r npo$r,uanrnrecKr{e pa6oru",
            "4esaH$exqzoHrrbre pa6oru B coorBercrBr{H c HopMaTIIBHBIMII",
            "AoKyMerrraMil BbrnoJrHeHHr Pa6or r,r3 npotfunanurvecKr.rx",
            "acrpe6rrreJrbrrbrx pa6or o6reqa BbrnoJrHeHr4r 4esr,rr$errg,rfl",
        ]
    )

    parsed_no_ocr = parse_pdf(pdf_bytes, filename="garbled.pdf", ocr_engine=None)
    assert parsed_no_ocr.is_scanned_likely is False
    assert parsed_no_ocr.garbled_page_numbers == [1]
    assert parsed_no_ocr.pages[0].has_garbled_text is True

    fake_ocr = _FakeOcrEngine()
    parsed_with_ocr = parse_pdf(pdf_bytes, filename="garbled.pdf", ocr_engine=fake_ocr)
    assert fake_ocr.requested_pages == [1]
    assert parsed_with_ocr.ocr_applied is True
    assert parsed_with_ocr.garbled_page_numbers == []
    assert parsed_with_ocr.pages[0].has_garbled_text is False
    assert "13 сентября 2025" in parsed_with_ocr.text


def test_reconciler_ignores_kazakh_preamble_poa_date_override() -> None:
    p1_text = (
        "Қосымша келісім 1007462/2024/1-1\n"
        '"Интергаз Орталық Азия" АҚ, бұдан әрі Тапсырыс беруші деп аталатын, '
        "19.12.2023 ж, Бас сенімхат №120-068/23юр негізінде қызмет ететін "
        "директоры атынан осы қосымша келісімді жасасты."
    )
    p2_text = "№1 қосымша №1007462/2024/1-1 от 14.08.2024 жылғы келісім-шарт үшін."
    parsed = ParsedDocument(
        filename="supp.pdf",
        sha256="b" * 64,
        page_count=2,
        text=p1_text + "\n\n" + p2_text,
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text=p1_text,
                char_count=len(p1_text),
                is_scanned_likely=False,
            ),
            ParsedPage(
                page_number=2,
                text=p2_text,
                char_count=len(p2_text),
                is_scanned_likely=False,
            ),
        ],
    )
    extracted = ContractActExtraction(
        document_type="contract",
        document_number="1007462/2024/1-1",
        document_date=date(2024, 8, 14),
        currency="KZT",
        total_amount=Decimal("475000"),
        supplier=ExtractedParty(name="ИП MEKOC COMPANY"),
        buyer=ExtractedParty(name="АО Интергаз Орталық Азия"),
    )

    reconciled, notes, _, _ = reconcile_header_date_and_number(extracted, parsed)
    assert reconciled.document_date == date(2024, 8, 14)
    assert "document_date_from_p1_header" not in notes

    # Positive regression: genuine clean P1 header date still overrides noisy LLM date.
    clean_p1 = "Договор № 55/2026\n«15» мая 2026 г.\nТОО Поставщик и АО Заказчик."
    clean_parsed = ParsedDocument(
        filename="clean.pdf",
        sha256="c" * 64,
        page_count=1,
        text=clean_p1,
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text=clean_p1,
                char_count=len(clean_p1),
                is_scanned_likely=False,
            )
        ],
    )
    noisy_ext = extracted.model_copy(update={"document_date": date(2026, 5, 1)})
    fixed, fixed_notes, _, _ = reconcile_header_date_and_number(noisy_ext, clean_parsed)
    assert fixed.document_date == date(2026, 5, 15)
    assert "document_date_from_p1_header" in fixed_notes


def test_contract_extraction_normalizes_blank_template_placeholders() -> None:
    ext = ContractActExtraction.model_validate(
        {
            "document_type": "contract",
            "document_number": "__________",
            "document_date": "____-__-__",
            "effective_date": "",
            "expiration_date": "null",
            "currency": "-",
            "total_amount": "___",
            "unit_price": "n/a",
            "vat_amount": "",
            "supplier": {"name": "ТОО Урал Ойл"},
            "buyer": None,
        }
    )
    assert ext.document_number is None
    assert ext.document_date is None
    assert ext.effective_date is None
    assert ext.expiration_date is None
    assert ext.currency is None
    assert ext.total_amount is None
    assert ext.unit_price is None
    assert ext.vat_amount is None
    assert ext.buyer == ExtractedParty()


def test_math_tolerance_default_catches_tiyin_loss() -> None:
    settings = Settings(_env_file=None)
    assert settings.math_tolerance == Decimal("0.05")
    validator = InvoiceValidator(tolerance=settings.math_tolerance)

    def _build(total: Decimal) -> Invoice:
        return Invoice(
            invoice_number="634765473633",
            invoice_date=date(2026, 12, 14),
            currency="KZT",
            supplier=Party(name="PlayStation Store", bin_iin=None),
            buyer=Party(name="Бисалы А. А.", bin_iin=None),
            line_items=[
                LineItem(
                    description="Игры",
                    quantity=Decimal("1"),
                    unit_price=Decimal("24827.25"),
                    line_total=Decimal("24827.25"),
                )
            ],
            subtotal=Decimal("24827.25"),
            vat_mode="exempt",
            vat_amount=Decimal("0.00"),
            total_amount=total,
        )

    dropped_tiyin = validator.validate(_build(Decimal("24827.00")), content_sha256="d" * 64)
    assert any(d.code == "TOTAL_MISMATCH" for d in dropped_tiyin.discrepancies)

    tiny_rounding = validator.validate(_build(Decimal("24827.29")), content_sha256="e" * 64)
    assert not any(d.code == "TOTAL_MISMATCH" for d in tiny_rounding.discrepancies)
