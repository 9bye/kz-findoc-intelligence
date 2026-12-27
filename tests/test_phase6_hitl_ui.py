"""Phase 6 tests: Alembic 0004, HITL review API, metrics summary, ApiClient, and bbox overlay."""

import json
import random
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, inspect

from alembic import command
from invoice_intelligence.api.app import create_app
from invoice_intelligence.config import Settings
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.kz_rules import generate_valid_kz_bin_iin, generate_valid_kz_iban
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.schemas import Invoice, LineItem, Party
from invoice_intelligence.ui.client import ApiClient, ApiClientError
from invoice_intelligence.ui.visualizer import draw_evidence_bboxes


def _make_pdf_bytes(lines: list[str]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 780
    for line in lines:
        c.drawString(40, y, line)
        y -= 18
    c.showPage()
    c.save()
    return buf.getvalue()


def _sample_invoice(number: str = "INV-2026-0601", total: str = "112000.00") -> Invoice:
    rng = random.Random(601)
    subtotal = Decimal("100000.00")
    vat = Decimal("12000.00")
    return Invoice(
        invoice_number=number,
        invoice_date=date(2026, 9, 1),
        delivery_date=date(2026, 9, 1),
        due_date=date(2026, 9, 15),
        currency="KZT",
        supplier=Party(
            name="ТОО Тест Поставщик",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        buyer=Party(
            name="АО Тест Банк",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        line_items=[
            LineItem(
                description="Консультация DWH",
                quantity=Decimal("1"),
                unit_price=subtotal,
                line_total=subtotal,
            )
        ],
        subtotal=subtotal,
        vat_mode="standard_12",
        vat_amount=vat,
        total_amount=Decimal(total),
    )


def _make_test_app(tmp_path: Path, handler):
    db_path = tmp_path / "phase6_test.db"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        ollama_model="qwen3:4b-instruct-2507-q4_K_M",
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
    )
    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    extractor = LLMExtractor(
        settings=settings,
        http_client=mock_client,
        max_attempts=1,
        retry_wait_seconds=0,
    )
    pipeline = InvoicePipeline(settings=settings, extractor=extractor)
    app = create_app(settings=settings, pipeline=pipeline, auto_create_tables=True)
    return app, mock_client


def test_alembic_0004_hitl_review_audit_round_trip_sqlite(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "alembic_p6.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    sync_url = f"sqlite:///{db_file.as_posix()}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", async_url)
    monkeypatch.setenv("DATABASE_URL", async_url)

    expected_cols = {
        "human_review_decision",
        "reviewed_by",
        "reviewed_at",
        "review_notes",
        "human_overrides_json",
    }

    command.upgrade(cfg, "head")
    eng = create_engine(sync_url)
    try:
        cols_head = {c["name"] for c in inspect(eng).get_columns("documents")}
        assert expected_cols.issubset(cols_head)
    finally:
        eng.dispose()

    command.downgrade(cfg, "0003_doc_types_evidence")
    eng = create_engine(sync_url)
    try:
        cols_prev = {c["name"] for c in inspect(eng).get_columns("documents")}
        assert expected_cols.isdisjoint(cols_prev)
    finally:
        eng.dispose()

    command.upgrade(cfg, "0004_hitl_review_audit")
    eng = create_engine(sync_url)
    try:
        cols_again = {c["name"] for c in inspect(eng).get_columns("documents")}
        assert expected_cols.issubset(cols_again)
    finally:
        eng.dispose()


async def test_hitl_review_api_lifecycle_filters_and_force_reprocess(tmp_path: Path) -> None:
    inv = _sample_invoice()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": inv.model_dump_json()},
                "prompt_eval_count": 250,
                "eval_count": 120,
            },
        )

    app, mock_client = _make_test_app(tmp_path, handler)
    pdf_bytes = _make_pdf_bytes(
        [
            "INVOICE / Счет на оплату № INV-2026-0601 от 01.09.2026",
            "Total: 112000.00 KZT",
            "Subtotal: 100000.00 KZT",
            "VAT 12%: 12000.00 KZT",
        ]
    )

    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                up = await client.post(
                    "/documents?sync=true",
                    files={"file": ("inv_review.pdf", pdf_bytes, "application/pdf")},
                )
                assert up.status_code == 201
                doc_id = up.json()["document_id"]

                # 1. Approve
                r_app = await client.patch(
                    f"/documents/{doc_id}/review",
                    json={"decision": "approved", "reviewer": "Rauan", "notes": "Looks good"},
                )
                assert r_app.status_code == 200
                body_app = r_app.json()
                assert body_app["review_status"] == "approved"
                assert body_app["human_review_decision"] == "approved"
                assert body_app["reviewed_by"] == "Rauan"
                assert body_app["reviewed_at"] is not None
                assert body_app["review_notes"] == "Looks good"

                # 2. Edit whitelisted fields (extraction_runs & extracted remain immutable)
                r_edit = await client.patch(
                    f"/documents/{doc_id}/review",
                    json={
                        "decision": "edited",
                        "reviewer": "Auditor",
                        "notes": "Fixed typo in invoice number and total",
                        "overrides": {
                            "invoice_number": "INV-2026-9999",
                            "total_amount": "115000.00",
                            "invoice_date": "2026-09-02",
                            "currency": "USD",
                        },
                    },
                )
                assert r_edit.status_code == 200
                body_edit = r_edit.json()
                assert body_edit["review_status"] == "approved"
                assert body_edit["human_review_decision"] == "edited"
                assert body_edit["human_overrides"] == {
                    "invoice_number": "INV-2026-9999",
                    "total_amount": "115000.00",
                    "invoice_date": "2026-09-02",
                    "currency": "USD",
                }
                # Original model output remains immutable
                assert body_edit["extracted"]["invoice_number"] == "INV-2026-0601"
                assert Decimal(str(body_edit["extracted"]["total_amount"])) == Decimal("112000.00")
                assert len(body_edit["extraction_runs"]) == 1
                assert body_edit["extraction_runs"][0]["pipeline_version"] == "0.8.1"

                # Top-level summary reflects edited overrides
                listed = await client.get(
                    "/documents?review_status=approved&document_type=invoice"
                )
                assert listed.status_code == 200
                assert listed.json()["total"] == 1
                row = listed.json()["items"][0]
                assert row["invoice_number"] == "INV-2026-9999"
                assert Decimal(str(row["total_amount"])) == Decimal("115000.00")
                assert row["invoice_date"] == "2026-09-02"
                assert row["currency"] == "USD"
                assert row["human_review_decision"] == "edited"

                # Filter returning empty subset
                listed_empty = await client.get("/documents?review_status=rejected")
                assert listed_empty.status_code == 200
                assert listed_empty.json()["total"] == 0

                # 3. Reject
                r_rej = await client.patch(
                    f"/documents/{doc_id}/review",
                    json={"decision": "rejected", "reviewer": "QA Lead", "notes": "Bad scan"},
                )
                assert r_rej.status_code == 200
                assert r_rej.json()["review_status"] == "rejected"
                assert r_rej.json()["human_review_decision"] == "rejected"

                # 4. Validation & error responses
                assert (
                    await client.patch(
                        "/documents/missing-id/review",
                        json={"decision": "approved", "reviewer": "Rauan"},
                    )
                ).status_code == 404

                assert (
                    await client.patch(
                        f"/documents/{doc_id}/review",
                        json={"decision": "edited", "reviewer": "Rauan"},
                    )
                ).status_code == 422

                assert (
                    await client.patch(
                        f"/documents/{doc_id}/review",
                        json={"decision": "edited", "reviewer": "Rauan", "overrides": {}},
                    )
                ).status_code == 422

                assert (
                    await client.patch(
                        f"/documents/{doc_id}/review",
                        json={
                            "decision": "edited",
                            "reviewer": "Rauan",
                            "overrides": {"unknown_field": "x"},
                        },
                    )
                ).status_code == 422

                assert (
                    await client.patch(
                        f"/documents/{doc_id}/review",
                        json={
                            "decision": "approved",
                            "reviewer": "Rauan",
                            "overrides": {"currency": "EUR"},
                        },
                    )
                ).status_code == 422

                # 5.force_reprocess resets human review fields cleanly
                reproc = await client.post(
                    "/documents?sync=true&force_reprocess=true",
                    files={"file": ("inv_review.pdf", pdf_bytes, "application/pdf")},
                )
                assert reproc.status_code == 201
                detail_after = (await client.get(f"/documents/{doc_id}")).json()
                assert detail_after["human_review_decision"] is None
                assert detail_after["reviewed_by"] is None
                assert detail_after["reviewed_at"] is None
                assert detail_after["review_notes"] is None
                assert detail_after["human_overrides"] is None
                assert len(detail_after["extraction_runs"]) == 2
                assert detail_after["extraction_runs"][0]["is_current"] is False
                assert detail_after["extraction_runs"][1]["is_current"] is True

                # 6. Pending document cannot be reviewed (409)
                pending_pdf = _make_pdf_bytes(["Счет на оплату № INV-PEND-1 от 02.09.2026"])
                async with app.state.session_factory() as session:
                    pending_rec, _ = await app.state.repository.create_or_get_by_sha256(
                        session,
                        filename="pending.pdf",
                        content_sha256="f" * 64,
                        page_count=1,
                        is_scanned_likely=False,
                        status="pending",
                    )
                    _ = pending_pdf
                    pend_id = pending_rec.id
                r_pend = await client.patch(
                    f"/documents/{pend_id}/review",
                    json={"decision": "approved", "reviewer": "Rauan"},
                )
                assert r_pend.status_code == 409
    finally:
        mock_client.close()


async def test_metrics_summary_endpoint_values(tmp_path: Path) -> None:
    inv_valid = _sample_invoice("INV-1", "112000.00")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": inv_valid.model_dump_json()},
                "prompt_eval_count": 200,
                "eval_count": 100,
            },
        )

    app, mock_client = _make_test_app(tmp_path, handler)
    pdf_a = _make_pdf_bytes(
        [
            "INVOICE / Счет на оплату № INV-1 от 01.09.2026",
            "Subtotal: 100000.00 KZT",
            "VAT 12%: 12000.00 KZT",
            "Total: 112000.00 KZT",
        ]
    )

    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                empty = await client.get("/metrics/summary")
                assert empty.status_code == 200
                assert empty.json()["total_documents"] == 0
                assert empty.json()["auto_accept_rate"] == 0.0
                assert empty.json()["validation_pass_rate"] is None

                up = await client.post(
                    "/documents?sync=true",
                    files={"file": ("a.pdf", pdf_a, "application/pdf")},
                )
                doc_id = up.json()["document_id"]

                await client.patch(
                    f"/documents/{doc_id}/review",
                    json={"decision": "approved", "reviewer": "Rauan"},
                )

                summary = (await client.get("/metrics/summary")).json()
                assert summary["total_documents"] == 1
                assert summary["processed_count"] == 1
                assert summary["by_status"] == {"processed": 1}
                assert summary["by_document_type"] == {"invoice": 1}
                assert summary["by_review_status"] == {"approved": 1}
                assert summary["by_human_decision"] == {"approved": 1}
                assert summary["human_reviewed_count"] == 1
                assert summary["validation_pass_rate"] == 1.0
                assert summary["avg_llm_latency_ms"] is not None
                assert summary["avg_llm_latency_ms"] >= 0.0
                assert summary["total_estimated_cost_usd"] == 0.0
                assert summary["ocr_applied_count"] == 0
    finally:
        mock_client.close()


