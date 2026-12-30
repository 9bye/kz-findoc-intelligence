"""Repository for atomic persistence of documents, items, validations, and LLM runs."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import and_, case, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from invoice_intelligence import __version__
from invoice_intelligence.db.models import (
    DocumentChunkRecord,
    DocumentRecord,
    ExtractionRunRecord,
    LineItemRecord,
    ValidationRecord,
)
from invoice_intelligence.pipeline import PipelineResult
from invoice_intelligence.rag.chunker import DocumentChunk
from invoice_intelligence.rag.retriever import (
    RetrievalMode,
    RetrievedChunk,
    format_pgvector_literal,
    hybrid_rank_chunks,
    pgvector_hybrid_retrieve,
)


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
        review_status: str | None = None,
        document_type: str | None = None,
    ) -> tuple[list[DocumentRecord], int]:
        """List documents ordered by newest first with optional status/review/type filters."""
        base_filter = []
        if status:
            base_filter.append(DocumentRecord.status == status)
        if review_status:
            base_filter.append(DocumentRecord.review_status == review_status)
        if document_type:
            base_filter.append(DocumentRecord.document_type == document_type)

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
        *,
        allow_stale_processing: bool = True,
        stale_after_seconds: int = 300,
    ) -> bool:
        """Atomically transition a retryable or stale in-flight document back to ``pending``."""
        conditions = [DocumentRecord.status.in_(allowed_statuses)]
        if allow_stale_processing:
            cutoff = _utcnow() - timedelta(seconds=stale_after_seconds)
            if session.get_bind().dialect.name == "sqlite":
                cutoff = cutoff.replace(tzinfo=None)
            conditions.append(
                and_(
                    DocumentRecord.status.in_(("pending", "processing")),
                    DocumentRecord.updated_at <= cutoff,
                )
            )
        stmt = (
            update(DocumentRecord)
            .where(DocumentRecord.id == doc_id, or_(*conditions))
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
            has_new_extraction = result.status == "processed" and (
                result.extraction is not None or result.contract_extraction is not None
            )
            if has_new_extraction:
                record.review_status = result.review_status
                record.human_review_decision = None
                record.reviewed_by = None
                record.reviewed_at = None
                record.review_notes = None
                record.human_overrides_json = None
            elif record.human_review_decision is None:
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
                        pipeline_version=__version__,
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
                        pipeline_version=__version__,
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

    async def record_human_review(
        self,
        session: AsyncSession,
        doc_id: str,
        *,
        decision: str,
        reviewer: str,
        notes: str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> DocumentRecord | None:
        """Persist a human-in-the-loop review decision and optional whitelisted overrides."""
        allowed_override_fields = frozenset(
            {
                "invoice_number",
                "invoice_date",
                "currency",
                "total_amount",
                "supplier_name",
                "supplier_bin_iin",
                "buyer_name",
                "buyer_bin_iin",
                "vat_mode",
                "vat_amount",
            }
        )

        stmt = select(DocumentRecord).where(DocumentRecord.id == doc_id)
        record = (await session.execute(stmt)).scalar_one_or_none()
        if record is None:
            return None

        clean_reviewer = reviewer.replace("\r", "").replace("\n", "").strip()[:128]
        clean_notes = (
            notes.replace("\r", "").strip()[:2000] if notes is not None else None
        ) or None
        now = _utcnow()

        record.human_review_decision = decision
        record.review_status = "rejected" if decision == "rejected" else "approved"
        record.reviewed_by = clean_reviewer
        record.reviewed_at = now
        record.review_notes = clean_notes
        record.updated_at = now

        if decision == "edited" and overrides:
            serialized: dict[str, Any] = {}
            for key, value in overrides.items():
                if key not in allowed_override_fields:
                    continue
                setattr(record, key, value)
                if isinstance(value, Decimal):
                    serialized[key] = str(value)
                elif isinstance(value, (date, datetime)):
                    serialized[key] = value.isoformat()
                else:
                    serialized[key] = value
            record.human_overrides_json = serialized
        elif decision != "edited" and record.human_overrides_json:
            record.human_overrides_json = None
            raw_ext = record.extracted_invoice_json
            if isinstance(raw_ext, dict):
                record.invoice_number = raw_ext.get("invoice_number") or raw_ext.get(
                    "document_number"
                )
                raw_date = raw_ext.get("invoice_date") or raw_ext.get("document_date")
                if isinstance(raw_date, str):
                    try:
                        record.invoice_date = date.fromisoformat(raw_date)
                    except ValueError:
                        record.invoice_date = None
                else:
                    record.invoice_date = None
                record.currency = raw_ext.get("currency")
                record.vat_mode = raw_ext.get("vat_mode")
                for dec_field in ("total_amount", "vat_amount"):
                    raw_dec = raw_ext.get(dec_field)
                    setattr(
                        record,
                        dec_field,
                        Decimal(str(raw_dec)) if raw_dec is not None else None,
                    )
                sup_obj = raw_ext.get("supplier") or raw_ext.get("contractor")
                if isinstance(sup_obj, dict):
                    record.supplier_name = sup_obj.get("name")
                    record.supplier_bin_iin = sup_obj.get("bin_iin")
                buy_obj = raw_ext.get("buyer") or raw_ext.get("customer")
                if isinstance(buy_obj, dict):
                    record.buyer_name = buy_obj.get("name")
                    record.buyer_bin_iin = buy_obj.get("bin_iin")

        await session.commit()
        return await self.get_by_id(session, doc_id)

    async def find_business_duplicate_invoice(
        self,
        session: AsyncSession,
        *,
        exclude_doc_id: str,
        supplier_bin_iin: str | None,
        invoice_number: str | None,
        invoice_date: date | None,
    ) -> DocumentRecord | None:
        """Return another processed document matching (supplier BIN, number, date)."""
        if not supplier_bin_iin or not invoice_number or invoice_date is None:
            return None
        stmt = (
            select(DocumentRecord)
            .where(
                DocumentRecord.id != exclude_doc_id,
                DocumentRecord.status == "processed",
                DocumentRecord.supplier_bin_iin == supplier_bin_iin,
                DocumentRecord.invoice_number == invoice_number,
                DocumentRecord.invoice_date == invoice_date,
            )
            .limit(1)
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    async def get_metrics_summary(self, session: AsyncSession) -> dict[str, Any]:
        """Compute operational and quality metrics using SQL aggregates."""
        doc_totals = (
            await session.execute(
                select(
                    func.count(DocumentRecord.id),
                    func.coalesce(
                        func.sum(case((DocumentRecord.status == "processed", 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(
                            case((DocumentRecord.review_status == "auto_accepted", 1), else_=0)
                        ),
                        0,
                    ),
                    func.coalesce(
                        func.sum(case((DocumentRecord.ocr_applied.is_(True), 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(
                            case((DocumentRecord.human_review_decision.is_not(None), 1), else_=0)
                        ),
                        0,
                    ),
                )
            )
        ).one()
        total_documents = int(doc_totals[0] or 0)
        processed_count = int(doc_totals[1] or 0)
        auto_accepted_count = int(doc_totals[2] or 0)
        ocr_applied_count = int(doc_totals[3] or 0)
        human_reviewed_count = int(doc_totals[4] or 0)

        status_rows = (
            await session.execute(
                select(DocumentRecord.status, func.count(DocumentRecord.id)).group_by(
                    DocumentRecord.status
                )
            )
        ).all()
        by_status = {str(k): int(v) for k, v in status_rows if k is not None}

        type_rows = (
            await session.execute(
                select(DocumentRecord.document_type, func.count(DocumentRecord.id))
                .where(DocumentRecord.document_type.is_not(None))
                .group_by(DocumentRecord.document_type)
            )
        ).all()
        by_document_type = {str(k): int(v) for k, v in type_rows if k is not None}

        review_rows = (
            await session.execute(
                select(DocumentRecord.review_status, func.count(DocumentRecord.id))
                .where(DocumentRecord.review_status.is_not(None))
                .group_by(DocumentRecord.review_status)
            )
        ).all()
        by_review_status = {str(k): int(v) for k, v in review_rows if k is not None}

        decision_rows = (
            await session.execute(
                select(DocumentRecord.human_review_decision, func.count(DocumentRecord.id))
                .where(DocumentRecord.human_review_decision.is_not(None))
                .group_by(DocumentRecord.human_review_decision)
            )
        ).all()
        by_human_decision = {str(k): int(v) for k, v in decision_rows if k is not None}

        val_totals = (
            await session.execute(
                select(
                    func.count(ValidationRecord.id),
                    func.coalesce(
                        func.sum(case((ValidationRecord.is_valid.is_(True), 1), else_=0)), 0
                    ),
                )
            )
        ).one()
        validated_count = int(val_totals[0] or 0)
        valid_count = int(val_totals[1] or 0)

        total_cost_raw = (
            await session.execute(
                select(func.coalesce(func.sum(ExtractionRunRecord.estimated_cost_usd), 0.0))
            )
        ).scalar_one()
        total_cost = float(total_cost_raw or 0.0)

        lat_row = (
            await session.execute(
                select(
                    func.avg(ExtractionRunRecord.latency_ms),
                    func.avg(ExtractionRunRecord.ocr_latency_ms),
                ).where(ExtractionRunRecord.is_current.is_(True))
            )
        ).one()
        avg_llm_latency_ms = round(float(lat_row[0]), 2) if lat_row[0] is not None else None
        avg_ocr_latency_ms = round(float(lat_row[1]), 2) if lat_row[1] is not None else None

        auto_accept_rate = (
            round(auto_accepted_count / processed_count, 4) if processed_count > 0 else 0.0
        )
        validation_pass_rate = (
            round(valid_count / validated_count, 4) if validated_count > 0 else None
        )

        return {
            "total_documents": total_documents,
            "by_status": by_status,
            "by_document_type": by_document_type,
            "by_review_status": by_review_status,
            "by_human_decision": by_human_decision,
            "human_reviewed_count": human_reviewed_count,
            "processed_count": processed_count,
            "auto_accept_rate": auto_accept_rate,
            "validation_pass_rate": validation_pass_rate,
            "avg_llm_latency_ms": avg_llm_latency_ms,
            "avg_ocr_latency_ms": avg_ocr_latency_ms,
            "total_estimated_cost_usd": round(total_cost, 6),
            "ocr_applied_count": ocr_applied_count,
        }

    async def replace_document_chunks(
        self,
        session: AsyncSession,
        doc_id: str,
        chunks: list[DocumentChunk],
        *,
        embeddings: list[list[float]] | None = None,
        embedding_model: str | None = None,
    ) -> int:
        """Atomically replace indexed RAG chunks and optional embeddings for a document."""
        if embeddings is not None and len(embeddings) != len(chunks):
            raise ValueError("embeddings length must match chunks length.")

        try:
            await session.execute(
                delete(DocumentChunkRecord).where(DocumentChunkRecord.document_id == doc_id)
            )
            now = _utcnow()
            records: list[tuple[DocumentChunkRecord, list[float] | None]] = []
            for idx, chunk in enumerate(chunks):
                vec = embeddings[idx] if embeddings is not None else None
                rec = DocumentChunkRecord(
                    document_id=doc_id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    section_heading=chunk.section_heading,
                    content=chunk.content,
                    token_estimate=chunk.token_estimate,
                    embedding_model=embedding_model if vec is not None else None,
                    embedding_dim=len(vec) if vec is not None else None,
                    embedding_json=vec,
                    created_at=now,
                )
                session.add(rec)
                records.append((rec, vec))

            await session.flush()

            if session.get_bind().dialect.name == "postgresql":
                for rec, vec in records:
                    if vec is not None and len(vec) == 1024:
                        await session.execute(
                            text(
                                "UPDATE document_chunks "
                                "SET embedding = CAST(:vec AS vector) "
                                "WHERE id = :id"
                            ),
                            {"vec": format_pgvector_literal(vec), "id": rec.id},
                        )

            await session.commit()
            return len(records)
        except Exception:
            await session.rollback()
            raise

    async def delete_document(self, session: AsyncSession, doc_id: str) -> bool:
        """Delete a document and cascade its related items, validation, runs, and chunks."""
        record = await self.get_by_id(session, doc_id)
        if record is None:
            return False
        await session.delete(record)
        await session.commit()
        return True

    async def list_document_chunks(
        self,
        session: AsyncSession,
        doc_id: str,
    ) -> list[DocumentChunkRecord]:
        """List all indexed chunks for a document ordered by chunk_index."""
        stmt = (
            select(DocumentChunkRecord)
            .where(DocumentChunkRecord.document_id == doc_id)
            .order_by(DocumentChunkRecord.chunk_index.asc())
        )
        return list((await session.execute(stmt)).scalars().all())

    async def retrieve_chunks_for_qa(
        self,
        session: AsyncSession,
        doc_id: str,
        query: str,
        query_embedding: list[float] | None,
        *,
        top_k: int = 5,
    ) -> tuple[list[RetrievedChunk], RetrievalMode]:
        """Retrieve top-k chunks using native pgvector+FTS on PostgreSQL or portable fallback."""
        pg_result = await pgvector_hybrid_retrieve(
            session,
            doc_id,
            query,
            query_embedding,
            top_k=top_k,
        )
        if pg_result is not None:
            return pg_result

        rows = await self.list_document_chunks(session, doc_id)
        payload = [
            {
                "id": row.id,
                "chunk_index": row.chunk_index,
                "page_number": row.page_number,
                "section_heading": row.section_heading,
                "content": row.content,
                "embedding_json": row.embedding_json,
            }
            for row in rows
        ]
        return hybrid_rank_chunks(query, payload, query_embedding, top_k=top_k)
