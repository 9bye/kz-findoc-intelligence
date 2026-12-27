"""Tests for KZ rules, Pydantic v2 domain schemas, and runtime settings."""

import random
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoice_intelligence.config import Settings
from invoice_intelligence.kz_rules import (
    compute_kz_bin_iin_check_digit,
    generate_valid_kz_bin_iin,
    generate_valid_kz_iban,
    validate_kz_bin_iin,
    validate_kz_iban,
)
from invoice_intelligence.schemas import ContractMeta, Invoice, LineItem, Party


def test_kz_bin_iin_generation_and_validation() -> None:
    rng = random.Random(7)
    for _ in range(25):
        bin_iin = generate_valid_kz_bin_iin(rng)
        assert len(bin_iin) == 12
        assert validate_kz_bin_iin(bin_iin) is True

        corrupted = f"{bin_iin[:-1]}{(int(bin_iin[-1]) + 1) % 10}"
        assert validate_kz_bin_iin(corrupted) is False


def test_kz_bin_iin_rejects_bad_inputs() -> None:
    assert compute_kz_bin_iin_check_digit("123") is None
    assert compute_kz_bin_iin_check_digit("abcdefghijk") is None
    assert validate_kz_bin_iin("12345") is False
    assert validate_kz_bin_iin("12345678901A") is False


def test_kz_iban_generation_and_validation() -> None:
    rng = random.Random(19)
    for _ in range(25):
        iban = generate_valid_kz_iban(rng)
        assert len(iban) == 20
        assert iban.startswith("KZ")
        assert validate_kz_iban(iban) is True

        # Lowercase with spaces should still validate
        spaced = f"{iban[:4]} {iban[4:8]} {iban[8:]}"
        assert validate_kz_iban(spaced.lower()) is True

        bad_digit = "1" if iban[2] != "1" else "2"
        corrupted = f"{iban[:2]}{bad_digit}{iban[3:]}"
        assert validate_kz_iban(corrupted) is False


def test_kz_iban_rejects_bad_format() -> None:
    assert validate_kz_iban("DE89370400440532013000") is False
    assert validate_kz_iban("KZ12") is False


def test_party_and_invoice_schema_contracts() -> None:
    rng = random.Random(1)
    supplier = Party(
        name="ТОО Алматы ФинТех",
        bin_iin=generate_valid_kz_bin_iin(rng),
        iban=generate_valid_kz_iban(rng),
    )
    buyer = Party(
        name="АО Клиент Банк",
        bin_iin=generate_valid_kz_bin_iin(rng),
    )
    item = LineItem(
        description="Разработка SQL-витрины",
        quantity=Decimal("2"),
        unit_price=Decimal("100000.00"),
        line_total=Decimal("200000.00"),
    )
    invoice = Invoice(
        invoice_number="ЭСФ-2026-0001",
        invoice_date=date(2026, 5, 10),
        due_date=date(2026, 5, 25),
        supplier=supplier,
        buyer=buyer,
        line_items=[item],
        subtotal=Decimal("200000.00"),
        vat_mode="standard_12",
        vat_amount=Decimal("24000.00"),
        total_amount=Decimal("224000.00"),
    )
    assert invoice.currency == "KZT"
    assert isinstance(invoice.total_amount, Decimal)

    contract = ContractMeta(
        contract_number="ДГ-2026-10",
        signed_date=date(2026, 5, 1),
        party_a=supplier,
        party_b=buyer,
        total_value=Decimal("500000.00"),
    )
    assert contract.governing_law == "Republic of Kazakhstan"


def test_party_supports_international_and_rejects_empty_name() -> None:
    eu_party = Party(name="Coolblue B.V.", bin_iin=None, iban="NL50INGB0683251309")
    assert eu_party.bin_iin is None
    assert eu_party.iban == "NL50INGB0683251309"

    with pytest.raises(ValidationError):
        Party(name="")


def test_settings_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "local"
    assert settings.ollama_model == "qwen3:4b-instruct-2507-q4_K_M"
    assert settings.ollama_num_ctx == 6144
    assert settings.openai_model == "gpt-4o-mini"
    assert settings.default_vat_rate == Decimal("0.12")

    custom = Settings(_env_file=None, ollama_num_ctx=4096)
    assert custom.ollama_num_ctx == 4096

    with pytest.raises(ValidationError):
        Settings(_env_file=None, ollama_num_ctx=1024)
