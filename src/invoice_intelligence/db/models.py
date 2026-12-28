"""SQLAlchemy 2.0 ORM models using portable types for PostgreSQL and SQLite."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base class for all invoice intelligence ORM models."""


class DocumentRecord(Base):
    """Primary document row tracking ingestion, guardrail status, and extracted header."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="pending")
    document_type: Mapped[str | None] = mapped_column(String(16), index=True, nullable=True)
    review_status: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_scanned_likely: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scanned_pages_json: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    ocr_applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ocr_pages_json: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    windowed_pages_json: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)

    guardrail_is_safe: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    guardrail_risk_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    guardrail_findings_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    pii_counts_json: Mapped[dict[str, int] | None] = mapped_column(JSON, nullable=True)

    invoice_number: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    supplier_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    supplier_bin_iin: Mapped[str | None] = mapped_column(String(64), nullable=True)
    buyer_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    buyer_bin_iin: Mapped[str | None] = mapped_column(String(64), nullable=True)
    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    vat_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    vat_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiration_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    extracted_invoice_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    human_review_decision: Mapped[str | None] = mapped_column(
        String(32), index=True, nullable=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    human_overrides_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    line_items: Mapped[list["LineItemRecord"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="LineItemRecord.position",
    )
    validation: Mapped["ValidationRecord | None"] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        uselist=False,
    )
    extraction_runs: Mapped[list["ExtractionRunRecord"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="ExtractionRunRecord.id",
    )
    chunks: Mapped[list["DocumentChunkRecord"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentChunkRecord.chunk_index",
    )


class LineItemRecord(Base):
    """Extracted line item associated with a document."""

    __tablename__ = "line_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    document: Mapped[DocumentRecord] = relationship(back_populates="line_items")


class ValidationRecord(Base):
    """Deterministic DiscrepancyReport stored for a processed document."""

    __tablename__ = "validations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    discrepancy_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discrepancies_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    human_readable: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    document: Mapped[DocumentRecord] = relationship(back_populates="validation")


class ExtractionRunRecord(Base):
    """Telemetry record for each LLM extraction attempt executed on a document."""

    __tablename__ = "extraction_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    run_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    pipeline_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    extracted_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    evidence_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ocr_engine: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ocr_dpi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ocr_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    ocr_avg_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    document: Mapped[DocumentRecord] = relationship(back_populates="extraction_runs")


class DocumentChunkRecord(Base):
    """PII-masked page-scoped chunk stored for hybrid RAG contract Q&A."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_document_chunks_doc_idx"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    section_heading: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    embedding_dim: Mapped[int | None] = mapped_column(Integer, nullable=True)
    embedding_json: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    document: Mapped[DocumentRecord] = relationship(back_populates="chunks")


class RateLimitEventRecord(Base):
    """Persistent sliding-window rate-limit hit record for serverless deployments."""

    __tablename__ = "rate_limit_events"
    __table_args__ = (
        Index("ix_rate_limit_events_lookup", "bucket", "client_key", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bucket: Mapped[str] = mapped_column(String(32), nullable=False)
    client_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
