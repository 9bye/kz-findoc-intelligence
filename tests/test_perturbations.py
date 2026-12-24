"""Synthetic perturbation tests verifying invariance and anti-overfitting properties."""

from datetime import date
from decimal import Decimal

import pytest

from invoice_intelligence.eval_ood import parse_manifest_date
from invoice_intelligence.evidence import build_contract_evidence
from invoice_intelligence.ocr import needs_quarter_turn, order_ocr_blocks
from invoice_intelligence.parser import OcrBlock, ParsedDocument, ParsedPage
from invoice_intelligence.reconciler import (
    normalize_date_homoglyphs,
    reconcile_contract_act,
    reconcile_contract_amounts,
)
from invoice_intelligence.router import classify_document
from invoice_intelligence.schemas import ContractActExtraction, ExtractedParty
from invoice_intelligence.validator import InvoiceValidator
from invoice_intelligence.windowing import select_page_window


def _doc(pages: list[str]) -> ParsedDocument:
    parsed_pages = [
        ParsedPage(page_number=i, text=t, char_count=len(t), is_scanned_likely=False)
        for i, t in enumerate(pages, start=1)
    ]
    return ParsedDocument(
        filename="synthetic.pdf",
        sha256="a" * 64,
        page_count=len(parsed_pages),
        text="\n\n".join(pages),
        is_scanned_likely=False,
        pages=parsed_pages,
    )


def _base_contract(**overrides) -> ContractActExtraction:
    defaults: dict = {
        "document_type": "contract",
        "document_number": "D-402/26",
        "document_date": date(2024, 2, 29),
        "currency": "KZT",
        "total_amount": Decimal("5000000.00"),
        "unit_price": None,
        "vat_mode": "unknown",
        "vat_amount": None,
        "supplier": ExtractedParty(name="TOO Test Supplier"),
        "buyer": ExtractedParty(name="TOO Test Buyer"),
    }
    defaults.update(overrides)
    return ContractActExtraction(**defaults)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("29.02.2024", date(2024, 2, 29)),
        ("«14» қаңтар 2025", date(2025, 1, 14)),
        ("«05» ақпан 2025", date(2025, 2, 5)),
        ("«21» наурыз 2025", date(2025, 3, 21)),
        ("«10» желтоқсан 2025", date(2025, 12, 10)),
        ("14 février 2025", date(2025, 2, 14)),
        ("03 décembre 2025", date(2025, 12, 3)),
        ("12 maart 2025", date(2025, 3, 12)),
        ("09 mei 2025", date(2025, 5, 9)),
    ],
)
def test_multilingual_month_parsing_ru_kz_fr_nl(raw: str, expected: date) -> None:
    assert parse_manifest_date(raw) == expected


@pytest.mark.parametrize("doc_id", ["D-402/26", "LOT-19-A", "OGL-007", "KEG-01/KZ", "BG-2026"])
def test_alphanumeric_contract_numbers_never_corrupted_by_homoglyph_rewrite(doc_id: str) -> None:
    parsed = _doc(
        [
            f"Договор поставки № {doc_id}\nот 29.02.2024\n"
            "Общая сумма договора 5 000 000 тенге."
        ]
    )
    ext = _base_contract(document_number=doc_id, document_date=date(2024, 2, 29))
    out, _ = reconcile_contract_act(ext, parsed)
    assert out.document_number == doc_id


def test_date_homoglyph_fix_only_inside_quoted_date() -> None:
    assert normalize_date_homoglyphs("«О2» августа 2022 года") == "«02» августа 2022 года"
    # Genuine letter O inside document ID MUST NOT be rewritten.
    assert normalize_date_homoglyphs("Договор № OGL-007") == "Договор № OGL-007"


def test_unit_price_vs_total_amount_generalization_ru_kz_en() -> None:
    # Case 1: Unit price only with open-ended quantity -> demote total_amount to None.
    p_open = _doc(
        [
            "Договор поставки № X-1 от 10.03.2025. Стоимость договора составляет "
            "9 000 000 тенге за единицу Товара.",
            "Спецификация. Количество: согласно приложению №2. Цена за ед.: 9 000 000 тенге.",
        ]
    )
    out1, notes1, demoted1 = reconcile_contract_amounts(
        _base_contract(document_number="X-1", total_amount=Decimal("9000000.00")), p_open
    )
    assert demoted1 is True
    assert "unit_price_only_demoted" in notes1
    assert out1.total_amount is None
    assert out1.unit_price == Decimal("9000000.00")

    # Case 2: KZ per-unit only -> demote total_amount to None.
    p_kz_open = _doc(
        [
            "Келісімшарт № K-10 от 10.03.2025. Бірлік бағасы 4 500 000 теңге. "
            "Саны: қосымшаға сәйкес.",
        ]
    )
    out2, _, demoted2 = reconcile_contract_amounts(
        _base_contract(document_number="K-10", total_amount=Decimal("4500000.00")), p_kz_open
    )
    assert demoted2 is True
    assert out2.total_amount is None
    assert out2.unit_price == Decimal("4500000.00")

    # Case 3: qty == 1 with explicit unit_price == total_amount -> MUST preserve total_amount!
    p_qty_one = _doc(
        [
            "Договор № Q-1 от 10.03.2025. Цена за единицу 3 000 000 тенге. "
            "Количество: 1 шт. Итого к оплате: 3 000 000 тенге.",
        ]
    )
    out3, _, demoted3 = reconcile_contract_amounts(
        _base_contract(document_number="Q-1", total_amount=Decimal("3000000.00")), p_qty_one
    )
    assert demoted3 is False
    assert out3.total_amount == Decimal("3000000.00")

    # Case 4: Both unit price AND separate aggregate total -> preserve both!
    p_both = _doc(
        [
            "Договор № B-1 от 10.03.2025. Цена за единицу 250 000 тенге. "
            "Общая сумма договора составляет 2 500 000 тенге.",
        ]
    )
    out4, _, demoted4 = reconcile_contract_amounts(
        _base_contract(
            document_number="B-1",
            unit_price=Decimal("250000.00"),
            total_amount=Decimal("2500000.00"),
        ),
        p_both,
    )
    assert demoted4 is False
    assert out4.total_amount == Decimal("2500000.00")
    assert out4.unit_price == Decimal("250000.00")


