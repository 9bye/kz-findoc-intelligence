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
from invoice_intelligence.rag.embedder import OpenAIEmbeddingProvider, build_embedding_provider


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
    assert "INVOICE_API_URL: http://api:8000" in compose_prod
    assert "RATE_LIMIT_ENABLED" in compose_prod
    assert "127.0.0.1:8000:8000" in compose_prod

    caddyfile = (repo_root / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    assert "reverse_proxy api:8000" in caddyfile
    assert "reverse_proxy ui:8501" in caddyfile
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
