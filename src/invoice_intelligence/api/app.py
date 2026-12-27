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
from fastapi.responses import JSONResponse

from invoice_intelligence.api.schemas import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentReportResponse,
    DocumentReviewRequest,
    DocumentSummaryResponse,
    DocumentUploadResponse,
    ExtractionRunResponse,
    GuardrailSummaryResponse,
    HealthResponse,
    MetricsSummaryResponse,
    ValidationSummaryResponse,
)
from invoice_intelligence.config import Settings
from invoice_intelligence.db.models import DocumentRecord
from invoice_intelligence.db.repository import DocumentRepository
from invoice_intelligence.db.session import create_engine_and_sessionmaker, init_db
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.parser import ParsedDocument, apply_ocr_to_parsed, parse_pdf
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.validator import Discrepancy, DiscrepancyReport

logger = logging.getLogger("invoice_intelligence.api")

_ERR_INVALID_PDF = "Invalid or unreadable PDF file."
_ERR_EXTRACTION_FAILED = "Invoice extraction failed."
_ERR_PERSISTENCE_FAILED = "Failed to save processing results."
_ERR_PROCESSING_FAILED = "Document processing failed."
_ERR_INTERNAL = "Internal server error."
_RETRYABLE_STATUSES = ("failed", "scanned_needs_ocr")
_REPROCESSABLE_STATUSES = ("processed", "failed", "scanned_needs_ocr")


def _to_summary(record: DocumentRecord) -> DocumentSummaryResponse:
    return DocumentSummaryResponse(
        document_id=record.id,
        filename=record.filename,
        content_sha256=record.content_sha256,
        status=record.status,
        document_type=record.document_type,
        review_status=record.review_status,
        human_review_decision=record.human_review_decision,
        reviewed_by=record.reviewed_by,
        reviewed_at=record.reviewed_at,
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
    current_run = next(
        (r for r in reversed(record.extraction_runs) if getattr(r, "is_current", True)),
        None,
    )
    return DocumentDetailResponse(
        document_id=record.id,
        filename=record.filename,
        content_sha256=record.content_sha256,
        status=record.status,
        document_type=record.document_type,
        review_status=record.review_status,
        human_review_decision=record.human_review_decision,
        reviewed_by=record.reviewed_by,
        reviewed_at=record.reviewed_at,
        review_notes=record.review_notes,
        human_overrides=record.human_overrides_json,
        page_count=record.page_count,
        is_scanned_likely=record.is_scanned_likely,
        scanned_page_numbers=list(record.scanned_pages_json or []),
        ocr_applied=bool(record.ocr_applied),
        ocr_pages=list(record.ocr_pages_json or []),
        guardrail=GuardrailSummaryResponse(
            is_safe=record.guardrail_is_safe,
            risk_level=record.guardrail_risk_level,
            findings=record.guardrail_findings_json or [],
        ),
        pii_counts=record.pii_counts_json or {},
        invoice=record.extracted_invoice_json,
        extracted=record.extracted_invoice_json,
        evidence=current_run.evidence_json if current_run is not None else None,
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
                run_version=run.run_version,
                pipeline_version=run.pipeline_version,
                is_current=run.is_current,
                ocr_engine=run.ocr_engine,
                ocr_dpi=run.ocr_dpi,
                ocr_latency_ms=run.ocr_latency_ms,
                ocr_avg_confidence=run.ocr_avg_confidence,
                created_at=run.created_at,
            )
            for run in record.extraction_runs
        ],
        error_message=record.error_message,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _to_upload_response(
    record: DocumentRecord,
    *,
    idempotent_replay: bool,
) -> DocumentUploadResponse:
    return DocumentUploadResponse(
        document_id=record.id,
        filename=record.filename,
        content_sha256=record.content_sha256,
        status=record.status,
        document_type=record.document_type,
        review_status=record.review_status,
        idempotent_replay=idempotent_replay,
        page_count=record.page_count,
        is_scanned_likely=record.is_scanned_likely,
        scanned_page_numbers=list(record.scanned_pages_json or []),
        ocr_applied=bool(record.ocr_applied),
        ocr_pages=list(record.ocr_pages_json or []),
    )