def test_preamble_distractor_date_rejected_when_header_missing() -> None:
    parsed = _doc(
        [
            "ДОГОВОР № 55-A\n"
            "г. Алматы\n"
            "ТОО Альфа и ТОО Бета, действующие на основании протокола № 3 от 14 апреля 2024 года "
            "и письма от 02.05.2024, заключили договор.\n"
            "Общая сумма договора 1 200 000 тенге.",
        ]
    )
    ext = _base_contract(
        document_number="55-A",
        document_date=date(2024, 4, 14),  # LLM falsely grabbed protocol date!
        total_amount=Decimal("1200000.00"),
    )
    out, meta = reconcile_contract_act(ext, parsed)
    assert out.document_date is None
    assert "document_date_distractor_rejected" in meta.notes


def test_header_shift_and_annex_renumbering_invariance() -> None:
    # Annex 1 is a BLANK fill-in form; Annex 2 is a FILLED specification with totals!
    boilerplate = "Общие условия и ответственность сторон. " * 90
    pages = [
        "Логотип компании\n" * 6
        + "Келісімшарт № KZ-99\n"
        + "12.06.2025\n"
        + ("Шарттың талаптары " * 120),
        boilerplate,
        "Приложение №1\nФорма\nАкт приема-передачи товара\nот _____ № _____ ФИО _________",
        "Приложение №2\nСПЕЦИФИКАЦИЯ\nИтого: 7 800 000 тенге\n" + ("Позиция " * 80),
    ]
    doc = _doc(pages)
    assert classify_document(doc).document_type == "contract"

    win = select_page_window(doc, document_type="contract", max_chars=5000)
    assert win.was_truncated is True
    assert 4 in win.selected_pages  # Filled Annex 2 MUST be preserved!
    assert 3 not in win.selected_pages  # Blank Annex 1 MUST be skipped!


def test_quarter_turn_detection_and_column_ordering() -> None:
    # 8 tall narrow boxes -> rotated 90°/270° page must trigger quarter turn.
    vertical_boxes = [
        [[x, 100], [x + 18, 100], [x + 18, 420], [x, 420]] for x in range(50, 290, 30)
    ]
    assert needs_quarter_turn(vertical_boxes) is True

    # 8 wide horizontal boxes -> upright page must NOT trigger rotation.
    horiz_boxes = [
        [[100, y], [520, y], [520, y + 20], [100, y + 20]] for y in range(50, 290, 30)
    ]
    assert needs_quarter_turn(horiz_boxes) is False

    # 2-column requisites block: left column read completely before right column.
    def _blk(txt: str, x1: float, y1: float, x2: float, y2: float, ln: int) -> OcrBlock:
        return OcrBlock(
            text=txt,
            bbox=(x1, y1, x2, y2),
            confidence=0.97,
            page_number=1,
            line_number=ln,
            reading_order=ln - 1,
        )

    blocks = [
        _blk("Поставщик", 50, 500, 300, 520, 1),
        _blk("Покупатель", 600, 500, 850, 520, 2),
        _blk("БИН 111111111111", 50, 530, 300, 550, 3),
        _blk("БИН 222222222222", 600, 530, 850, 550, 4),
        _blk("ИИК KZ00LEFT", 50, 560, 300, 580, 5),
        _blk("ИИК KZ00RIGHT", 600, 560, 850, 580, 6),
    ]
    ordered = order_ocr_blocks(blocks, page_width=1000)
    assert [b.text for b in ordered] == [
        "Поставщик",
        "БИН 111111111111",
        "ИИК KZ00LEFT",
        "Покупатель",
        "БИН 222222222222",
        "ИИК KZ00RIGHT",
    ]


def test_evidence_masks_citizen_pii_in_source_text() -> None:
    parsed = _doc(
        [
            "Договор № P-1 от 15.04.2025. Общая сумма 800 000 тенге "
            "получатель ИИН 900101300123 тел +7 701 555 44 33 email user@example.kz."
        ]
    )
    ext = _base_contract(
        document_number="P-1",
        document_date=date(2025, 4, 15),
        total_amount=Decimal("800000.00"),
    )
    val = InvoiceValidator().validate_contract_act(ext)
    evidence, _ = build_contract_evidence(ext, parsed, val)
    snip = evidence["total_amount"].source_text or ""
    assert "900101300123" not in snip
    assert "+7 701 555 44 33" not in snip
    assert "user@example.kz" not in snip
    assert "[KZ_BIN_IIN_1]" in snip


def test_roi_preprocess_preserves_image_shape_when_cv2_available() -> None:
    pytest.importorskip("cv2")
    import numpy as np

    from invoice_intelligence.roi_ocr import preprocess_roi_image

    img = np.full((240, 800, 3), 245, dtype=np.uint8)
    img[80:110, 120:650] = 30
    out = preprocess_roi_image(img)
    assert out.shape == img.shape
    assert out.dtype == np.uint8
