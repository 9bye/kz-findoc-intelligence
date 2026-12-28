"""Phase 7 tests: Alembic 0005, chunking/PII, hybrid retrieval, QA grounding & API endpoints."""

import random
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx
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
from invoice_intelligence.parser import ParsedDocument, ParsedPage
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.rag import (
    ContractQAEngine,
    RetrievedChunk,
    chunk_parsed_document,
    hybrid_rank_chunks,
    verify_citation,
)
from invoice_intelligence.rag.qa import _RawQAAnswer, _RawQACitation
from invoice_intelligence.schemas import Invoice, LineItem, Party
from invoice_intelligence.ui.client import ApiClient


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


def _sample_invoice(number: str = "INV-2026-0701") -> Invoice:
    rng = random.Random(701)
    subtotal = Decimal("100000.00")
    vat = Decimal("12000.00")
    return Invoice(
        invoice_number=number,
        invoice_date=date(2026, 9, 10),
        delivery_date=date(2026, 9, 10),
        due_date=date(2026, 9, 25),
        currency="KZT",
        supplier=Party(
            name="ТОО Тест RAG",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        buyer=Party(
            name="АО Клиент Банк",
            bin_iin=generate_valid_kz_bin_iin(rng),
            iban=generate_valid_kz_iban(rng),
        ),
        line_items=[
            LineItem(
                description="Консультация по договору",
                quantity=Decimal("1"),
                unit_price=subtotal,
                line_total=subtotal,
            )
        ],
        subtotal=subtotal,
        vat_mode="standard_12",
        vat_amount=vat,
        total_amount=Decimal("112000.00"),
    )


def _ollama_invoice_handler(inv: Invoice):
    payload = {"message": {"content": inv.model_dump_json()}}

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    return _handler


class _StubEmbedder:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[list[str]] = []

    @property
    def model_name(self) -> str:
        return "stub-embed-4d"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        if self.fail:
            raise RuntimeError("embedding backend down")
        vectors: list[list[float]] = []
        for t in texts:
            tl = t.lower()
            v = [
                1.0 if ("penalty" in tl or "пеня" in tl or "айыппұл" in tl) else 0.1,
                1.0 if ("payment" in tl or "оплат" in tl or "төлем" in tl) else 0.1,
                1.0 if ("force" in tl or "форс" in tl or "major" in tl) else 0.1,
                0.2,
            ]
            vectors.append(v)
        return vectors


def test_alembic_0005_document_chunks_round_trip_sqlite(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "alembic_p7.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    sync_url = f"sqlite:///{db_file.as_posix()}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", async_url)
    monkeypatch.setenv("DATABASE_URL", async_url)

    command.upgrade(cfg, "head")
    eng = create_engine(sync_url)
    try:
        tables = set(inspect(eng).get_table_names())
        assert "document_chunks" in tables
        cols = {c["name"] for c in inspect(eng).get_columns("document_chunks")}
        assert {
            "document_id",
            "chunk_index",
            "page_number",
            "section_heading",
            "content",
            "token_estimate",
            "embedding_model",
            "embedding_dim",
            "embedding_json",
        }.issubset(cols)
    finally:
        eng.dispose()

    command.downgrade(cfg, "0004_hitl_review_audit")
    eng = create_engine(sync_url)
    try:
        assert "document_chunks" not in set(inspect(eng).get_table_names())
    finally:
        eng.dispose()

    command.upgrade(cfg, "head")
    eng = create_engine(sync_url)
    try:
        assert "document_chunks" in set(inspect(eng).get_table_names())
    finally:
        eng.dispose()


def test_chunk_parsed_document_masks_pii_and_preserves_pages() -> None:
    rng = random.Random(42)
    raw_bin = generate_valid_kz_bin_iin(rng)
    raw_iban = generate_valid_kz_iban(rng)
    parsed = ParsedDocument(
        filename="contract.pdf",
        sha256="a" * 64,
        page_count=2,
        text="",
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text=(
                    "1. ПРЕДМЕТ ДОГОВОРА\n\n"
                    f"Заказчик БИН {raw_bin}, ИИК {raw_iban} обязуется принять услуги "
                    "в срок до 31 декабря 2026 года согласно технической спецификации.\n\n"
                    "1.2. Место оказания услуг: город Алматы."
                ),
                char_count=200,
                is_scanned_likely=False,
            ),
            ParsedPage(
                page_number=2,
                text=(
                    "2. ПОРЯДОК РАСЧЕТОВ\n\n"
                    "Оплата производится в течение 30 календарных дней после подписания акта. "
                    "За просрочку оплаты начисляется пеня 0.1% за каждый день."
                ),
                char_count=150,
                is_scanned_likely=False,
            ),
        ],
    )

    chunks = chunk_parsed_document(parsed, chunk_size=220, chunk_overlap=40, mask_pii_enabled=True)
    assert len(chunks) >= 2
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.page_number in (1, 2) for c in chunks)
    joined = "\n".join(c.content for c in chunks)
    assert raw_bin not in joined
    assert raw_iban not in joined
    assert "[KZ_BIN_IIN_1]" in joined
    assert "[KZ_IBAN_1]" in joined
    assert any(c.page_number == 1 and "ПРЕДМЕТ" in (c.section_heading or "") for c in chunks)
    assert any(c.page_number == 2 and "РАСЧЕТОВ" in (c.section_heading or "") for c in chunks)


