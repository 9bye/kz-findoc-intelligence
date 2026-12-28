"""Pydantic v2 domain contracts for Kazakhstan invoices and contracts."""

import re
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Currency = Literal["KZT", "USD", "EUR", "RUB", "GBP", "INR", "CNY"]
VatMode = Literal[
    "standard_16",
    "included_16",
    "standard_12",
    "included_12",
    "standard_10",
    "included_10",
    "standard_5",
    "included_5",
    "zero_0",
    "exempt",
    "other_tax",
]


class Party(BaseModel):
    """Legal entity or individual entrepreneur participating in a transaction."""

    name: str = Field(min_length=1, max_length=512)
    bin_iin: str | None = Field(default=None, max_length=64)
    iban: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=1000)


class LineItem(BaseModel):
    """Single goods or service line on an invoice."""

    description: str = Field(min_length=1, max_length=2000)
    quantity: Decimal = Field(ge=0)
    unit_price: Decimal
    line_total: Decimal


class Invoice(BaseModel):
    """Structured representation of a Kazakhstan or international invoice."""

    invoice_number: str = Field(min_length=1, max_length=128)
    invoice_date: date
    delivery_date: date | None = None
    due_date: date | None = None
    currency: Currency = "KZT"
    supplier: Party
    buyer: Party
    line_items: list[LineItem] = Field(min_length=1)
    subtotal: Decimal = Field(ge=0)
    vat_mode: VatMode = "standard_12"
    vat_amount: Decimal = Field(ge=0)
    total_amount: Decimal = Field(ge=0)


class ContractMeta(BaseModel):
    """Metadata extracted from a commercial contract."""

    contract_number: str = Field(min_length=1, max_length=128)
    signed_date: date
    effective_date: date | None = None
    expiration_date: date | None = None
    party_a: Party
    party_b: Party
    total_value: Decimal | None = Field(default=None, gt=0)
    currency: Currency = "KZT"
    governing_law: str = "Republic of Kazakhstan"


class ExtractedParty(BaseModel):
    """Nullable party extraction contract so LLMs return null instead of guessing."""

    name: str | None = Field(default=None, max_length=512)
    bin_iin: str | None = Field(default=None, max_length=64)
    iban: str | None = Field(default=None, max_length=64)


class ContractActExtraction(BaseModel):
    """Nullable extraction schema for contracts and free-form acts.

    Decoupled from business validation: missing or unreadable fields remain ``None``
    rather than forcing the LLM to hallucinate placeholders or per-unit prices.
    """

    document_type: Literal["contract", "act"]
    document_number: str | None = Field(default=None, max_length=128)
    document_date: date | None = None
    currency: Currency | None = None
    total_amount: Decimal | None = Field(default=None, ge=0)
    unit_price: Decimal | None = Field(default=None, ge=0)
    vat_mode: VatMode | Literal["unknown"] = "unknown"
    vat_amount: Decimal | None = Field(default=None, ge=0)
    supplier: ExtractedParty = Field(default_factory=ExtractedParty)
    buyer: ExtractedParty = Field(default_factory=ExtractedParty)
    effective_date: date | None = None
    expiration_date: date | None = None

    @field_validator("document_number", mode="before")
    @classmethod
    def _normalize_blank_number(cls, v: Any) -> Any:
        if isinstance(v, str):
            stripped = v.strip()
            if (
                not stripped
                or re.fullmatch(r"[\s_\-—–.№#]+", stripped)
                or stripped.lower() in {"null", "none", "n/a", "нет", "жоқ"}
            ):
                return None
            return stripped
        return v

    @field_validator("document_date", "effective_date", "expiration_date", mode="before")
    @classmethod
    def _normalize_nullable_date(cls, v: Any) -> Any:
        if isinstance(v, str):
            stripped = v.strip()
            if not stripped or "_" in stripped or stripped.lower() in {"null", "none", "n/a"}:
                return None
            try:
                return date.fromisoformat(stripped)
            except ValueError:
                return None
        return v

    @field_validator("total_amount", "unit_price", "vat_amount", mode="before")
    @classmethod
    def _normalize_nullable_decimal(cls, v: Any) -> Any:
        if isinstance(v, str):
            stripped = v.strip()
            if (
                not stripped
                or re.fullmatch(r"[\s_\-—–]+", stripped)
                or stripped.lower() in {"null", "none", "n/a"}
            ):
                return None
            return stripped
        return v

    @field_validator("currency", mode="before")
    @classmethod
    def _normalize_nullable_currency(cls, v: Any) -> Any:
        if isinstance(v, str):
            stripped = v.strip()
            if not stripped or stripped.lower() in {"null", "none", "n/a", "-"}:
                return None
            return stripped
        return v

    @field_validator("supplier", "buyer", mode="before")
    @classmethod
    def _normalize_nullable_party(cls, v: Any) -> Any:
        if v is None:
            return ExtractedParty()
        return v
