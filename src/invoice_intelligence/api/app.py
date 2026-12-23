"""Async FastAPI application for uploading, processing, and validating PDF invoices."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import anyio
from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)

from invoice_intelligence.api.schemas import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentReportResponse,
    DocumentSummaryResponse,
    DocumentUploadResponse,
    ExtractionRunResponse,
    GuardrailSummaryResponse,
    HealthResponse,
    ValidationSummaryResponse,
)
from invoice_intelligence.config import Settings
from invoice_intelligence.db.models import DocumentRecord
from invoice_intelligence.db.repository import DocumentRepository
from invoice_intelligence.db.session import create_engine_and_sessionmaker, init_db
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.parser import parse_pdf
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.validator import Discrepancy, DiscrepancyReport

logger = logging.getLogger("invoice_intelligence.api")


def _to_summary(record: DocumentRecord) -> DocumentSummaryResponse:
    return DocumentSummaryResponse(
        document_id=record.id,
        filename=record.filename,
        content_sha256=record.content_sha256,
        status=record.status,
        invoice_number=record.invoice_number,
        invoice_date=record.invoice_date,
        currency=record.currency,
        supplier_name=record.supplier_name,
        total_amount=record.total_amount,
        is_valid=record.validation.is_valid if record.validation is not None else None,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _to_detail(record: DocumentRecord) -> DocumentDetailResponse:
    val_summary = None
    if record.validation is not None:
        val_summary = ValidationSummaryResponse(
            is_valid=record.validation.is_valid,
            discrepancy_count=record.validation.discrepancy_count,
            human_readable=record.validation.human_readable,
        )
    return DocumentDetailResponse(
        document_id=record.id,
        filename=record.filename,
        content_sha256=record.content_sha256,
        status=record.status,
        page_count=record.page_count,
        is_scanned_likely=record.is_scanned_likely,
        guardrail=GuardrailSummaryResponse(
            is_safe=record.guardrail_is_safe,
            risk_level=record.guardrail_risk_level,
            findings=record.guardrail_findings_json or [],
        ),
        pii_counts=record.pii_counts_json or {},
        invoice=record.extracted_invoice_json,
        validation_summary=val_summary,
        extraction_runs=[
            ExtractionRunResponse(
                provider=run.provider,
                model=run.model,
                latency_ms=run.latency_ms,
                prompt_tokens=run.prompt_tokens,
                completion_tokens=run.completion_tokens,
                estimated_cost_usd=run.estimated_cost_usd,
                attempts=run.attempts,
                created_at=run.created_at,
            )
            for run in record.extraction_runs
        ],
        error_message=record.error_message,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


async def _process_and_persist(
    app: FastAPI,
    doc_id: str,
    raw_bytes: bytes,
    filename: str,
) -> DocumentRecord:
    """Execute the InvoicePipeline in a worker thread and persist results atomically."""
    repo: DocumentRepository = app.state.repository
    session_factory = app.state.session_factory
    pipeline: InvoicePipeline = app.state.pipeline

    async with session_factory() as session:
        await repo.mark_status(session, doc_id, "processing")

    try:
        result = await anyio.to_thread.run_sync(
            lambda: pipeline.process_pdf(raw_bytes, filename=filename)
        )
    except Exception as exc:
        logger.exception("Pipeline failed unexpectedly for document_id=%s", doc_id)
        async with session_factory() as session:
            await repo.mark_status(session, doc_id, "failed", error_message=str(exc))
            loaded = await repo.get_by_id(session, doc_id)
            if loaded is None:  # pragma: no cover - defensive guard
                raise RuntimeError(f"Document {doc_id} missing after failure update") from exc
            return loaded

    async with session_factory() as session:
        saved = await repo.save_pipeline_result(session, doc_id, result)
    logger.info(
        "Processed document_id=%s filename=%s status=%s",
        doc_id,
        filename,
        saved.status,
    )
    return saved


def create_app(
    settings: Settings | None = None,
    pipeline: InvoicePipeline | None = None,
    auto_create_tables: bool = False,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    runtime_settings = settings or Settings()
    runtime_pipeline = pipeline or InvoicePipeline(
        settings=runtime_settings,
        extractor=LLMExtractor(settings=runtime_settings),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine, session_factory = create_engine_and_sessionmaker(runtime_settings.database_url)
        app.state.settings = runtime_settings
        app.state.pipeline = runtime_pipeline
        app.state.repository = DocumentRepository()
        app.state.engine = engine
        app.state.session_factory = session_factory
        if auto_create_tables:
            await init_db(engine)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title="Automated Invoice & Contract Intelligence Engine",
        version="0.4.0",
        description=(
            "Async PDF invoice processing API for Kazakhstan FinTech: "
            "pypdf parsing, prompt-injection guardrails, PII masking, "
            "dual-provider LLM extraction, deterministic compliance validation, "
            "and PostgreSQL persistence."
        ),
        lifespan=lifespan,
    )

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health(request: Request) -> HealthResponse:
        cfg: Settings = request.app.state.settings
        active_model = (
            cfg.ollama_model if cfg.llm_provider == "local" else cfg.openai_model
        )
        return HealthResponse(
            status="ok",
            provider=cfg.llm_provider,
            model=active_model,
            app_env=cfg.app_env,
        )

    @app.post("/documents", response_model=DocumentUploadResponse, tags=["documents"])
    async def upload_document(
        request: Request,
        response: Response,
        background_tasks: BackgroundTasks,
        file: Annotated[UploadFile, File(description="PDF invoice file to process")],
        sync: Annotated[
            bool,
            Query(description="Process inline instead of queuing in BackgroundTasks"),
        ] = False,
    ) -> DocumentUploadResponse:
        cfg: Settings = request.app.state.settings
        repo: DocumentRepository = request.app.state.repository
        session_factory = request.app.state.session_factory

        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        if len(raw_bytes) > cfg.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum size of {cfg.max_upload_bytes} bytes.",
            )
        if not raw_bytes.lstrip().startswith(b"%PDF"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only valid PDF files (%PDF header) are supported.",
            )

        filename = file.filename or "upload.pdf"
        try:
            parsed = await anyio.to_thread.run_sync(
                lambda: parse_pdf(raw_bytes, filename=filename)
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to parse PDF: {exc}",
            ) from exc

        async with session_factory() as session:
            existing = await repo.get_by_sha256(session, parsed.sha256)
            if existing is not None:
                response.status_code = status.HTTP_200_OK
                logger.info(
                    "Idempotent replay document_id=%s sha256=%s",
                    existing.id,
                    parsed.sha256[:12],
                )
                return DocumentUploadResponse(
                    document_id=existing.id,
                    filename=existing.filename,
                    content_sha256=existing.content_sha256,
                    status=existing.status,
                    idempotent_replay=True,
                    page_count=existing.page_count,
                    is_scanned_likely=existing.is_scanned_likely,
                )

            if parsed.is_scanned_likely:
                record = await repo.create_document(
                    session,
                    filename=filename,
                    content_sha256=parsed.sha256,
                    page_count=parsed.page_count,
                    is_scanned_likely=True,
                    status="scanned_needs_ocr",
                )
                response.status_code = (
                    status.HTTP_201_CREATED if sync else status.HTTP_202_ACCEPTED
                )
                return DocumentUploadResponse(
                    document_id=record.id,
                    filename=record.filename,
                    content_sha256=record.content_sha256,
                    status=record.status,
                    idempotent_replay=False,
                    page_count=record.page_count,
                    is_scanned_likely=True,
                )

            record = await repo.create_document(
                session,
                filename=filename,
                content_sha256=parsed.sha256,
                page_count=parsed.page_count,
                is_scanned_likely=False,
                status="pending",
            )

        if sync:
            final_record = await _process_and_persist(
                request.app, record.id, raw_bytes, filename
            )
            response.status_code = status.HTTP_201_CREATED
            return DocumentUploadResponse(
                document_id=final_record.id,
                filename=final_record.filename,
                content_sha256=final_record.content_sha256,
                status=final_record.status,
                idempotent_replay=False,
                page_count=final_record.page_count,
                is_scanned_likely=final_record.is_scanned_likely,
            )

        background_tasks.add_task(
            _process_and_persist,
            request.app,
            record.id,
            raw_bytes,
            filename,
        )
        response.status_code = status.HTTP_202_ACCEPTED
        return DocumentUploadResponse(
            document_id=record.id,
            filename=record.filename,
            content_sha256=record.content_sha256,
            status="pending",
            idempotent_replay=False,
            page_count=record.page_count,
            is_scanned_likely=record.is_scanned_likely,
        )

    @app.get("/documents", response_model=DocumentListResponse, tags=["documents"])
    async def list_documents(
        request: Request,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
        doc_status: Annotated[str | None, Query(alias="status")] = None,
    ) -> DocumentListResponse:
        repo: DocumentRepository = request.app.state.repository
        session_factory = request.app.state.session_factory
        async with session_factory() as session:
            rows, total = await repo.list_documents(
                session,
                limit=limit,
                offset=offset,
                status=doc_status,
            )
        return DocumentListResponse(total=total, items=[_to_summary(row) for row in rows])

    @app.get(
        "/documents/{document_id}",
        response_model=DocumentDetailResponse,
        tags=["documents"],
    )
    async def get_document(request: Request, document_id: str) -> DocumentDetailResponse:
        repo: DocumentRepository = request.app.state.repository
        session_factory = request.app.state.session_factory
        async with session_factory() as session:
            record = await repo.get_by_id(session, document_id)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )
        return _to_detail(record)

    @app.get(
        "/documents/{document_id}/report",
        response_model=DocumentReportResponse,
        tags=["documents"],
    )
    async def get_document_report(
        request: Request, document_id: str
    ) -> DocumentReportResponse:
        repo: DocumentRepository = request.app.state.repository
        session_factory = request.app.state.session_factory
        async with session_factory() as session:
            record = await repo.get_by_id(session, document_id)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )
        if record.validation is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Validation report unavailable while document status is '{record.status}'.",
            )
        report = DiscrepancyReport(
            invoice_number=record.invoice_number or "UNKNOWN",
            content_sha256=record.content_sha256,
            is_valid=record.validation.is_valid,
            discrepancies=[
                Discrepancy.model_validate(item) for item in record.validation.discrepancies_json
            ],
        )
        return DocumentReportResponse(
            document_id=record.id,
            status=record.status,
            report=report,
            human_readable=record.validation.human_readable,
        )

    return app