def test_hybrid_retriever_multilingual_rrf_and_lexical_fallback() -> None:
    chunks = [
        {
            "id": 1,
            "chunk_index": 0,
            "page_number": 1,
            "section_heading": "1. Шарттың құны",
            "content": "Оплата производится в течение 30 дней. Төлем мерзімі 30 күн.",
            "embedding_json": [0.1, 1.0, 0.1, 0.2],
        },
        {
            "id": 2,
            "chunk_index": 1,
            "page_number": 2,
            "section_heading": "2. Ответственность",
            "content": (
                "За задержку сроков начисляется айыппұл (пеня) 0.1% ежедневно, не более 10%."
            ),
            "embedding_json": [1.0, 0.1, 0.1, 0.2],
        },
        {
            "id": 3,
            "chunk_index": 2,
            "page_number": 3,
            "section_heading": "3. Форс-мажор",
            "content": "Обстоятельства непреодолимой силы освобождают стороны от ответственности.",
            "embedding_json": [0.1, 0.1, 1.0, 0.2],
        },
    ]

    ranked_hybrid, mode_hybrid = hybrid_rank_chunks(
        "какой айыппұл за задержку?",
        chunks,
        [1.0, 0.0, 0.0, 0.2],
        top_k=2,
    )
    assert mode_hybrid == "hybrid_sqlite"
    assert ranked_hybrid[0].chunk_index == 1
    assert ranked_hybrid[0].vector_score is not None
    assert ranked_hybrid[0].lexical_score is not None

    ranked_lex, mode_lex = hybrid_rank_chunks(
        "айыппұл",
        chunks,
        None,
        top_k=2,
    )
    assert mode_lex == "lexical_only"
    assert len(ranked_lex) == 1
    assert ranked_lex[0].chunk_index == 1
    assert ranked_lex[0].vector_score is None