def test_api_client_end_to_end_against_asgi(tmp_path: Path) -> None:
    inv = _sample_invoice()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": inv.model_dump_json()},
                "prompt_eval_count": 150,
                "eval_count": 80,
            },
        )

    app, mock_client = _make_test_app(tmp_path, handler)
    pdf_bytes = _make_pdf_bytes(
        [
            "INVOICE / Счет на оплату № INV-2026-0601 от 01.09.2026",
            "Total: 112000.00 KZT",
        ]
    )
    try:
        with TestClient(app) as tc:
            api = ApiClient(client=tc)
            health = api.health()
            assert health["status"] == "ok"

            up = api.upload_document(pdf_bytes, "client_test.pdf", sync=True)
            doc_id = up["document_id"]

            listing = api.list_documents(document_type="invoice")
            assert listing["total"] == 1

            detail = api.get_document(doc_id)
            assert detail["document_id"] == doc_id

            reviewed = api.submit_review(
                doc_id,
                decision="edited",
                reviewer="Analyst",
                notes="Adjusted currency",
                overrides={"currency": "EUR", "total_amount": Decimal("250.50")},
            )
            assert reviewed["human_review_decision"] == "edited"
            assert reviewed["human_overrides"]["total_amount"] == "250.50"

            metrics = api.get_metrics_summary()
            assert metrics["total_documents"] == 1
            assert metrics["human_reviewed_count"] == 1

            with pytest.raises(ApiClientError) as exc_info:
                api.get_document("nonexistent-doc-id")
            assert exc_info.value.status_code == 404
            assert json.dumps({"detail": exc_info.value.detail})
    finally:
        mock_client.close()