async def _mark_failed_in_new_session(
    app: FastAPI,
    doc_id: str,
    safe_message: str,
) -> DocumentRecord:
    """Persist ``failed`` status in a fresh transaction after rollback or worker failure."""
    repo: DocumentRepository = app.state.repository
    session_factory = app.state.session_factory
    async with session_factory() as err_session:
        await repo.mark_status(err_session, doc_id, "failed", error_message=safe_message)
        loaded = await repo.get_by_id(err_session, doc_id)
        if loaded is None:  # pragma: no cover - defensive guard
            raise RuntimeError(f"Document {doc_id} missing after failure update")
        return loaded


async def _process_and_persist(
    app: FastAPI,
    doc_id: str,
    parsed: ParsedDocument,
    raw_bytes: bytes | None = None,
) -> DocumentRecord:
    """Apply deferred OCR (if enabled), execute InvoicePipeline, and persist atomically."""
    repo: DocumentRepository = app.state.repository
    session_factory = app.state.session_factory
    pipeline: InvoicePipeline = app.state.pipeline

    async with session_factory() as session:
        await repo.mark_status(session, doc_id, "processing")

    try:
        def _run_sync():
            effective = parsed
            if (
                raw_bytes is not None
                and pipeline.ocr_engine is not None
                and effective.scanned_page_numbers
            ):
                effective = apply_ocr_to_parsed(effective, raw_bytes, pipeline.ocr_engine)
            return pipeline.process_parsed(effective)

        result = await anyio.to_thread.run_sync(_run_sync)
    except Exception as exc:
        logger.error("Pipeline error document_id=%s error_type=%s", doc_id, type(exc).__name__)
        return await _mark_failed_in_new_session(app, doc_id, _ERR_PROCESSING_FAILED)

    safe_error: str | None = _ERR_EXTRACTION_FAILED if result.status == "failed" else None
    try:
        async with session_factory() as session:
            saved = await repo.save_pipeline_result(
                session,
                doc_id,
                result,
                error_message=safe_error,
            )
    except Exception as exc:
        # save_pipeline_result rolls back its own session; mark failed in a separate transaction
        # so documents never remain stuck in 'processing' and raw DB errors never leak.
        logger.error("Persistence error document_id=%s error_type=%s", doc_id, type(exc).__name__)
        return await _mark_failed_in_new_session(app, doc_id, _ERR_PERSISTENCE_FAILED)

    logger.info("Processed document_id=%s status=%s", doc_id, saved.status)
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
        version="0.9.0",
        description=(
            "Async PDF invoice processing API for Kazakhstan FinTech: "
            "pypdf parsing, prompt-injection guardrails, PII masking, "
            "dual-provider LLM extraction, deterministic compliance validation, "
            "and PostgreSQL persistence."
        ),
        lifespan=lifespan,
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unhandled API error path=%s error_type=%s",
            request.url.path,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": _ERR_INTERNAL},
        )

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health(request: Request) -> HealthResponse:
        cfg: Settings = request.app.state.settings
        active_model = cfg.ollama_model if cfg.llm_provider == "local" else cfg.openai_model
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
        retry: Annotated[
            bool,
            Query(description="Re-queue processing if an existing document is failed/scanned"),
        ] = False,
        force_reprocess: Annotated[
            bool,
            Query(description="Create a new versioned extraction run even if already processed"),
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

        filename = (file.filename or "upload.pdf").replace("\r", "").replace("\n", "")[:255]
        # Parse fast pypdf text layer ONLY before SHA-256 idempotency check (zero blocking OCR).
        try:
            parsed = await anyio.to_thread.run_sync(
                lambda: parse_pdf(raw_bytes, filename=filename, ocr_engine=None)
            )
        except Exception as exc:
            logger.warning("PDF parse failed error_type=%s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=_ERR_INVALID_PDF,
            ) from exc

        active_ocr = request.app.state.pipeline.ocr_engine
        needs_scan_only = parsed.is_scanned_likely and active_ocr is None
        initial_status = "scanned_needs_ocr" if needs_scan_only else "pending"
        async with session_factory() as session:
            record, created = await repo.create_or_get_by_sha256(
                session,
                filename=filename,
                content_sha256=parsed.sha256,
                page_count=parsed.page_count,
                is_scanned_likely=parsed.is_scanned_likely,
                scanned_page_numbers=parsed.scanned_page_numbers,
                status=initial_status,
            )

            if not created:
                can_reprocess = force_reprocess and record.status in _REPROCESSABLE_STATUSES
                can_retry = retry and record.status in _RETRYABLE_STATUSES
                if (can_reprocess or can_retry) and not needs_scan_only:
                    allowed = _REPROCESSABLE_STATUSES if can_reprocess else _RETRYABLE_STATUSES
                    claimed = await repo.claim_retry(session, record.id, allowed)
                    if claimed:
                        logger.info(
                            "Reprocess claimed document_id=%s sha256=%s force=%s",
                            record.id,
                            parsed.sha256[:12],
                            can_reprocess,
                        )
                        record = await repo.get_by_id(session, record.id) or record
                    else:
                        reloaded = await repo.get_by_id(session, record.id) or record
                        response.status_code = status.HTTP_200_OK
                        return _to_upload_response(reloaded, idempotent_replay=True)
                else:
                    response.status_code = status.HTTP_200_OK
                    logger.info(
                        "Idempotent replay document_id=%s sha256=%s status=%s",
                        record.id,
                        parsed.sha256[:12],
                        record.status,
                    )
                    return _to_upload_response(record, idempotent_replay=True)

        if needs_scan_only:
            response.status_code = status.HTTP_201_CREATED if sync else status.HTTP_202_ACCEPTED
            return _to_upload_response(record, idempotent_replay=False)

        if sync:
            final_record = await _process_and_persist(request.app, record.id, parsed, raw_bytes)
            response.status_code = status.HTTP_201_CREATED
            return _to_upload_response(final_record, idempotent_replay=False)

        background_tasks.add_task(_process_and_persist, request.app, record.id, parsed, raw_bytes)
        response.status_code = status.HTTP_202_ACCEPTED
        return _to_upload_response(record, idempotent_replay=False)

    @app.get("/documents", response_model=DocumentListResponse, tags=["documents"])
    async def list_documents(
        request: Request,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
        doc_status: Annotated[str | None, Query(alias="status")] = None,
        review_status: Annotated[str | None, Query()] = None,
        document_type: Annotated[str | None, Query()] = None,
    ) -> DocumentListResponse:
        repo: DocumentRepository = request.app.state.repository
        session_factory = request.app.state.session_factory
        async with session_factory() as session:
            rows, total = await repo.list_documents(
                session,
                limit=limit,
                offset=offset,
                status=doc_status,
                review_status=review_status,
                document_type=document_type,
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

    @app.patch(
        "/documents/{document_id}/review",
        response_model=DocumentDetailResponse,
        tags=["documents"],
    )
    async def review_document(
        request: Request,
        document_id: str,
        payload: DocumentReviewRequest,
    ) -> DocumentDetailResponse:
        repo: DocumentRepository = request.app.state.repository
        session_factory = request.app.state.session_factory
        async with session_factory() as session:
            existing = await repo.get_by_id(session, document_id)
            if existing is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Document '{document_id}' not found.",
                )
            if existing.status in ("pending", "processing"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Cannot review document while status is '{existing.status}'.",
                )
            overrides_dict = (
                payload.overrides.model_dump(exclude_unset=True)
                if payload.overrides is not None
                else None
            )
            updated = await repo.record_human_review(
                session,
                document_id,
                decision=payload.decision,
                reviewer=payload.reviewer,
                notes=payload.notes,
                overrides=overrides_dict,
            )
        if updated is None:  # pragma: no cover - defensive guard
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )
        logger.info(
            "Human review saved document_id=%s decision=%s override_keys=%s",
            document_id,
            payload.decision,
            sorted(overrides_dict.keys()) if overrides_dict else [],
        )
        return _to_detail(updated)

    @app.get("/metrics/summary", response_model=MetricsSummaryResponse, tags=["metrics"])
    async def metrics_summary(request: Request) -> MetricsSummaryResponse:
        repo: DocumentRepository = request.app.state.repository
        session_factory = request.app.state.session_factory
        async with session_factory() as session:
            summary = await repo.get_metrics_summary(session)
        return MetricsSummaryResponse(**summary)

    @app.get(
        "/documents/{document_id}/report",
        response_model=DocumentReportResponse,
        tags=["documents"],
    )
    async def get_document_report(request: Request, document_id: str) -> DocumentReportResponse:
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
