"""Deterministic financial and Kazakhstan compliance validation engine."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel

from invoice_intelligence.kz_rules import validate_kz_bin_iin, validate_kz_iban
from invoice_intelligence.schemas import ContractActExtraction, Invoice

_TWO_PLACES = Decimal("0.01")
_KZ_TAX_REFORM_2026 = date(2026, 1, 1)
_KZ_TAX_MED_2027 = date(2027, 1, 1)
_NEW_2026_VAT_MODES = frozenset(
    {
        "standard_16",
        "included_16",
        "standard_10",
        "included_10",
        "standard_5",
        "included_5",
    }
)
_LEGACY_12_VAT_MODES = frozenset({"standard_12", "included_12"})
_REDUCED_5_VAT_MODES = frozenset({"standard_5", "included_5"})


def _check_vat_rate_for_date(
    vat_mode: str | None,
    doc_date: date | None,
    currency: str | None,
) -> "Discrepancy | None":
    """Emit a warning when a KZT document's VAT rate conflicts with KZ Tax Code dates."""
    if not vat_mode or doc_date is None:
        return None
    if currency is not None and currency != "KZT":
        return None
    if doc_date < _KZ_TAX_REFORM_2026 and vat_mode in _NEW_2026_VAT_MODES:
        return Discrepancy(
            code="VAT_RATE_DATE_MISMATCH",
            severity="warning",
            field="vat_mode",
            message=(
                f"VAT mode '{vat_mode}' took effect on 2026-01-01, "
                f"after document date {doc_date}"
            ),
            expected="standard_12 / included_12 / zero_0 / exempt",
            actual=vat_mode,
        )
    if doc_date >= _KZ_TAX_REFORM_2026 and vat_mode in _LEGACY_12_VAT_MODES:
        return Discrepancy(
            code="VAT_RATE_DATE_MISMATCH",
            severity="warning",
            field="vat_mode",
            message=(
                f"Legacy VAT mode '{vat_mode}' used on or after 2026-01-01 ({doc_date}); "
                "verify transitional turnover date"
            ),
            expected="standard_16 / included_16 (or reduced 5% / 10%)",
            actual=vat_mode,
        )
    if doc_date >= _KZ_TAX_MED_2027 and vat_mode in _REDUCED_5_VAT_MODES:
        return Discrepancy(
            code="VAT_RATE_DATE_MISMATCH",
            severity="warning",
            field="vat_mode",
            message=(
                f"Reduced VAT mode '{vat_mode}' applies to listed medicines/medical in 2026; "
                f"verify 10% rate for {doc_date}"
            ),
            expected="standard_10 / included_10",
            actual=vat_mode,
        )
    return None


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

        is_inclusive_vat = invoice.vat_mode in (
            "included_16",
            "included_12",
            "included_10",
            "included_5",
        )
        if is_inclusive_vat:
            subtotal_matches = (
                abs(_q2(line_sum) - _q2(invoice.subtotal)) <= self.tolerance
                or abs(_q2(line_sum) - _q2(invoice.total_amount)) <= self.tolerance
            )
        else:
            subtotal_matches = abs(_q2(line_sum) - _q2(invoice.subtotal)) <= self.tolerance

        if not subtotal_matches:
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

        if invoice.vat_mode == "standard_16":
            expected_vat: Decimal | None = _q2(invoice.subtotal * Decimal("0.16"))
        elif invoice.vat_mode == "included_16":
            expected_vat = _q2(invoice.total_amount * Decimal("16") / Decimal("116"))
        elif invoice.vat_mode == "standard_12":
            expected_vat = _q2(invoice.subtotal * self.vat_rate)
        elif invoice.vat_mode == "included_12":
            expected_vat = _q2(invoice.total_amount * Decimal("12") / Decimal("112"))
        elif invoice.vat_mode == "standard_10":
            expected_vat = _q2(invoice.subtotal * Decimal("0.10"))
        elif invoice.vat_mode == "included_10":
            expected_vat = _q2(invoice.total_amount * Decimal("10") / Decimal("110"))
        elif invoice.vat_mode == "standard_5":
            expected_vat = _q2(invoice.subtotal * Decimal("0.05"))
        elif invoice.vat_mode == "included_5":
            expected_vat = _q2(invoice.total_amount * Decimal("5") / Decimal("105"))
        elif invoice.vat_mode in ("zero_0", "exempt"):
            expected_vat = Decimal("0.00")
        else:
            expected_vat = None

        if (
            expected_vat is not None
            and abs(expected_vat - _q2(invoice.vat_amount)) > self.tolerance
        ):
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

        if is_inclusive_vat or invoice.vat_mode == "other_tax":
            additive_total = _q2(invoice.subtotal + invoice.vat_amount)
            gross_total = _q2(invoice.subtotal)
            actual_total = _q2(invoice.total_amount)
            total_matches = (
                abs(additive_total - actual_total) <= self.tolerance
                or abs(gross_total - actual_total) <= self.tolerance
            )
            if not total_matches:
                issues.append(
                    Discrepancy(
                        code="TOTAL_MISMATCH",
                        severity="error",
                        field="total_amount",
                        message="Total amount does not match subtotal or subtotal + vat_amount",
                        expected=str(gross_total if is_inclusive_vat else additive_total),
                        actual=str(actual_total),
                    )
                )
        else:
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

        is_kz_doc = invoice.currency == "KZT"
        sup_bin = invoice.supplier.bin_iin
        if is_kz_doc or (sup_bin is not None and sup_bin.isdigit() and len(sup_bin) == 12):
            if not sup_bin or not validate_kz_bin_iin(sup_bin):
                issues.append(
                    Discrepancy(
                        code="INVALID_SUPPLIER_BIN",
                        severity="error",
                        field="supplier.bin_iin",
                        message="Supplier BIN/IIN is missing or failed KZ mod-11 check digit",
                        actual=sup_bin,
                    )
                )
        buy_bin = invoice.buyer.bin_iin
        if is_kz_doc or (buy_bin is not None and buy_bin.isdigit() and len(buy_bin) == 12):
            if not buy_bin or not validate_kz_bin_iin(buy_bin):
                issues.append(
                    Discrepancy(
                        code="INVALID_BUYER_BIN",
                        severity="error",
                        field="buyer.bin_iin",
                        message="Buyer BIN/IIN is missing or failed KZ mod-11 check digit",
                        actual=buy_bin,
                    )
                )

        sup_iban = invoice.supplier.iban
        if sup_iban and (is_kz_doc or sup_iban.strip().upper().startswith("KZ")):
            if not validate_kz_iban(sup_iban):
                issues.append(
                    Discrepancy(
                        code="INVALID_SUPPLIER_IBAN",
                        severity="error",
                        field="supplier.iban",
                        message="Supplier IBAN failed ISO 13616 mod-97 check",
                        actual=sup_iban,
                    )
                )
        buy_iban = invoice.buyer.iban
        if buy_iban and (is_kz_doc or buy_iban.strip().upper().startswith("KZ")):
            if not validate_kz_iban(buy_iban):
                issues.append(
                    Discrepancy(
                        code="INVALID_BUYER_IBAN",
                        severity="error",
                        field="buyer.iban",
                        message="Buyer IBAN failed ISO 13616 mod-97 check",
                        actual=buy_iban,
                    )
                )

        vat_date_warning = _check_vat_rate_for_date(
            invoice.vat_mode,
            invoice.delivery_date or invoice.invoice_date,
            invoice.currency,
        )
        if vat_date_warning is not None:
            issues.append(vat_date_warning)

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

    def validate_contract_act(
        self,
        doc: ContractActExtraction,
        content_sha256: str | None = None,
        seen_hashes: set[str] | None = None,
    ) -> DiscrepancyReport:
        """Apply business and compliance checks to a nullable ContractActExtraction."""
        issues: list[Discrepancy] = []

        if doc.document_number is None:
            issues.append(
                Discrepancy(
                    code="MISSING_DOCUMENT_NUMBER",
                    severity="warning",
                    field="document_number",
                    message="Document number is missing or unreadable",
                )
            )
        if doc.document_date is None:
            issues.append(
                Discrepancy(
                    code="MISSING_DOCUMENT_DATE",
                    severity="warning",
                    field="document_date",
                    message="Document date is missing or unreadable",
                )
            )
        if doc.total_amount is None:
            issues.append(
                Discrepancy(
                    code="MISSING_TOTAL_AMOUNT",
                    severity="warning",
                    field="total_amount",
                    message="Overall total amount is absent (e.g. unit-price-only agreement)",
                )
            )

        if doc.expiration_date and doc.document_date and doc.expiration_date < doc.document_date:
            issues.append(
                Discrepancy(
                    code="DATE_ORDER_INVALID",
                    severity="error",
                    field="expiration_date",
                    message="Expiration date must not be earlier than document date",
                    expected=f">= {doc.document_date}",
                    actual=str(doc.expiration_date),
                )
            )
        if doc.expiration_date and doc.effective_date and doc.expiration_date < doc.effective_date:
            issues.append(
                Discrepancy(
                    code="DATE_ORDER_INVALID",
                    severity="error",
                    field="expiration_date",
                    message="Expiration date must not be earlier than effective date",
                    expected=f">= {doc.effective_date}",
                    actual=str(doc.expiration_date),
                )
            )

        is_kz_doc = doc.currency == "KZT"
        sup_bin = doc.supplier.bin_iin
        if sup_bin is not None and (is_kz_doc or (sup_bin.isdigit() and len(sup_bin) == 12)):
            if not validate_kz_bin_iin(sup_bin):
                issues.append(
                    Discrepancy(
                        code="INVALID_SUPPLIER_BIN",
                        severity="error",
                        field="supplier.bin_iin",
                        message="Supplier BIN/IIN failed KZ mod-11 check digit",
                        actual=sup_bin,
                    )
                )
        buy_bin = doc.buyer.bin_iin
        if buy_bin is not None and (is_kz_doc or (buy_bin.isdigit() and len(buy_bin) == 12)):
            if not validate_kz_bin_iin(buy_bin):
                issues.append(
                    Discrepancy(
                        code="INVALID_BUYER_BIN",
                        severity="error",
                        field="buyer.bin_iin",
                        message="Buyer BIN/IIN failed KZ mod-11 check digit",
                        actual=buy_bin,
                    )
                )

        sup_iban = doc.supplier.iban
        if sup_iban and (is_kz_doc or sup_iban.strip().upper().startswith("KZ")):
            if not validate_kz_iban(sup_iban):
                issues.append(
                    Discrepancy(
                        code="INVALID_SUPPLIER_IBAN",
                        severity="error",
                        field="supplier.iban",
                        message="Supplier IBAN failed ISO 13616 mod-97 check",
                        actual=sup_iban,
                    )
                )
        buy_iban = doc.buyer.iban
        if buy_iban and (is_kz_doc or buy_iban.strip().upper().startswith("KZ")):
            if not validate_kz_iban(buy_iban):
                issues.append(
                    Discrepancy(
                        code="INVALID_BUYER_IBAN",
                        severity="error",
                        field="buyer.iban",
                        message="Buyer IBAN failed ISO 13616 mod-97 check",
                        actual=buy_iban,
                    )
                )

        vat_date_warning = _check_vat_rate_for_date(
            doc.vat_mode,
            doc.document_date,
            doc.currency,
        )
        if vat_date_warning is not None:
            issues.append(vat_date_warning)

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
            invoice_number=doc.document_number or "UNNUMBERED",
            content_sha256=content_sha256,
            is_valid=is_valid,
            discrepancies=issues,
        )