def test_qa_engine_grounding_verification_and_refusal_gate() -> None:
    cfg = Settings(_env_file=None, app_env="testing")
    retrieved = [
        RetrievedChunk(
            chunk_id=10,
            chunk_index=3,
            page_number=4,
            section_heading="5. Ответственность",
            content="Пеня составляет 0,1% за каждый день просрочки, но не более 10% от суммы.",
            rrf_score=0.032,
            vector_score=0.89,
            lexical_score=2.4,
        )
    ]

    assert verify_citation("0,1% за каждый день просрочки", retrieved[0].content) is True
    assert verify_citation("выдуманная фраза про миллион долларов", retrieved[0].content) is False

    # Case 1: valid grounded answer
    ok_engine = ContractQAEngine(
        cfg,
        llm_callable=lambda s, u: _RawQAAnswer(
            answered=True,
            answer="Пеня составляет 0,1% в день, максимум 10%.",
            citations=[
                _RawQACitation(
                    chunk_index=3,
                    page_number=4,
                    quote="Пеня составляет 0,1% за каждый день просрочки",
                )
            ],
        ),
    )
    ok_resp = ok_engine.answer_question(
        document_id="doc-1",
        question="Какая пеня?",
        retrieved=retrieved,
        retrieval_mode="hybrid_sqlite",
    )
    assert ok_resp.answered is True
    assert ok_resp.grounding_verified is True
    assert len(ok_resp.citations) == 1
    assert ok_resp.citations[0].page_number == 4

    # Case 2: hallucinated quote / wrong page triggers Refusal Gate
    bad_engine = ContractQAEngine(
        cfg,
        llm_callable=lambda s, u: _RawQAAnswer(
            answered=True,
            answer="Пеня составляет 50%.",
            citations=[
                _RawQACitation(chunk_index=3, page_number=99, quote="Пеня составляет 50%."),
            ],
        ),
    )
    bad_resp = bad_engine.answer_question(
        document_id="doc-1",
        question="Какая пеня?",
        retrieved=retrieved,
        retrieval_mode="hybrid_sqlite",
    )
    assert bad_resp.answered is False
    assert bad_resp.grounding_verified is False
    assert bad_resp.citations == []

    # Case 3: honest refusal by model
    refuse_engine = ContractQAEngine(
        cfg,
        llm_callable=lambda s, u: _RawQAAnswer(
            answered=False,
            answer="В договоре не указана ставка неустойки для субподрядчиков.",
            citations=[],
        ),
    )
    refuse_resp = refuse_engine.answer_question(
        document_id="doc-1",
        question="Какая ставка для субподрядчиков?",
        retrieved=retrieved,
        retrieval_mode="hybrid_sqlite",
    )
    assert refuse_resp.answered is False
    assert refuse_resp.grounding_verified is True
    assert refuse_resp.citations == []


