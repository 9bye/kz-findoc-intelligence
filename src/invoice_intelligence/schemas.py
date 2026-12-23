"""Pydantic v2 domain contracts for Kazakhstan invoices and contracts."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Currency = Literal["KZT", "USD", "EUR", "RUB", "GBP", "INR", "CNY"]
VatMode = Literal[
    "standard_12",
    "included_12",
    "included_16",
    "zero_0",
    "exempt",
    "other_tax",
]


class Party(BaseModel):
    """Legal entity or individual entrepreneur participating in a transaction."""

    name: str = Field(min_length=1)
    bin_iin: str | None = None
    iban: str | None = None
    address: str | None = None


class LineItem(BaseModel):
    """Single goods or service line on an invoice."""

    description: str = Field(min_length=1)
    quantity: Decimal = Field(ge=0)
    unit_price: Decimal
    line_total: Decimal


class Invoice(BaseModel):
    """Structured representation of a Kazakhstan or international invoice."""

    invoice_number: str = Field(min_length=1)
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

    contract_number: str = Field(min_length=1)
    signed_date: date
    effective_date: date | None = None
    expiration_date: date | None = None
    party_a: Party
    party_b: Party
    total_value: Decimal | None = Field(default=None, gt=0)
    currency: Currency = "KZT"
    governing_law: str = "Republic of Kazakhstan"