def test_draw_evidence_bboxes_overlays_and_clamps() -> None:
    pil_image = pytest.importorskip("PIL.Image")
    base = pil_image.new("RGB", (400, 300), (255, 255, 255))
    evidence = {
        "total_amount": {
            "field_name": "total_amount",
            "source_page": 1,
            "source_bbox": [50, 80, 200, 120],
            "review_status": "auto_accepted",
        },
        "other_page_field": {
            "field_name": "other_page_field",
            "source_page": 2,
            "source_bbox": [10, 10, 100, 50],
            "review_status": "needs_review",
        },
        "clamped_field": {
            "field_name": "clamped_field",
            "source_page": 1,
            "source_bbox": [-20, 260, 460, 340],
            "review_status": "rejected",
        },
        "missing_bbox": {
            "field_name": "missing_bbox",
            "source_page": 1,
            "source_bbox": None,
            "review_status": "missing",
        },
        "degenerate_bbox": {
            "field_name": "degenerate_bbox",
            "source_page": 1,
            "source_bbox": [100, 100, 100, 150],
            "review_status": "ambiguous",
        },
    }

    out, drawn = draw_evidence_bboxes(base, evidence, page_number=1)
    assert out.size == (400, 300)
    assert set(drawn) == {"total_amount", "clamped_field"}
    # Original image must remain untouched
    assert base.getpixel((100, 100)) == (255, 255, 255)
    # Drawn box region must differ from pure white
    assert out.getpixel((100, 100)) != (255, 255, 255)
    # Outside both boxes remains white
    assert out.getpixel((380, 20)) == (255, 255, 255)
