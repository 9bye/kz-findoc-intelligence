"""Tests for deterministic InvoiceValidator compliance and arithmetic checks."""

import random
from datetime import date
from decimal import Decimal

from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.schemas import Invoice, LineItem, Party
from invoice_intelligence.validator import InvoiceValidator


def _valid_invoice(**overrides) -> Invoice:
    rng = random.Random(101)
    base = {
        "invoice_number": "ЭСФ-2025-0100",
        "invoice_date": date(2025, 6, 15),
        "delivery_date": date(2025, 6, 14),
        "due_date": date(2025, 6, 30),
        "currency": "KZT",
        "supplier": Party(
            name="ТОО Поставщик",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        "buyer": Party(
            name="АО Покупатель",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        "line_items": [
            LineItem(
                description="Консультации по DWH",
                quantity=Decimal("2"),
                unit_price=Decimal("50000.00"),
                line_total=Decimal("100000.00"),
            )
        ],
        "subtotal": Decimal("100000.00"),
        "vat_mode": "standard_12",
        "vat_amount": Decimal("12000.00"),
        "total_amount": Decimal("112000.00"),
    }
    base.update(overrides)
    return Invoice(**base)


def test_valid_invoice_passes_all_rules() -> None:
    validator = InvoiceValidator()
    report = validator.validate(_valid_invoice())
    assert report.is_valid is True
    assert report.discrepancies == []
    assert "VALID" in report.to_human_readable()


def test_math_and_vat_rules() -> None:
    validator = InvoiceValidator()

    bad_line = _valid_invoice(
        line_items=[
            LineItem(
                description="Услуга",
                quantity=Decimal("2"),
                unit_price=Decimal("50000.00"),
                line_total=Decimal("90000.00"),
            )
        ]
    )
    codes = {d.code for d in validator.validate(bad_line).discrepancies}
    assert {"LINE_ITEM_MATH", "SUBTOTAL_MISMATCH"} <= codes

    bad_vat_zero = _valid_invoice(
        vat_mode="zero_0",
        vat_amount=Decimal("12000.00"),
        total_amount=Decimal("112000.00"),
    )
    assert "VAT_MISMATCH" in {d.code for d in validator.validate(bad_vat_zero).discrepancies}

    good_exempt = _valid_invoice(
        vat_mode="exempt",
        vat_amount=Decimal("0.00"),
        total_amount=Decimal("100000.00"),
    )
    assert validator.validate(good_exempt).is_valid is True

    bad_total = _valid_invoice(total_amount=Decimal("115000.00"))
    rep = validator.validate(bad_total)
    assert rep.is_valid is False
    assert [d.code for d in rep.discrepancies] == ["TOTAL_MISMATCH"]
    assert "INVALID" in rep.to_human_readable()
    assert "expected=112000.00" in rep.to_human_readable()


def test_date_order_rules() -> None:
    validator = InvoiceValidator()
    bad_dates = _valid_invoice(
        delivery_date=date(2025, 6, 20),
        due_date=date(2025, 6, 10),
    )
    report = validator.validate(bad_dates)
    assert report.is_valid is False
    assert [d.code for d in report.discrepancies] == [
        "DATE_ORDER_INVALID",
        "DATE_ORDER_INVALID",
    ]


def test_bin_iban_and_duplicate_rules() -> None:
    validator = InvoiceValidator()
    inv = _valid_invoice()
    bad_sup_bin = f"{inv.supplier.bin_iin[:-1]}{(int(inv.supplier.bin_iin[-1]) + 1) % 10}"
    bad_buy_bin = f"{inv.buyer.bin_iin[:-1]}{(int(inv.buyer.bin_iin[-1]) + 1) % 10}"
    bad_sup_iban = f"{inv.supplier.iban[:-1]}{'1' if inv.supplier.iban[-1] != '1' else '2'}"
    bad_buy_iban = f"{inv.buyer.iban[:-1]}{'1' if inv.buyer.iban[-1] != '1' else '2'}"

    corrupted = inv.model_copy(
        update={
            "supplier": inv.supplier.model_copy(
                update={"bin_iin": bad_sup_bin, "iban": bad_sup_iban}
            ),
            "buyer": inv.buyer.model_copy(update={"bin_iin": bad_buy_bin, "iban": bad_buy_iban}),
        }
    )
    report = validator.validate(
        corrupted,
        content_sha256="abc123",
        seen_hashes={"abc123"},
    )
    codes = {d.code for d in report.discrepancies}
    assert codes == {
        "INVALID_SUPPLIER_BIN",
        "INVALID_BUYER_BIN",
        "INVALID_SUPPLIER_IBAN",
        "INVALID_BUYER_IBAN",
        "DUPLICATE_DOCUMENT",
    }

    dup_only = validator.validate(inv, content_sha256="xyz", seen_hashes={"xyz"})
    # Duplicate is a warning, so invoice content itself remains structurally valid.
    assert dup_only.is_valid is True
    assert [d.code for d in dup_only.discrepancies] == ["DUPLICATE_DOCUMENT"]


def test_inclusive_kz_vat_12_and_16_modes() -> None:
    validator = InvoiceValidator()

    inc12 = _valid_invoice(
        line_items=[
            LineItem(
                description="Услуга с НДС 12%",
                quantity=Decimal("1"),
                unit_price=Decimal("112000.00"),
                line_total=Decimal("112000.00"),
            )
        ],
        subtotal=Decimal("112000.00"),
        vat_mode="included_12",
        vat_amount=Decimal("12000.00"),
        total_amount=Decimal("112000.00"),
    )
    assert validator.validate(inc12).is_valid is True

    inc16 = _valid_invoice(
        line_items=[
            LineItem(
                description="Консультационные услуги (НДС 16%)",
                quantity=Decimal("1"),
                unit_price=Decimal("149400.00"),
                line_total=Decimal("149400.00"),
            )
        ],
        subtotal=Decimal("149400.00"),
        vat_mode="included_16",
        vat_amount=Decimal("20606.90"),
        total_amount=Decimal("149400.00"),
    )
    assert validator.validate(inc16).is_valid is True

    bad_inc16 = inc16.model_copy(update={"vat_amount": Decimal("5000.00")})
    assert "VAT_MISMATCH" in {d.code for d in validator.validate(bad_inc16).discrepancies}


def test_international_invoice_skips_kz_bin_iban_and_supports_other_tax() -> None:
    validator = InvoiceValidator()
    eu_invoice = Invoice(
        invoice_number="993548900",
        invoice_date=date(2014, 4, 19),
        currency="EUR",
        supplier=Party(name="Coolblue B.V.", bin_iin=None, iban="NL50INGB0683251309"),
        buyer=Party(name="Pino Bluebird", bin_iin=None, iban=None),
        line_items=[
            LineItem(
                description="Apple iPad Air",
                quantity=Decimal("1"),
                unit_price=Decimal("593.36"),
                line_total=Decimal("593.36"),
            )
        ],
        subtotal=Decimal("593.36"),
        vat_mode="other_tax",
        vat_amount=Decimal("124.61"),
        total_amount=Decimal("717.97"),
    )
    report = validator.validate(eu_invoice)
    assert report.is_valid is True
    assert report.discrepancies == []

    # Missing BIN on a KZT invoice still raises INVALID_SUPPLIER_BIN.
    kz_missing_bin = _valid_invoice(
        supplier=Party(name="ТОО Без БИН", bin_iin=None, iban=None),
    )
    assert "INVALID_SUPPLIER_BIN" in {
        d.code for d in validator.validate(kz_missing_bin).discrepancies
    }


def test_kz_2026_vat_rates_16_10_5() -> None:
    validator = InvoiceValidator()

    std16 = _valid_invoice(
        invoice_date=date(2026, 6, 15),
        delivery_date=date(2026, 6, 14),
        due_date=date(2026, 6, 30),
        subtotal=Decimal("100000.00"),
        vat_mode="standard_16",
        vat_amount=Decimal("16000.00"),
        total_amount=Decimal("116000.00"),
    )
    assert validator.validate(std16).is_valid is True
    assert not any(
        d.code == "VAT_RATE_DATE_MISMATCH" for d in validator.validate(std16).discrepancies
    )
    bad_std16 = std16.model_copy(update={"vat_amount": Decimal("12000.00")})
    assert "VAT_MISMATCH" in {d.code for d in validator.validate(bad_std16).discrepancies}

    std10 = _valid_invoice(
        invoice_date=date(2026, 6, 15),
        delivery_date=date(2026, 6, 14),
        due_date=date(2026, 6, 30),
        subtotal=Decimal("100000.00"),
        vat_mode="standard_10",
        vat_amount=Decimal("10000.00"),
        total_amount=Decimal("110000.00"),
    )
    assert validator.validate(std10).is_valid is True

    inc10 = _valid_invoice(
        invoice_date=date(2026, 6, 15),
        delivery_date=date(2026, 6, 14),
        due_date=date(2026, 6, 30),
        line_items=[
            LineItem(
                description="Периодическое издание",
                quantity=Decimal("1"),
                unit_price=Decimal("110000.00"),
                line_total=Decimal("110000.00"),
            )
        ],
        subtotal=Decimal("110000.00"),
        vat_mode="included_10",
        vat_amount=Decimal("10000.00"),
        total_amount=Decimal("110000.00"),
    )
    assert validator.validate(inc10).is_valid is True

    std5 = _valid_invoice(
        invoice_date=date(2026, 6, 15),
        delivery_date=date(2026, 6, 14),
        due_date=date(2026, 6, 30),
        subtotal=Decimal("100000.00"),
        vat_mode="standard_5",
        vat_amount=Decimal("5000.00"),
        total_amount=Decimal("105000.00"),
    )
    assert validator.validate(std5).is_valid is True

    inc5 = _valid_invoice(
        invoice_date=date(2026, 6, 15),
        delivery_date=date(2026, 6, 14),
        due_date=date(2026, 6, 30),
        line_items=[
            LineItem(
                description="Лекарственное средство",
                quantity=Decimal("1"),
                unit_price=Decimal("105000.00"),
                line_total=Decimal("105000.00"),
            )
        ],
        subtotal=Decimal("105000.00"),
        vat_mode="included_5",
        vat_amount=Decimal("5000.00"),
        total_amount=Decimal("105000.00"),
    )
    assert validator.validate(inc5).is_valid is True
    bad_inc5 = inc5.model_copy(update={"vat_amount": Decimal("10000.00")})
    assert "VAT_MISMATCH" in {d.code for d in validator.validate(bad_inc5).discrepancies}