def test_rag_api_end_to_end_reprocess_and_graceful_degradation(tmp_path: Path) -> None:
    db_path = tmp_path / "rag_api.db"
    settings = Settings(
        _env_file=None,
        app_env="testing",
        llm_provider="local",
        ollama_model="qwen3:4b-instruct-2507-q4_K_M",
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
        rag_enabled=True,
    )
    inv = _sample_invoice()
    mock_http = httpx.Client(transport=httpx.MockTransport(_ollama_invoice_handler(inv)))
    extractor = LLMExtractor(
        settings=settings,
        http_client=mock_http,
        max_attempts=1,
        retry_wait_seconds=0,
    )
    pipeline = InvoicePipeline(settings=settings, extractor=extractor)
    stub_embedder = _StubEmbedder(fail=False)

    def _qa_stub(system_prompt: str, user_prompt: str) -> _RawQAAnswer:
        assert "<DOCUMENT_CHUNKS>" in user_prompt
        return _RawQAAnswer(
            answered=True,
            answer="Payment is due in 30 days and late penalty is 0.1% per day.",
            citations=[
                _RawQACitation(
                    chunk_index=0,
                    page_number=1,
                    quote="penalty is 0.1% per day",
                )
            ],
        )

    qa_engine = ContractQAEngine(settings, llm_callable=_qa_stub)
    app = create_app(
        settings=settings,
        pipeline=pipeline,
        auto_create_tables=True,
        embedder=stub_embedder,
        qa_engine=qa_engine,
    )
    pdf_bytes = _make_pdf_bytes(
        [
            "INVOICE INV-2026-0701",
            "Payment terms: net 30 calendar days from invoice date.",
            "Late payment penalty is 0.1% per day up to 10% maximum.",
            "Total amount: 112000.00 KZT",
        ]
    )

    try:
        with TestClient(app) as client:
            assert app.version == "1.0.0"

            up = client.post(
                "/documents?sync=true",
                files={"file": ("contract_qa.pdf", pdf_bytes, "application/pdf")},
            )
            assert up.status_code == 201
            doc_id = up.json()["document_id"]
            assert up.json()["status"] == "processed"

            chunks_resp = client.get(f"/documents/{doc_id}/chunks")
            assert chunks_resp.status_code == 200
            cdata = chunks_resp.json()
            assert cdata["total_chunks"] >= 1
            assert cdata["has_embeddings"] is True

            # Force reprocess replaces chunks cleanly without duplicate key errors.
            reproc = client.post(
                "/documents?sync=true&force_reprocess=true",
                files={"file": ("contract_qa.pdf", pdf_bytes, "application/pdf")},
            )
            assert reproc.status_code == 201
            chunks_after = client.get(f"/documents/{doc_id}/chunks").json()
            assert chunks_after["total_chunks"] == cdata["total_chunks"]

            # Valid Q&A
            qa_resp = client.post(
                f"/documents/{doc_id}/qa",
                json={"question": "What is the late payment penalty?", "top_k": 3},
            )
            assert qa_resp.status_code == 200
            qdata = qa_resp.json()
            assert qdata["answered"] is True
            assert qdata["grounding_verified"] is True
            assert qdata["retrieval_mode"] == "hybrid_sqlite"
            assert qdata["citations"][0]["page_number"] == 1

            # Validation and error paths
            assert (
                client.post(
                    "/documents/missing-id/qa",
                    json={"question": "What is the penalty?"},
                ).status_code
                == 404
            )
            assert (
                client.post(
                    f"/documents/{doc_id}/qa",
                    json={"question": "   "},
                ).status_code
                == 422
            )

            # ApiClient wrapper round-trip
            api = ApiClient(client=client)
            via_client = api.ask_document_qa(doc_id, "What is the penalty?", top_k=3)
            assert via_client["answered"] is True
            assert api.get_document_chunks(doc_id)["total_chunks"] >= 1
    finally:
        mock_http.close()

    # Graceful degradation: embedder crashes -> upload STILL succeeds, lexical_only Q&A works.
    db_path_deg = tmp_path / "rag_deg.db"
    settings_deg = settings.model_copy(
        update={"database_url": f"sqlite+aiosqlite:///{db_path_deg.as_posix()}"}
    )
    mock_http_deg = httpx.Client(transport=httpx.MockTransport(_ollama_invoice_handler(inv)))
    extractor_deg = LLMExtractor(
        settings=settings_deg,
        http_client=mock_http_deg,
        max_attempts=1,
        retry_wait_seconds=0,
    )
    app_deg = create_app(
        settings=settings_deg,
        pipeline=InvoicePipeline(settings=settings_deg, extractor=extractor_deg),
        auto_create_tables=True,
        embedder=_StubEmbedder(fail=True),
        qa_engine=ContractQAEngine(settings_deg, llm_callable=_qa_stub),
    )
    try:
        with TestClient(app_deg) as client:
            up_deg = client.post(
                "/documents?sync=true",
                files={"file": ("contract_qa.pdf", pdf_bytes, "application/pdf")},
            )
            assert up_deg.status_code == 201
            assert up_deg.json()["status"] == "processed"
            doc_id_deg = up_deg.json()["document_id"]

            chunks_deg = client.get(f"/documents/{doc_id_deg}/chunks").json()
            assert chunks_deg["total_chunks"] >= 1
            assert chunks_deg["has_embeddings"] is False

            qa_deg = client.post(
                f"/documents/{doc_id_deg}/qa",
                json={"question": "What is the late payment penalty?"},
            )
            assert qa_deg.status_code == 200
            assert qa_deg.json()["retrieval_mode"] == "lexical_only"
            assert qa_deg.json()["answered"] is True

            # Unprocessed / non-indexed scanned doc returns 409 on Q&A
            scan_pdf = _make_pdf_bytes([])
            scan_up = client.post(
                "/documents?sync=true",
                files={"file": ("empty_scan.pdf", scan_pdf, "application/pdf")},
            )
            assert scan_up.json()["status"] == "scanned_needs_ocr"
            scan_qa = client.post(
                f"/documents/{scan_up.json()['document_id']}/qa",
                json={"question": "What is the penalty?"},
            )
            assert scan_qa.status_code == 409
    finally:
        mock_http_deg.close()


def test_ollama_embedder_unloads_vram_on_last_batch(monkeypatch) -> None:
    calls: list[dict] = []

    def _fake_post(url: str, json: dict, timeout: float):
        calls.append({"url": url, "json": json})
        n = len(json["input"])
        return httpx.Response(
            200,
            json={"embeddings": [[0.1, 0.2]] * n},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr("invoice_intelligence.rag.embedder.httpx.post", _fake_post)
    from invoice_intelligence.rag import OllamaEmbeddingProvider

    provider = OllamaEmbeddingProvider(
        base_url="http://localhost:11434",
        model="bge-m3",
        batch_size=2,
        unload_after_batch=True,
    )
    vecs = provider.embed_texts(["a", "b", "c"])
    assert len(vecs) == 3
    assert len(calls) == 2
    assert calls[0]["json"]["keep_alive"] == "2m"
    assert calls[1]["json"]["keep_alive"] == 0
