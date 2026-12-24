"""Repository for atomic persistence of documents, items, validations, and LLM runs."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from invoice_intelligence.db.models import (
    DocumentRecord,
    ExtractionRunRecord,
    LineItemRecord,
    ValidationRecord,
)
from invoice_intelligence.pipeline import PipelineResult


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _truncate_filename(filename: str, max_len: int = 255) -> str:
    cleaned = filename.replace("\r", "").replace("\n", "").strip() or "document.pdf"
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[:max_len]


def _document_load_options():
    return (
        selectinload(DocumentRecord.line_items),
        selectinload(DocumentRecord.validation),
        selectinload(DocumentRecord.extraction_runs),
    )


class DocumentRepository:
    """Async data-access helper encapsulating document queries and atomic writes."""

    async def get_by_id(self, session: AsyncSession, doc_id: str) -> DocumentRecord | None:
        """Fetch a single document with its related line items, validation, and runs."""
        stmt = (
            select(DocumentRecord)
            .where(DocumentRecord.id == doc_id)
            .options(*_document_load_options())
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_sha256(
        self, session: AsyncSession, content_sha256: str
    ) -> DocumentRecord | None:
        """Fetch an existing document by its SHA-256 content digest for idempotency."""
        stmt = (
            select(DocumentRecord)
            .where(DocumentRecord.content_sha256 == content_sha256)
            .options(*_document_load_options())
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_documents(
        self,
        session: AsyncSession,
        limit: int = 50,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list[DocumentRecord], int]:
        """List documents ordered by newest first with optional status filtering."""
        base_filter = []
        if status:
            base_filter.append(DocumentRecord.status == status)

        count_stmt = select(func.count(DocumentRecord.id)).where(*base_filter)
        total = int((await session.execute(count_stmt)).scalar_one())

        stmt = (
            select(DocumentRecord)
            .where(*base_filter)
            .order_by(DocumentRecord.created_at.desc(), DocumentRecord.id.desc())
            .limit(limit)
            .offset(offset)
            .options(selectinload(DocumentRecord.validation))
        )
        rows = list((await session.execute(stmt)).scalars().all())
        return rows, total

    async def create_or_get_by_sha256(
        self,
        session: AsyncSession,
        *,
        filename: str,
        content_sha256: str,
        page_count: int,
        is_scanned_likely: bool,
        scanned_page_numbers: list[int] | None = None,
        status: str = "pending",
    ) -> tuple[DocumentRecord, bool]:
        """Atomically insert a document or return the existing row on SHA-256 conflict.

        Uses dialect-specific ``ON CONFLICT DO NOTHING`` (PostgreSQL & SQLite) with
        ``IntegrityError`` rollback fallback so concurrent identical uploads never fail
        with HTTP 500.

        Returns ``(record, created)`` where ``created`` is True only for the winning insert.
        """
        safe_name = _truncate_filename(filename, 255)
        scanned_pages = list(scanned_page_numbers or [])
        dialect = session.get_bind().dialect.name

        for _ in range(3):
            now = _utcnow()
            values = {
                "id": str(uuid4()),
                "filename": safe_name,
                "content_sha256": content_sha256,
                "page_count": page_count,
                "is_scanned_likely": is_scanned_likely,
                "scanned_pages_json": scanned_pages,
                "status": status,
                "created_at": now,
                "updated_at": now,
            }
            try:
                if dialect == "postgresql":
                    stmt = (
                        pg_insert(DocumentRecord)
                        .values(**values)
                        .on_conflict_do_nothing(index_elements=["content_sha256"])
                        .returning(DocumentRecord.id)
                    )
                    inserted_id = (await session.execute(stmt)).scalar_one_or_none()
                elif dialect == "sqlite":
                    stmt = (
                        sqlite_insert(DocumentRecord)
                        .values(**values)
                        .on_conflict_do_nothing(index_elements=["content_sha256"])
                        .returning(DocumentRecord.id)
                    )
                    inserted_id = (await session.execute(stmt)).scalar_one_or_none()
                else:
                    record = DocumentRecord(**values)
                    session.add(record)
                    await session.flush()
                    inserted_id = record.id

                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing = await self.get_by_sha256(session, content_sha256)
                if existing is not None:
                    return existing, False
                continue

            if inserted_id is not None:
                loaded = await self.get_by_id(session, inserted_id)
                if loaded is not None:
                    return loaded, True

            existing = await self.get_by_sha256(session, content_sha256)
            if existing is not None:
                return existing, False

        raise RuntimeError("Failed to atomically create or retrieve document record.")

    async def create_document(
        self,
        session: AsyncSession,
        *,
        filename: str,
        content_sha256: str,
        page_count: int,
        is_scanned_likely: bool,
        scanned_page_numbers: list[int] | None = None,
        status: str = "pending",
    ) -> DocumentRecord:
        """Backward-compatible wrapper returning the created or existing DocumentRecord."""
        record, _ = await self.create_or_get_by_sha256(
            session,
            filename=filename,
            content_sha256=content_sha256,
            page_count=page_count,
            is_scanned_likely=is_scanned_likely,
            scanned_page_numbers=scanned_page_numbers,
            status=status,
        )
        return record

    async def claim_retry(
        self,
        session: AsyncSession,
        doc_id: str,
        allowed_statuses: tuple[str, ...] = ("failed", "scanned_needs_ocr"),
    ) -> bool:
        """Atomically transition a retryable document back to ``pending``."""
        stmt = (
            update(DocumentRecord)
            .where(DocumentRecord.id == doc_id, DocumentRecord.status.in_(allowed_statuses))
            .values(status="pending", error_message=None, updated_at=_utcnow())
        )
        result = await session.execute(stmt)
        await session.commit()
        return (result.rowcount or 0) == 1

    async def claim_reprocess(
        self,
        session: AsyncSession,
        doc_id: str,
        allowed_statuses: tuple[str, ...] = ("processed", "failed", "scanned_needs_ocr"),
    ) -> bool:
        """Atomically transition an existing document to ``pending`` for a new versioned run."""
        return await self.claim_retry(session, doc_id, allowed_statuses=allowed_statuses)

    async def mark_status(
        self,
        session: AsyncSession,
        doc_id: str,
        status: str,
        error_message: str | None = None,
    ) -> None:
        """Update document processing status and optional sanitized error message."""
        stmt = select(DocumentRecord).where(DocumentRecord.id == doc_id)
        record = (await session.execute(stmt)).scalar_one_or_none()
        if record is None:
            return
        record.status = status
        record.error_message = error_message
        record.updated_at = _utcnow()
        await session.commit()

    async def save_pipeline_result(
        self,
        session: AsyncSession,
        doc_id: str,
        result: PipelineResult,
        *,
        error_message: str | None = None,
    ) -> DocumentRecord:
        """Atomically persist a PipelineResult (header, items, validation, run telemetry)."""
        try:
            stmt = select(DocumentRecord).where(DocumentRecord.id == doc_id)
            record = (await session.execute(stmt)).scalar_one()

            record.status = result.status
            record.document_type = result.document_type
            record.review_status = result.review_status
            record.page_count = result.parsed.page_count
            record.is_scanned_likely = result.parsed.is_scanned_likely
            record.scanned_pages_json = list(result.parsed.scanned_page_numbers)
            record.ocr_applied = result.parsed.ocr_applied
            record.ocr_pages_json = list(result.parsed.ocr_pages)
            record.windowed_pages_json = (
                list(result.windowed.selected_pages) if result.windowed is not None else []
            )
            record.guardrail_is_safe = result.guardrail.is_safe
            record.guardrail_risk_level = result.guardrail.risk_level
            record.guardrail_findings_json = list(result.guardrail.findings)
            record.pii_counts_json = dict(result.pii_counts)
            record.error_message = error_message if error_message is not None else result.error
            record.updated_at = _utcnow()

            evidence_dump = {
                k: v.model_dump(mode="json") for k, v in result.evidence.items()
            }
            page_confs = [
                p.ocr_avg_confidence
                for p in result.parsed.pages
                if p.ocr_avg_confidence is not None
            ]
            ocr_avg_conf = (
                round(sum(page_confs) / len(page_confs), 4) if page_confs else None
            )

            max_ver_stmt = select(
                func.coalesce(func.max(ExtractionRunRecord.run_version), 0)
            ).where(ExtractionRunRecord.document_id == doc_id)
            next_version = int((await session.execute(max_ver_stmt)).scalar_one()) + 1

            if result.extraction is not None or result.contract_extraction is not None:
                await session.execute(
                    update(ExtractionRunRecord)
                    .where(ExtractionRunRecord.document_id == doc_id)
                    .values(is_current=False)
                )

            if result.extraction is not None:
                inv = result.extraction.invoice
                inv_dump = inv.model_dump(mode="json")
                record.invoice_number = inv.invoice_number
                record.invoice_date = inv.invoice_date
                record.currency = inv.currency
                record.supplier_name = inv.supplier.name
                record.supplier_bin_iin = inv.supplier.bin_iin
                record.buyer_name = inv.buyer.name
                record.buyer_bin_iin = inv.buyer.bin_iin
                record.subtotal = inv.subtotal
                record.vat_mode = inv.vat_mode
                record.vat_amount = inv.vat_amount
                record.total_amount = inv.total_amount
                record.unit_price = None
                record.effective_date = None
                record.expiration_date = None
                record.extracted_invoice_json = inv_dump

                await session.execute(
                    delete(LineItemRecord).where(LineItemRecord.document_id == doc_id)
                )
                for idx, item in enumerate(inv.line_items, start=1):
                    session.add(
                        LineItemRecord(
                            document_id=doc_id,
                            position=idx,
                            description=item.description,
                            quantity=item.quantity,
                            unit_price=item.unit_price,
                            line_total=item.line_total,
                        )
                    )

                session.add(
                    ExtractionRunRecord(
                        document_id=doc_id,
                        provider=result.extraction.provider,
                        model=result.extraction.model,
                        latency_ms=result.extraction.latency_ms,
                        prompt_tokens=result.extraction.prompt_tokens,
                        completion_tokens=result.extraction.completion_tokens,
                        estimated_cost_usd=result.extraction.estimated_cost_usd,
                        attempts=result.extraction.attempts,
                        run_version=next_version,
                        pipeline_version="0.7.0",
                        is_current=True,
                        extracted_json=inv_dump,
                        evidence_json=evidence_dump,
                        ocr_engine=result.parsed.ocr_engine,
                        ocr_dpi=result.parsed.ocr_dpi,
                        ocr_latency_ms=result.parsed.ocr_total_latency_ms,
                        ocr_avg_confidence=ocr_avg_conf,
                    )
                )
            elif result.contract_extraction is not None:
                ext = result.contract_extraction.extracted
                ext_dump = ext.model_dump(mode="json")
                record.invoice_number = ext.document_number
                record.invoice_date = ext.document_date
                record.currency = ext.currency
                record.supplier_name = ext.supplier.name
                record.supplier_bin_iin = ext.supplier.bin_iin
                record.buyer_name = ext.buyer.name
                record.buyer_bin_iin = ext.buyer.bin_iin
                record.subtotal = None
                record.vat_mode = ext.vat_mode
                record.vat_amount = ext.vat_amount
                record.total_amount = ext.total_amount
                record.unit_price = ext.unit_price
                record.effective_date = ext.effective_date
                record.expiration_date = ext.expiration_date
                record.extracted_invoice_json = ext_dump

                await session.execute(
                    delete(LineItemRecord).where(LineItemRecord.document_id == doc_id)
                )

                session.add(
                    ExtractionRunRecord(
                        document_id=doc_id,
                        provider=result.contract_extraction.provider,
                        model=result.contract_extraction.model,
                        latency_ms=result.contract_extraction.latency_ms,
                        prompt_tokens=result.contract_extraction.prompt_tokens,
                        completion_tokens=result.contract_extraction.completion_tokens,
                        estimated_cost_usd=result.contract_extraction.estimated_cost_usd,
                        attempts=result.contract_extraction.attempts,
                        run_version=next_version,
                        pipeline_version="0.7.0",
                        is_current=True,
                        extracted_json=ext_dump,
                        evidence_json=evidence_dump,
                        ocr_engine=result.parsed.ocr_engine,
                        ocr_dpi=result.parsed.ocr_dpi,
                        ocr_latency_ms=result.parsed.ocr_total_latency_ms,
                        ocr_avg_confidence=ocr_avg_conf,
                    )
                )

            if result.validation is not None:
                await session.execute(
                    delete(ValidationRecord).where(ValidationRecord.document_id == doc_id)
                )
                session.add(
                    ValidationRecord(
                        document_id=doc_id,
                        is_valid=result.validation.is_valid,
                        discrepancy_count=len(result.validation.discrepancies),
                        discrepancies_json=[
                            d.model_dump(mode="json") for d in result.validation.discrepancies
                        ],
                        human_readable=result.validation.to_human_readable(),
                    )
                )

            await session.commit()
        except Exception:
            await session.rollback()
            raise

        loaded = await self.get_by_id(session, doc_id)
        if loaded is None:  # pragma: no cover - defensive guard after commit
            raise RuntimeError(f"Document {doc_id} disappeared after save")
        return loaded
