"""Tests for Package 1 (v1.14.0): pdfplumber parser, LLM alignment, export, and JSON logs."""

from __future__ import annotations

import csv
import json
import logging
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from openpyxl import load_workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from invoice_intelligence.api.app import create_app
from invoice_intelligence.api.logging_utils import JsonLogFormatter, sanitize_request_id
from invoice_intelligence.config import Settings
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.parser import parse_pdf


def _register_cyrillic_font() -> str:
    candidates = [
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for font_path in candidates:
        if font_path.exists():
            font_name = "TestCyrillicFont"
            if font_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
            return font_name
    return "Helvetica"


def _make_bordered_table_pdf() -> bytes:
    font_name = _register_cyrillic_font()
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    normal.fontName = font_name
    normal.fontSize = 9

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    story = [
        Paragraph("Счёт на оплату № ЭСФ-2026-0777", normal),
        Spacer(1, 12),
        Table(
            [
                ["ИИК", "Кбе", "БИН"],
                ["KZ42HSBK726046287257", "17", "020950823971"],
            ],
            style=TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), font_name),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ]
            ),
        ),
        Spacer(1, 14),
        Table(
            [
                ["Наименование", "Кол-во", "Сумма"],
                ["Облачная платформа", "1", "1 250\n000,00"],
            ],
            style=TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), font_name),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ]
            ),
        ),
    ]
    doc.build(story)
    return buf.getvalue()


def test_parse_pdf_extracts_markdown_tables_and_collapses_wrapped_numbers() -> None:
    raw = _make_bordered_table_pdf()
    parsed = parse_pdf(raw, filename="bordered_kz.pdf")
    assert parsed.page_count == 1
    assert not parsed.is_scanned_likely
    assert "| ИИК | Кбе | БИН |" in parsed.text
    assert "| KZ42HSBK726046287257 | 17 | 020950823971 |" in parsed.text
    assert "1 250 000,00" in parsed.text
    assert "Счёт на оплату № ЭСФ-2026-0777" in parsed.text


def test_call_ollama_sets_think_false() -> None:
    captured: dict = {}

    def _post(url: str, json: dict) -> httpx.Response:
        captured["url"] = url
        captured["json"] = json
        return httpx.Response(
            200,
            json={
                "message": {"content": "{}"},
                "prompt_eval_count": 10,
                "eval_count": 5,
            },
            request=httpx.Request("POST", url),
        )

    client = MagicMock(spec=httpx.Client)
    client.post.side_effect = _post
    extractor = LLMExtractor(Settings(llm_provider="local"))
    extractor._call_ollama(client, "sample invoice text", {"type": "object"})
    assert captured["json"]["think"] is False


def test_call_openai_uses_json_schema_and_falls_back_on_400() -> None:
    sent_formats: list[dict] = []

    def _post(url: str, headers: dict, json: dict) -> httpx.Response:
        sent_formats.append(json["response_format"])
        if json["response_format"]["type"] == "json_schema":
            return httpx.Response(
                400,
                json={"error": {"message": "schema unsupported"}},
                request=httpx.Request("POST", url),
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"invoice_number": "1"}'}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 6},
            },
            request=httpx.Request("POST", url),
        )

    client = MagicMock(spec=httpx.Client)
    client.post.side_effect = _post
    extractor = LLMExtractor(
        Settings(
            llm_provider="openai",
            openai_api_key="test-key",
            openai_use_json_schema=True,
        )
    )
    raw, p_tok, c_tok = extractor._call_openai(
        client,
        "invoice text",
        {"type": "object", "properties": {"invoice_number": {"type": "string"}}},
        schema_name="Invoice",
    )
    assert raw == '{"invoice_number": "1"}'
    assert (p_tok, c_tok) == (12, 6)
    assert sent_formats[0]["type"] == "json_schema"
    assert sent_formats[0]["json_schema"]["name"] == "Invoice"
    assert sent_formats[1] == {"type": "json_object"}


def test_json_log_formatter_and_request_id_sanitization() -> None:
    assert sanitize_request_id("req-abc_123.4") == "req-abc_123.4"
    assert sanitize_request_id("bad header\r\nInject") is None
    assert sanitize_request_id("") is None

    formatter = JsonLogFormatter()
    rec = logging.LogRecord(
        name="invoice_intelligence.api",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="HTTP request completed",
        args=(),
        exc_info=None,
    )
    rec.method = "GET"
    rec.path = "/health"
    rec.status_code = 200
    rec.duration_ms = 3.5
    rec.request_id = "test-req-42"

    payload = json.loads(formatter.format(rec))
    assert payload["level"] == "INFO"
    assert payload["request_id"] == "test-req-42"
    assert payload["method"] == "GET"
    assert payload["status_code"] == 200
    assert payload["duration_ms"] == 3.5


