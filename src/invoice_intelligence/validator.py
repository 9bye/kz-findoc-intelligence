"""Deterministic financial and Kazakhstan compliance validation engine."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel

from invoice_intelligence.kz_rules import validate_kz_bin_iin, validate_kz_iban
from invoice_intelligence.schemas import Invoice

_TWO_PLACES = Decimal("0.01")


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


class Discrepancy(BaseModel):
    """Single validation failure or warning discovered in an invoice."""

    code: str
    severity: Literal["error", "warning"]
    field: str
    message: str
    expected: str | None = None
    actual: str | None = None


class DiscrepancyReport(BaseModel):
    """Structured validation outcome for an invoice document."""

    invoice_number: str
    content_sha256: str | None = None
    is_valid: bool
    discrepancies: list[Discrepancy]

    def to_human_readable(self) -> str:
        """Render the discrepancy report as concise plain text."""
        status = "VALID" if self.is_valid else "INVALID"
        header = f"Invoice {self.invoice_number}: {status} ({len(self.discrepancies)} issues)"
        if not self.discrepancies:
            return header
        lines = [header]
        for item in self.discrepancies:
            detail = f"- [{item.severity.upper()}] {item.code} ({item.field}): {item.message}"
            if item.expected is not None and item.actual is not None:
                detail += f" [expected={item.expected}, actual={item.actual}]"
            lines.append(detail)
        return "\n".join(lines)


class InvoiceValidator:
    """Validate arithmetic, 12% KZ VAT, dates, BIN/IBAN checksums, and duplicates."""

    def __init__(
        self,
        vat_rate: Decimal = Decimal("0.12"),
        tolerance: Decimal = Decimal("1.00"),
    ) -> None:
        self.vat_rate = vat_rate
        self.tolerance = tolerance

    def validate(
        self,
        invoice: Invoice,
        content_sha256: str | None = None,
        seen_hashes: set[str] | None = None,
    ) -> DiscrepancyReport:
        """Run all deterministic rules against an invoice and return a DiscrepancyReport."""
        issues: list[Discrepancy] = []

        line_sum = Decimal("0.00")
        for idx, item in enumerate(invoice.line_items):
            expected_line = _q2(item.quantity * item.unit_price)
            actual_line = _q2(item.line_total)
            line_sum += actual_line
            if abs(expected_line - actual_line) > self.tolerance:
                issues.append(
                    Discrepancy(
                        code="LINE_ITEM_MATH",
                        severity="error",
                        field=f"line_items[{idx}].line_total",
                        message="Line total does not match quantity * unit_price",
                        expected=str(expected_line),
                        actual=str(actual_line),
                    )
                )

        if abs(_q2(line_sum) - _q2(invoice.subtotal)) > self.tolerance:
            issues.append(
                Discrepancy(
                    code="SUBTOTAL_MISMATCH",
                    severity="error",
                    field="subtotal",
                    message="Subtotal does not match sum of line_items",
                    expected=str(_q2(line_sum)),
                    actual=str(_q2(invoice.subtotal)),
                )
            )

        expected_vat = (
            _q2(invoice.subtotal * self.vat_rate)
            if invoice.vat_mode == "standard_12"
            else Decimal("0.00")
        )
        if abs(expected_vat - _q2(invoice.vat_amount)) > self.tolerance:
            issues.append(
                Discrepancy(
                    code="VAT_MISMATCH",
                    severity="error",
                    field="vat_amount",
                    message=f"VAT amount does not match mode '{invoice.vat_mode}'",
                    expected=str(expected_vat),
                    actual=str(_q2(invoice.vat_amount)),
                )
            )

        expected_total = _q2(invoice.subtotal + invoice.vat_amount)
        if abs(expected_total - _q2(invoice.total_amount)) > self.tolerance:
            issues.append(
                Discrepancy(
                    code="TOTAL_MISMATCH",
                    severity="error",
                    field="total_amount",
                    message="Total amount does not match subtotal + vat_amount",
                    expected=str(expected_total),
                    actual=str(_q2(invoice.total_amount)),
                )
            )

        if invoice.delivery_date and invoice.delivery_date > invoice.invoice_date:
            issues.append(
                Discrepancy(
                    code="DATE_ORDER_INVALID",
                    severity="error",
                    field="delivery_date",
                    message="Delivery date must not be later than invoice date",
                    expected=f"<= {invoice.invoice_date}",
                    actual=str(invoice.delivery_date),
                )
            )
        if invoice.due_date and invoice.due_date < invoice.invoice_date:
            issues.append(
                Discrepancy(
                    code="DATE_ORDER_INVALID",
                    severity="error",
                    field="due_date",
                    message="Due date must not be earlier than invoice date",
                    expected=f">= {invoice.invoice_date}",
                    actual=str(invoice.due_date),
                )
            )

        if not validate_kz_bin_iin(invoice.supplier.bin_iin):
            issues.append(
                Discrepancy(
                    code="INVALID_SUPPLIER_BIN",
                    severity="error",
                    field="supplier.bin_iin",
                    message="Supplier BIN/IIN failed KZ mod-11 check digit",
                    actual=invoice.supplier.bin_iin,
                )
            )
        if not validate_kz_bin_iin(invoice.buyer.bin_iin):
            issues.append(
                Discrepancy(
                    code="INVALID_BUYER_BIN",
                    severity="error",
                    field="buyer.bin_iin",
                    message="Buyer BIN/IIN failed KZ mod-11 check digit",
                    actual=invoice.buyer.bin_iin,
                )
            )
        if invoice.supplier.iban and not validate_kz_iban(invoice.supplier.iban):
            issues.append(
                Discrepancy(
                    code="INVALID_SUPPLIER_IBAN",
                    severity="error",
                    field="supplier.iban",
                    message="Supplier IBAN failed ISO 13616 mod-97 check",
                    actual=invoice.supplier.iban,
                )
            )
        if invoice.buyer.iban and not validate_kz_iban(invoice.buyer.iban):
            issues.append(
                Discrepancy(
                    code="INVALID_BUYER_IBAN",
                    severity="error",
                    field="buyer.iban",
                    message="Buyer IBAN failed ISO 13616 mod-97 check",
                    actual=invoice.buyer.iban,
                )
            )

        if content_sha256 and seen_hashes is not None and content_sha256 in seen_hashes:
            issues.append(
                Discrepancy(
                    code="DUPLICATE_DOCUMENT",
                    severity="warning",
                    field="content_sha256",
                    message="Duplicate document content hash already processed",
                    actual=content_sha256,
                )
            )

        is_valid = not any(d.severity == "error" for d in issues)
        return DiscrepancyReport(
            invoice_number=invoice.invoice_number,
            content_sha256=content_sha256,
            is_valid=is_valid,
            discrepancies=issues,
        )
