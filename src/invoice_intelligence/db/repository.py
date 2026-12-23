"""Repository for atomic persistence of documents, items, validations, and LLM runs."""

from datetime import UTC, datetime

from sqlalchemy import delete, func, select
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

    async def create_document(
        self,
        session: AsyncSession,
        *,
        filename: str,
        content_sha256: str,
        page_count: int,
        is_scanned_likely: bool,
        status: str = "pending",
    ) -> DocumentRecord:
        """Insert a new document row and commit immediately."""
        record = DocumentRecord(
            filename=filename,
            content_sha256=content_sha256,
            page_count=page_count,
            is_scanned_likely=is_scanned_likely,
            status=status,
        )
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return record

    async def mark_status(
        self,
        session: AsyncSession,
        doc_id: str,
        status: str,
        error_message: str | None = None,
    ) -> None:
        """Update document processing status and optional error detail."""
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
    ) -> DocumentRecord:
        """Atomically persist a PipelineResult (header, items, validation, run telemetry)."""
        try:
            stmt = select(DocumentRecord).where(DocumentRecord.id == doc_id)
            record = (await session.execute(stmt)).scalar_one()

            record.status = result.status
            record.page_count = result.parsed.page_count
            record.is_scanned_likely = result.parsed.is_scanned_likely
            record.guardrail_is_safe = result.guardrail.is_safe
            record.guardrail_risk_level = result.guardrail.risk_level
            record.guardrail_findings_json = list(result.guardrail.findings)
            record.pii_counts_json = dict(result.pii_counts)
            record.error_message = result.error
            record.updated_at = _utcnow()

            if result.extraction is not None:
                inv = result.extraction.invoice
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
                record.extracted_invoice_json = inv.model_dump(mode="json")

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