@pytest.mark.asyncio
async def test_export_endpoints_and_request_id_header(tmp_path: Path) -> None:
    db_file = tmp_path / "export_test.db"
    settings = Settings(
        app_env="testing",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        llm_provider="local",
        rag_enabled=False,
        json_logs_enabled=True,
    )
    app = create_app(settings=settings, auto_create_tables=True)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # Request ID echoed when safe, generated otherwise
            r_echo = await client.get("/health", headers={"X-Request-ID": "custom-id-123"})
            assert r_echo.status_code == 200
            assert r_echo.headers["X-Request-ID"] == "custom-id-123"

            r_gen = await client.get("/health", headers={"X-Request-ID": "bad id !"})
            assert r_gen.status_code == 200
            assert len(r_gen.headers["X-Request-ID"]) == 16

            # Seed two documents directly via repository for deterministic export assertions
            repo = app.state.repository
            session_factory = app.state.session_factory

            async with session_factory() as session:
                doc_ok, _ = await repo.create_or_get_by_sha256(
                    session,
                    filename="approved_inv.pdf",
                    content_sha256="a" * 64,
                    page_count=1,
                    is_scanned_likely=False,
                )
                doc_ok.status = "processed"
                doc_ok.document_type = "invoice"
                doc_ok.review_status = "auto_accepted"
                doc_ok.invoice_number = "ESF-OK-1"
                doc_ok.supplier_name = "TOO Clean Supplier"
                doc_ok.currency = "KZT"
                doc_ok.total_amount = "116000.00"
                doc_ok.extracted_invoice_json = {
                    "invoice_number": "ESF-OK-1",
                    "subtotal": "100000.00",
                    "vat_mode": "standard_16",
                    "vat_amount": "16000.00",
                    "total_amount": "116000.00",
                    "currency": "KZT",
                    "supplier": {"name": "TOO Clean Supplier", "bin_iin": "020950823971"},
                    "line_items": [
                        {
                            "description": "Cloud audit",
                            "quantity": "1",
                            "unit_price": "100000.00",
                            "line_total": "100000.00",
                        }
                    ],
                }

                doc_bad, _ = await repo.create_or_get_by_sha256(
                    session,
                    filename="=SUM(A1).pdf",
                    content_sha256="b" * 64,
                    page_count=1,
                    is_scanned_likely=False,
                )
                doc_bad.status = "processed"
                doc_bad.document_type = "invoice"
                doc_bad.review_status = "rejected"
                doc_bad.human_review_decision = "rejected"
                doc_bad.supplier_name = '+HYPERLINK("evil")'
                doc_bad.total_amount = "50000.00"
                await session.commit()
                ok_id, bad_id = doc_ok.id, doc_bad.id

            # XLSX all
            res_xlsx = await client.get("/documents/export?format=xlsx&scope=all")
            assert res_xlsx.status_code == 200
            assert "spreadsheetml" in res_xlsx.headers["content-type"]
            wb = load_workbook(BytesIO(res_xlsx.content))
            assert wb.sheetnames == ["Документы", "Позиции"]
            assert wb["Документы"].max_row == 3
            assert wb["Позиции"].max_row == 2
            assert wb["Позиции"].cell(row=2, column=5).value == "Cloud audit"

            # XLSX approved only excludes rejected doc
            res_appr = await client.get("/documents/export?format=xlsx&scope=approved")
            assert res_appr.status_code == 200
            wb_appr = load_workbook(BytesIO(res_appr.content))
            assert wb_appr["Документы"].max_row == 2

            # CSV has UTF-8 BOM and neutralizes formula injection
            res_csv = await client.get("/documents/export?format=csv&scope=all")
            assert res_csv.status_code == 200
            assert res_csv.content.startswith(b"\xef\xbb\xbf")
            rows = list(csv.DictReader(StringIO(res_csv.content.decode("utf-8-sig"))))
            assert len(rows) == 2
            bad_row = next(r for r in rows if r["document_id"] == bad_id)
            assert bad_row["filename"].startswith("'=")
            assert bad_row["supplier_name"].startswith("'+")

            # Single document export & 404
            res_one = await client.get(f"/documents/export?format=xlsx&document_id={ok_id}")
            assert res_one.status_code == 200
            wb_one = load_workbook(BytesIO(res_one.content))
            assert wb_one["Документы"].max_row == 2

            res_404 = await client.get("/documents/export?format=xlsx&document_id=does-not-exist")
            assert res_404.status_code == 404
