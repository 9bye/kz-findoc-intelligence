"""Excel (.xlsx) and CSV export builders for audited KZ FinDoc records."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from io import BytesIO, StringIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from invoice_intelligence.db.models import DocumentRecord

DOC_EXPORT_COLUMNS: tuple[str, ...] = (
    "document_id",
    "filename",
    "document_type",
    "status",
    "review_status",
    "human_review_decision",
    "reviewed_by",
    "invoice_number",
    "invoice_date",
    "delivery_date",
    "due_date",
    "supplier_name",
    "supplier_bin_iin",
    "supplier_iban",
    "buyer_name",
    "buyer_bin_iin",
    "currency",
    "subtotal",
    "vat_mode",
    "vat_amount",
    "total_amount",
    "effective_total_amount",
    "is_valid",
    "discrepancy_count",
    "review_notes",
    "created_at",
)

LINE_ITEM_COLUMNS: tuple[str, ...] = (
    "document_id",
    "filename",
    "invoice_number",
    "supplier_name",
    "description",
    "quantity",
    "unit_price",
    "line_total",
    "currency",
)

_MONEY_COLUMNS = {"subtotal", "vat_amount", "total_amount", "effective_total_amount"}
_ITEM_NUMERIC_COLUMNS = {"quantity", "unit_price", "line_total"}
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return "'" + text
    return text


def _safe_xlsx_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return "'" + text
    return text


def _parse_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def filter_approved_records(records: Sequence[DocumentRecord]) -> list[DocumentRecord]:
    """Return documents approved/edited by a reviewer or auto-accepted without rejection."""
    out: list[DocumentRecord] = []
    for rec in records:
        if rec.human_review_decision in ("approved", "edited"):
            out.append(rec)
        elif (
            rec.status == "processed"
            and rec.review_status == "auto_accepted"
            and rec.human_review_decision != "rejected"
        ):
            out.append(rec)
    return out


def _record_to_row(rec: DocumentRecord) -> dict[str, Any]:
    extracted = rec.extracted_invoice_json if isinstance(rec.extracted_invoice_json, dict) else {}
    supplier = extracted.get("supplier") if isinstance(extracted.get("supplier"), dict) else {}
    buyer = extracted.get("buyer") if isinstance(extracted.get("buyer"), dict) else {}
    overrides = rec.human_overrides_json if isinstance(rec.human_overrides_json, dict) else {}
    effective_total = overrides.get("total_amount") or rec.total_amount or extracted.get(
        "total_amount"
    )
    return {
        "document_id": rec.id,
        "filename": rec.filename,
        "document_type": rec.document_type,
        "status": rec.status,
        "review_status": rec.review_status,
        "human_review_decision": rec.human_review_decision,
        "reviewed_by": rec.reviewed_by,
        "invoice_number": rec.invoice_number or extracted.get("invoice_number"),
        "invoice_date": rec.invoice_date or extracted.get("invoice_date"),
        "delivery_date": extracted.get("delivery_date"),
        "due_date": extracted.get("due_date"),
        "supplier_name": rec.supplier_name or supplier.get("name"),
        "supplier_bin_iin": supplier.get("bin_iin"),
        "supplier_iban": supplier.get("iban"),
        "buyer_name": buyer.get("name"),
        "buyer_bin_iin": buyer.get("bin_iin"),
        "currency": rec.currency or extracted.get("currency"),
        "subtotal": extracted.get("subtotal"),
        "vat_mode": extracted.get("vat_mode"),
        "vat_amount": extracted.get("vat_amount"),
        "total_amount": rec.total_amount or extracted.get("total_amount"),
        "effective_total_amount": effective_total,
        "is_valid": rec.validation.is_valid if rec.validation is not None else None,
        "discrepancy_count": (
            rec.validation.discrepancy_count if rec.validation is not None else None
        ),
        "review_notes": rec.review_notes,
        "created_at": rec.created_at.isoformat() if rec.created_at is not None else None,
    }


def _extract_line_item_rows(records: Sequence[DocumentRecord]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rec in records:
        extracted = (
            rec.extracted_invoice_json if isinstance(rec.extracted_invoice_json, dict) else {}
        )
        items = extracted.get("line_items")
        if not isinstance(items, list):
            continue
        supplier = extracted.get("supplier") if isinstance(extracted.get("supplier"), dict) else {}
        inv_num = rec.invoice_number or extracted.get("invoice_number")
        currency = rec.currency or extracted.get("currency")
        sup_name = rec.supplier_name or supplier.get("name")
        for item in items:
            if not isinstance(item, dict):
                continue
            rows.append(
                {
                    "document_id": rec.id,
                    "filename": rec.filename,
                    "invoice_number": inv_num,
                    "supplier_name": sup_name,
                    "description": item.get("description"),
                    "quantity": item.get("quantity"),
                    "unit_price": item.get("unit_price"),
                    "line_total": item.get("line_total"),
                    "currency": currency,
                }
            )
    return rows


def build_documents_csv(records: Sequence[DocumentRecord]) -> bytes:
    """Serialize documents to UTF-8 BOM CSV with spreadsheet formula-injection protection."""
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(DOC_EXPORT_COLUMNS)
    for rec in records:
        row = _record_to_row(rec)
        out_row: list[str] = []
        for col in DOC_EXPORT_COLUMNS:
            val = row.get(col)
            if col in _MONEY_COLUMNS or col == "discrepancy_count":
                out_row.append("" if val is None else str(val))
            else:
                out_row.append(_safe_csv_text(val))
        writer.writerow(out_row)
    return buf.getvalue().encode("utf-8-sig")


def _style_header_and_widths(ws: Any, headers: Sequence[str], num_rows: int) -> None:
    header_fill = PatternFill(start_color="0EA5E9", end_color="0EA5E9", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    header_align = Alignment(horizontal="left", vertical="center")

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align

        max_len = len(headers[col_idx - 1])
        for row_idx in range(2, min(num_rows + 2, 202)):
            raw = ws.cell(row=row_idx, column=col_idx).value
            if raw is not None:
                max_len = max(max_len, len(str(raw)))
        ws.column_dimensions[get_column_letter(col_idx)].width = max(12, min(42, max_len + 3))

    ws.freeze_panes = "A2"


def build_documents_xlsx(records: Sequence[DocumentRecord]) -> bytes:
    """Build a two-sheet Excel workbook ('Документы' and 'Позиции') for 1C/accounting."""
    wb = Workbook()

    ws_docs = wb.active
    ws_docs.title = "Документы"
    ws_docs.append(list(DOC_EXPORT_COLUMNS))

    for rec in records:
        row = _record_to_row(rec)
        values: list[Any] = []
        for col in DOC_EXPORT_COLUMNS:
            val = row.get(col)
            if col in _MONEY_COLUMNS:
                parsed = _parse_float(val)
                values.append(parsed if parsed is not None else "")
            elif col == "discrepancy_count":
                values.append(val if isinstance(val, int) else "")
            elif col == "is_valid":
                values.append("" if val is None else bool(val))
            else:
                values.append(_safe_xlsx_text(val))
        ws_docs.append(values)

    for col_idx, col_name in enumerate(DOC_EXPORT_COLUMNS, start=1):
        if col_name in _MONEY_COLUMNS:
            for row_idx in range(2, len(records) + 2):
                cell = ws_docs.cell(row=row_idx, column=col_idx)
                if isinstance(cell.value, (int, float)):
                    cell.number_format = "#,##0.00"

    _style_header_and_widths(ws_docs, DOC_EXPORT_COLUMNS, len(records))

    ws_items = wb.create_sheet(title="Позиции")
    ws_items.append(list(LINE_ITEM_COLUMNS))
    item_rows = _extract_line_item_rows(records)
    for item in item_rows:
        values = []
        for col in LINE_ITEM_COLUMNS:
            val = item.get(col)
            if col in _ITEM_NUMERIC_COLUMNS:
                parsed = _parse_float(val)
                values.append(parsed if parsed is not None else "")
            else:
                values.append(_safe_xlsx_text(val))
        ws_items.append(values)

    for col_idx, col_name in enumerate(LINE_ITEM_COLUMNS, start=1):
        if col_name in _ITEM_NUMERIC_COLUMNS:
            for row_idx in range(2, len(item_rows) + 2):
                cell = ws_items.cell(row=row_idx, column=col_idx)
                if isinstance(cell.value, (int, float)):
                    cell.number_format = "#,##0.00"

    _style_header_and_widths(ws_items, LINE_ITEM_COLUMNS, len(item_rows))

    output = BytesIO()
    wb.save(output)
    return output.getvalue()
