"""Regression tests for Phase 8 OCI ARM64 production & public demo hardening."""

import io
import json
from pathlib import Path

import httpx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from invoice_intelligence.api.app import create_app
from invoice_intelligence.api.rate_limit import SlidingWindowRateLimiter
from invoice_intelligence.config import Settings
from invoice_intelligence.db.session import normalize_async_database_url
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.rag.embedder import OpenAIEmbeddingProvider, build_embedding_provider
from invoice_intelligence.rag.qa import ContractQAEngine


def _make_pdf_bytes(num_pages: int = 1, text: str = "Invoice test 100 KZT") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for page_no in range(1, num_pages + 1):
        c.drawString(72, 750, f"{text} (page {page_no})")
        c.showPage()
    c.save()
    return buf.getvalue()


def test_openai_embedding_dimensions_for_pgvector_compatibility(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[dict[str, object]] = []

    def fake_post(
        url: str,
        *,
        headers: dict[str, str],
        json: dict[str, object],
        timeout: float,
    ) -> httpx.Response:
        captured.append(json)
        batch_len = len(json["input"])  # type: ignore[arg-type]
        return httpx.Response(
            status_code=200,
            request=httpx.Request("POST", url),
            json={
                "data": [
                    {"index": idx, "embedding": [0.1, 0.2, 0.3]} for idx in range(batch_len)
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    # text-embedding-3-* defaults automatically to rag_embed_dim (1024).
    s_v3 = Settings(
        llm_provider="openai",
        openai_api_key="test-key",
        openai_embed_model="text-embedding-3-small",
    )
    provider_v3 = build_embedding_provider(s_v3)
    assert isinstance(provider_v3, OpenAIEmbeddingProvider)
    assert provider_v3.embed_texts(["hello"]) == [[0.1, 0.2, 0.3]]
    assert captured[-1]["dimensions"] == 1024

    # Explicit override wins.
    s_override = Settings(
        llm_provider="openai",
        openai_api_key="test-key",
        openai_embed_model="text-embedding-3-large",
        openai_embed_dimensions=512,
    )
    provider_override = build_embedding_provider(s_override)
    provider_override.embed_texts(["world"])
    assert captured[-1]["dimensions"] == 512

    # Non-v3 models omit dimensions unless explicitly set.
    s_legacy = Settings(
        llm_provider="openai",
        openai_api_key="test-key",
        openai_embed_model="text-embedding-ada-002",
    )
    provider_legacy = build_embedding_provider(s_legacy)
    provider_legacy.embed_texts(["legacy"])
    assert "dimensions" not in captured[-1]


def test_sliding_window_rate_limiter_enforces_bucket_and_ip_isolation() -> None:
    limiter = SlidingWindowRateLimiter(window_seconds=60.0)

    assert limiter.check("upload", "1.2.3.4", 2) == (True, 0)
    assert limiter.check("upload", "1.2.3.4", 2) == (True, 0)
    allowed, retry_after = limiter.check("upload", "1.2.3.4", 2)
    assert allowed is False
    assert retry_after >= 1

    # Different bucket and different client IP remain independent.
    assert limiter.check("qa", "1.2.3.4", 2) == (True, 0)
    assert limiter.check("upload", "5.6.7.8", 2) == (True, 0)


@pytest.mark.asyncio
async def test_api_rate_limits_page_limit_and_cors(tmp_path: Path) -> None:
    db_path = tmp_path / "phase8.db"
    settings = Settings(
        app_env="testing",
        llm_provider="local",
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
        rag_enabled=False,
        rate_limit_enabled=True,
        rate_limit_uploads_per_hour=1,
        rate_limit_qa_per_hour=1,
        max_upload_pages=2,
        cors_origins="https://demo.example.com, http://localhost:3000",
    )
    app = create_app(settings=settings, auto_create_tables=True)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # CORS preflight works for configured origins.
            preflight = await client.options(
                "/documents",
                headers={
                    "Origin": "https://demo.example.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
            assert preflight.status_code == 200
            assert (
                preflight.headers.get("access-control-allow-origin") == "https://demo.example.com"
            )

            # Reject oversized page count (3 > max_upload_pages=2) with HTTP 413.
            three_page_pdf = _make_pdf_bytes(num_pages=3)
            too_many_pages = await client.post(
                "/documents",
                files={"file": ("big.pdf", three_page_pdf, "application/pdf")},
                headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"},
            )
            assert too_many_pages.status_code == 413
            assert "2 pages" in too_many_pages.json()["detail"]

            # Second upload from same forwarded IP hits HTTP 429 + Retry-After.
            rate_limited_upload = await client.post(
                "/documents",
                files={"file": ("small.pdf", _make_pdf_bytes(1), "application/pdf")},
                headers={"X-Forwarded-For": "203.0.113.10"},
            )
            assert rate_limited_upload.status_code == 429
            assert int(rate_limited_upload.headers["retry-after"]) >= 1

            # Different forwarded IP is allowed into QA bucket, then limited on 2nd call.
            first_qa = await client.post(
                "/documents/nonexistent-id/qa",
                content=json.dumps({"question": "What is the total?"}),
                headers={
                    "Content-Type": "application/json",
                    "X-Forwarded-For": "198.51.100.7",
                },
            )
            assert first_qa.status_code == 404

            second_qa = await client.post(
                "/documents/nonexistent-id/qa",
                content=json.dumps({"question": "What is the total?"}),
                headers={
                    "Content-Type": "application/json",
                    "X-Forwarded-For": "198.51.100.7",
                },
            )
            assert second_qa.status_code == 429
            assert int(second_qa.headers["retry-after"]) >= 1


def test_phase8_production_deployment_artifacts_sanity() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    dockerfile = (repo_root / "Dockerfile").read_text(encoding="utf-8")
    assert "USER appuser" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "alembic upgrade head" in dockerfile
    assert "uvicorn invoice_intelligence.api.main:app" in dockerfile
    assert "fonts-dejavu-core" in dockerfile

    compose_prod = (repo_root / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "pgvector/pgvector:pg16" in compose_prod
    assert "caddy:2-alpine" in compose_prod
    assert "streamlit" not in compose_prod
    assert "RATE_LIMIT_ENABLED" in compose_prod
    assert "127.0.0.1:8000:8000" in compose_prod

    caddyfile = (repo_root / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    assert "reverse_proxy api:8000" in caddyfile
    assert "8501" not in caddyfile
    assert "X-Content-Type-Options" in caddyfile

    workflow = (repo_root / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "ubuntu-24.04-arm" in workflow
    assert "linux/arm64" in workflow
    assert "ghcr.io" in workflow
    assert "OCI_DEPLOY_ENABLED" in workflow
    assert "rolling back" in workflow

    env_prod = (repo_root / ".env.prod.example").read_text(encoding="utf-8")
    assert "OPENAI_EMBED_MODEL=text-embedding-3-small" in env_prod
    assert "RATE_LIMIT_ENABLED=true" in env_prod
    assert "CORS_ORIGINS=" in env_prod

    vercel_cfg = json.loads((repo_root / "vercel.json").read_text(encoding="utf-8"))
    assert vercel_cfg["fluid"] is True
    assert vercel_cfg["services"]["frontend"]["root"] == "web"
    assert vercel_cfg["services"]["backend"]["entrypoint"] == "api/index.py"
    api_index = (repo_root / "api" / "index.py").read_text(encoding="utf-8")
    assert "create_app()" in api_index


def test_normalize_async_database_url_handles_neon_and_sqlite() -> None:
    neon_url, neon_args = normalize_async_database_url(
        "postgres://user:pass@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    assert neon_url == "postgresql+asyncpg://user:pass@ep-cool.neon.tech/neondb"
    assert neon_args == {"ssl": True}
    assert "statement_cache_size" not in neon_args

    pooler_url, pooler_args = normalize_async_database_url(
        "postgresql://u:p@ep-cool-123-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require"
    )
    assert pooler_url == (
        "postgresql+asyncpg://u:p@ep-cool-123-pooler.eu-central-1.aws.neon.tech/neondb"
    )
    assert pooler_args["ssl"] is True
    assert pooler_args["statement_cache_size"] == 0

    pg_url, pg_args = normalize_async_database_url(
        "postgresql://user:pass@db:5432/app?application_name=findoc&sslmode=verify-full"
    )
    assert pg_url == "postgresql+asyncpg://user:pass@db:5432/app?application_name=findoc"
    assert pg_args == {"ssl": True}

    already_async, async_args = normalize_async_database_url(
        "postgresql+asyncpg://postgres:postgres@localhost:5432/test"
    )
    assert already_async == "postgresql+asyncpg://postgres:postgres@localhost:5432/test"
    assert async_args == {}

    sqlite_url, sqlite_args = normalize_async_database_url("sqlite+aiosqlite:///tmp/demo.db")
    assert sqlite_url == "sqlite+aiosqlite:///tmp/demo.db"
    assert sqlite_args == {}


def test_gemini_api_key_fallback_embedding_dims_and_qa_fence_strip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[dict[str, object]] = []

    def fake_post(
        url: str,
        *,
        headers: dict[str, str],
        json: dict[str, object],
        timeout: float,
    ) -> httpx.Response:
        captured.append({"url": url, "headers": headers, "json": json})
        if url.endswith("/embeddings"):
            return httpx.Response(
                status_code=200,
                request=httpx.Request("POST", url),
                json={"data": [{"index": 0, "embedding": [0.25, 0.75]}]},
            )
        fenced = (
            "```json\n"
            '{"answered": false, "answer": "Not found.", "citations": []}\n'
            "```"
        )
        return httpx.Response(
            status_code=200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": fenced}}]},
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        openai_api_key="",
        gemini_api_key="gem-secret-key",
        openai_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        openai_model="gemini-helium",
        openai_embed_model="gemini-embedding-001",
    )
    assert settings.effective_openai_api_key == "gem-secret-key"

    embedder = build_embedding_provider(settings)
    assert embedder.embed_texts(["test"]) == [[0.25, 0.75]]
    assert captured[-1]["headers"] == {"Authorization": "Bearer gem-secret-key"}
    assert captured[-1]["json"]["dimensions"] == 1024  # type: ignore[index]

    qa = ContractQAEngine(settings)
    raw = qa._call_openai("sys", "usr")
    assert raw.answered is False
    assert raw.answer == "Not found."


@pytest.mark.asyncio
async def test_demo_seed_endpoint_disabled_and_idempotent(tmp_path: Path) -> None:
    db_off = tmp_path / "seed_off.db"
    app_off = create_app(
        settings=Settings(
            _env_file=None,
            app_env="testing",
            database_url=f"sqlite+aiosqlite:///{db_off.as_posix()}",
            enable_demo_seed_endpoint=False,
            rag_enabled=False,
        ),
        auto_create_tables=True,
    )
    async with app_off.router.lifespan_context(app_off):
        transport = httpx.ASGITransport(app=app_off)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res_off = await client.post("/demo/seed")
            assert res_off.status_code == 404

    db_on = tmp_path / "seed_on.db"
    settings_on = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        database_url=f"sqlite+aiosqlite:///{db_on.as_posix()}",
        enable_demo_seed_endpoint=True,
        rag_enabled=False,
    )

    def _mock_ollama(request: httpx.Request) -> httpx.Response:
        # Minimal valid invoice JSON for the 2 non-quarantined demo docs.
        payload = {
            "invoice_number": "DEMO-001",
            "invoice_date": "2026-02-10",
            "delivery_date": "2026-02-09",
            "due_date": "2026-02-20",
            "currency": "KZT",
            "supplier": {
                "name": "TOO Demo Supplier",
                "bin_iin": "020950823971",
                "iban": None,
                "address": "Almaty",
            },
            "buyer": {
                "name": "TOO Demo Buyer",
                "bin_iin": "190660252032",
                "iban": None,
                "address": "Astana",
            },
            "line_items": [
                {
                    "description": "Service",
                    "quantity": "1",
                    "unit_price": "100.00",
                    "line_total": "100.00",
                }
            ],
            "subtotal": "100.00",
            "vat_mode": "standard_12",
            "vat_amount": "12.00",
            "total_amount": "112.00",
        }
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "message": {"content": json.dumps(payload)},
                "prompt_eval_count": 100,
                "eval_count": 50,
            },
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(_mock_ollama))
    extractor = LLMExtractor(
        settings=settings_on,
        http_client=mock_http,
        max_attempts=1,
        retry_wait_seconds=0,
    )
    app_on = create_app(
        settings=settings_on,
        pipeline=InvoicePipeline(settings=settings_on, extractor=extractor),
        auto_create_tables=True,
    )
    try:
        async with app_on.router.lifespan_context(app_on):
            transport = httpx.ASGITransport(app=app_on)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                first = await client.post("/demo/seed")
                assert first.status_code == 200
                body1 = first.json()
                assert body1["total"] == 3
                assert all(item["idempotent_replay"] is False for item in body1["seeded"])
                statuses = {item["scenario"]: item["status"] for item in body1["seeded"]}
                assert statuses["prompt_injection"] == "quarantined"
                assert statuses["valid"] == "processed"

                second = await client.post("/demo/seed")
                assert second.status_code == 200
                body2 = second.json()
                assert all(item["idempotent_replay"] is True for item in body2["seeded"])
    finally:
        mock_http.close()


def test_openai_model_failover_on_503_for_extractor_and_qa(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_models: list[str] = []

    valid_invoice = {
        "invoice_number": "KZ-FB-001",
        "invoice_date": "2026-02-10",
        "delivery_date": "2026-02-09",
        "due_date": "2026-02-20",
        "currency": "KZT",
        "supplier": {
            "name": "TOO Fallback Supplier",
            "bin_iin": "020950823971",
            "iban": None,
            "address": "Almaty",
        },
        "buyer": {
            "name": "TOO Fallback Buyer",
            "bin_iin": "190660252032",
            "iban": None,
            "address": "Astana",
        },
        "line_items": [
            {
                "description": "Audit",
                "quantity": "1",
                "unit_price": "100.00",
                "line_total": "100.00",
            }
        ],
        "subtotal": "100.00",
        "vat_mode": "standard_12",
        "vat_amount": "12.00",
        "total_amount": "112.00",
    }

    def _mock_transport(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        model = str(body["model"])
        seen_models.append(model)
        if model == "gemini-helium":
            return httpx.Response(status_code=503, request=request, text="Overloaded")
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "choices": [{"message": {"content": json.dumps(valid_invoice)}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 40},
            },
        )

    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        openai_api_key="test-key",
        openai_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        openai_model="gemini-helium",
        openai_fallback_models="gemini-3.5-flash-lite, gemini-3.1-flash-lite",
    )
    assert settings.openai_model_candidates == [
        "gemini-helium",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]

    mock_http = httpx.Client(transport=httpx.MockTransport(_mock_transport))
    try:
        extractor = LLMExtractor(
            settings=settings,
            http_client=mock_http,
            max_attempts=1,
            retry_wait_seconds=0,
        )
        res = extractor.extract("Invoice KZ-FB-001 112 KZT")
        assert res.model == "gemini-3.5-flash-lite"
        assert seen_models == ["gemini-helium", "gemini-3.5-flash-lite"]
    finally:
        mock_http.close()

    qa_models: list[str] = []

    def _fake_qa_post(
        url: str,
        *,
        headers: dict[str, str],
        json: dict[str, object],
        timeout: float,
    ) -> httpx.Response:
        model = str(json["model"])
        qa_models.append(model)
        if model == "gemini-helium":
            return httpx.Response(
                status_code=503,
                request=httpx.Request("POST", url),
                text="Overloaded",
            )
        answer_json = '{"answered": false, "answer": "No evidence.", "citations": []}'
        return httpx.Response(
            status_code=200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": answer_json}}]},
        )

    monkeypatch.setattr(httpx, "post", _fake_qa_post)
    qa = ContractQAEngine(settings)
    raw = qa._call_openai("sys", "usr")
    assert raw.answered is False
    assert qa.model_name == "gemini-3.5-flash-lite"
    assert qa_models == ["gemini-helium", "gemini-3.5-flash-lite"]


@pytest.mark.asyncio
async def test_demo_seed_heals_failed_record(tmp_path: Path) -> None:
    db_path = tmp_path / "seed_heal.db"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
        enable_demo_seed_endpoint=True,
        rag_enabled=False,
    )
    should_fail = {"flag": True}

    def _mock_ollama(request: httpx.Request) -> httpx.Response:
        if should_fail["flag"]:
            return httpx.Response(status_code=503, request=request, text="Temporary failure")
        payload = {
            "invoice_number": "DEMO-HEAL-001",
            "invoice_date": "2026-02-10",
            "delivery_date": "2026-02-09",
            "due_date": "2026-02-20",
            "currency": "KZT",
            "supplier": {
                "name": "TOO Demo Supplier",
                "bin_iin": "020950823971",
                "iban": None,
                "address": "Almaty",
            },
            "buyer": {
                "name": "TOO Demo Buyer",
                "bin_iin": "190660252032",
                "iban": None,
                "address": "Astana",
            },
            "line_items": [
                {
                    "description": "Service",
                    "quantity": "1",
                    "unit_price": "100.00",
                    "line_total": "100.00",
                }
            ],
            "subtotal": "100.00",
            "vat_mode": "standard_12",
            "vat_amount": "12.00",
            "total_amount": "112.00",
        }
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "message": {"content": json.dumps(payload)},
                "prompt_eval_count": 80,
                "eval_count": 40,
            },
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(_mock_ollama))
    extractor = LLMExtractor(
        settings=settings,
        http_client=mock_http,
        max_attempts=1,
        retry_wait_seconds=0,
    )
    app = create_app(
        settings=settings,
        pipeline=InvoicePipeline(settings=settings, extractor=extractor),
        auto_create_tables=True,
    )
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                r1 = await client.post("/demo/seed")
                assert r1.status_code == 200
                by_sc_1 = {item["scenario"]: item for item in r1.json()["seeded"]}
                assert by_sc_1["valid"]["status"] == "failed"

                should_fail["flag"] = False
                r2 = await client.post("/demo/seed")
                assert r2.status_code == 200
                by_sc_2 = {item["scenario"]: item for item in r2.json()["seeded"]}
                assert by_sc_2["valid"]["status"] == "processed"
                assert by_sc_2["valid"]["idempotent_replay"] is False
                assert by_sc_2["valid"]["document_id"] == by_sc_1["valid"]["document_id"]
                assert by_sc_2["prompt_injection"]["idempotent_replay"] is True

                # Direct PDF upload with retry=true recovers a failed document in place.
                should_fail["flag"] = True
                pdf_bytes = _make_pdf_bytes(1, "Invoice KZ-RETRY-001 Total 112 KZT")
                up1 = await client.post(
                    "/documents?sync=true&retry=true",
                    files={"file": ("KZ_RETRY_001.pdf", pdf_bytes, "application/pdf")},
                )
                assert up1.status_code == 201
                doc_id = up1.json()["document_id"]
                assert up1.json()["status"] == "failed"

                should_fail["flag"] = False
                up2 = await client.post(
                    "/documents?sync=true&retry=true",
                    files={"file": ("KZ_RETRY_001.pdf", pdf_bytes, "application/pdf")},
                )
                assert up2.status_code in (200, 201)
                assert up2.json()["document_id"] == doc_id
                assert up2.json()["status"] == "processed"
                assert up2.json()["idempotent_replay"] is False
    finally:
        mock_http.close()


def test_alembic_0006_rate_limit_events_round_trip_sqlite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from alembic import command

    db_file = tmp_path / "alembic_0006.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    sync_url = f"sqlite:///{db_file.as_posix()}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", async_url)
    monkeypatch.setenv("DATABASE_URL", async_url)

    command.upgrade(cfg, "head")
    eng = create_engine(sync_url)
    try:
        assert "rate_limit_events" in inspect(eng).get_table_names()
    finally:
        eng.dispose()

    command.downgrade(cfg, "0005_document_chunks_pgvector")
    eng = create_engine(sync_url)
    try:
        assert "rate_limit_events" not in inspect(eng).get_table_names()
    finally:
        eng.dispose()

    command.upgrade(cfg, "head")
    eng = create_engine(sync_url)
    try:
        assert "rate_limit_events" in inspect(eng).get_table_names()
    finally:
        eng.dispose()


@pytest.mark.asyncio
async def test_delete_document_endpoint_and_cross_instance_db_rate_limiter(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "shared_serverless.db"
    db_url = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        database_url=db_url,
        rag_enabled=False,
        rate_limit_enabled=True,
        rate_limit_uploads_per_hour=1,
        rate_limit_qa_per_hour=1,
    )

    def _mock_ollama(request: httpx.Request) -> httpx.Response:
        payload = {
            "invoice_number": "DEL-001",
            "invoice_date": "2026-02-10",
            "delivery_date": "2026-02-09",
            "due_date": "2026-02-20",
            "currency": "KZT",
            "supplier": {
                "name": "TOO Delete Test",
                "bin_iin": "020950823971",
                "iban": None,
                "address": "Almaty",
            },
            "buyer": {
                "name": "TOO Buyer",
                "bin_iin": "190660252032",
                "iban": None,
                "address": "Astana",
            },
            "line_items": [
                {
                    "description": "Service",
                    "quantity": "1",
                    "unit_price": "100.00",
                    "line_total": "100.00",
                }
            ],
            "subtotal": "100.00",
            "vat_mode": "standard_16",
            "vat_amount": "16.00",
            "total_amount": "116.00",
        }
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "message": {"content": json.dumps(payload)},
                "prompt_eval_count": 50,
                "eval_count": 30,
            },
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(_mock_ollama))
    extractor = LLMExtractor(
        settings=settings,
        http_client=mock_http,
        max_attempts=1,
        retry_wait_seconds=0,
    )
    app1 = create_app(
        settings=settings,
        pipeline=InvoicePipeline(settings=settings, extractor=extractor),
        auto_create_tables=True,
    )
    app2 = create_app(
        settings=settings,
        pipeline=InvoicePipeline(settings=settings, extractor=extractor),
        auto_create_tables=False,
    )
    try:
        async with app1.router.lifespan_context(app1), app2.router.lifespan_context(app2):
            async with (
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app1), base_url="http://app1"
                ) as c1,
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app2), base_url="http://app2"
                ) as c2,
            ):
                pdf_bytes = _make_pdf_bytes(1, "Invoice DEL-001 116 KZT")
                up = await c1.post(
                    "/documents?sync=true",
                    files={"file": ("del_001.pdf", pdf_bytes, "application/pdf")},
                    headers={"X-Forwarded-For": "198.51.100.42"},
                )
                assert up.status_code == 201
                doc_id = up.json()["document_id"]

                # Second separate app instance sees the persisted DB quota and returns 429.
                other_pdf = _make_pdf_bytes(1, "Other PDF")
                blocked = await c2.post(
                    "/documents?sync=true",
                    files={"file": ("del_002.pdf", other_pdf, "application/pdf")},
                    headers={"X-Forwarded-For": "198.51.100.42"},
                )
                assert blocked.status_code == 429
                assert int(blocked.headers["retry-after"]) >= 1

                # Detail response exposes structured discrepancies list (no DB migration needed).
                detail = await c2.get(f"/documents/{doc_id}")
                assert detail.status_code == 200
                val_summary = detail.json()["validation_summary"]
                assert val_summary is not None
                assert isinstance(val_summary["discrepancies"], list)

                # Delete document returns 204 and subsequent GET/DELETE return 404.
                deleted = await c2.delete(f"/documents/{doc_id}")
                assert deleted.status_code == 204
                assert (await c2.get(f"/documents/{doc_id}")).status_code == 404
                assert (await c2.delete(f"/documents/{doc_id}")).status_code == 404
    finally:
        mock_http.close()
