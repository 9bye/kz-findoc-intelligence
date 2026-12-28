"""Pydantic v2 HTTP response contracts for the FastAPI service."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from invoice_intelligence.validator import Discrepancy, DiscrepancyReport


class HealthResponse(BaseModel):
    """Service liveness and active LLM backend metadata."""

    status: str
    provider: str
    model: str
    app_env: str


class ReadinessResponse(BaseModel):
    """Service readiness including database connectivity and Alembic head check."""

    status: str
    database: str
    alembic_revision: str | None = None
    expected_revision: str | None = None


class DocumentUploadResponse(BaseModel):
    """Response returned when uploading a PDF document."""

    document_id: str
    filename: str
    content_sha256: str
    status: str
    document_type: str | None = None
    review_status: str | None = None
    idempotent_replay: bool
    page_count: int
    is_scanned_likely: bool
    scanned_page_numbers: list[int] = []
    ocr_applied: bool = False
    ocr_pages: list[int] = []


class DocumentSummaryResponse(BaseModel):
    """Compact document summary used in list endpoints."""

    document_id: str
    filename: str
    content_sha256: str
    status: str
    document_type: str | None = None
    review_status: str | None = None
    human_review_decision: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    currency: str | None = None
    supplier_name: str | None = None
    total_amount: Decimal | None = None
    is_valid: bool | None = None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    """Paginated list of processed and queued documents."""

    total: int
    items: list[DocumentSummaryResponse]


class ExtractionRunResponse(BaseModel):
    """Telemetry for a single LLM extraction run."""

    provider: str
    model: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    attempts: int
    run_version: int = 1
    pipeline_version: str | None = None
    is_current: bool = True
    ocr_engine: str | None = None
    ocr_dpi: int | None = None
    ocr_latency_ms: float | None = None
    ocr_avg_confidence: float | None = None
    created_at: datetime


class ValidationSummaryResponse(BaseModel):
    """Compact validation outcome attached to document details."""

    is_valid: bool
    discrepancy_count: int
    human_readable: str
    discrepancies: list[Discrepancy] = []


class GuardrailSummaryResponse(BaseModel):
    """Prompt-injection guardrail result summary."""

    is_safe: bool | None = None
    risk_level: str | None = None
    findings: list[str] = []


class DocumentDetailResponse(BaseModel):
    """Full document record including extracted JSON, guardrail, validation, and runs."""

    document_id: str
    filename: str
    content_sha256: str
    status: str
    document_type: str | None = None
    review_status: str | None = None
    human_review_decision: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    human_overrides: dict[str, Any] | None = None
    page_count: int
    is_scanned_likely: bool
    scanned_page_numbers: list[int] = []
    ocr_applied: bool = False
    ocr_pages: list[int] = []
    guardrail: GuardrailSummaryResponse
    pii_counts: dict[str, int]
    invoice: dict[str, Any] | None = None
    extracted: dict[str, Any] | None = None
    evidence: dict[str, Any] | None = None
    validation_summary: ValidationSummaryResponse | None = None
    extraction_runs: list[ExtractionRunResponse]
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentReportResponse(BaseModel):
    """Structured and human-readable discrepancy report for a validated document."""

    document_id: str
    status: str
    report: DiscrepancyReport
    human_readable: str


class DocumentReviewOverrides(BaseModel):
    """Whitelisted top-level document fields editable during human review."""

    model_config = ConfigDict(extra="forbid")

    invoice_number: str | None = Field(default=None, max_length=128)
    invoice_date: date | None = None
    currency: str | None = Field(default=None, max_length=8)
    total_amount: Decimal | None = Field(default=None, ge=0)
    supplier_name: str | None = Field(default=None, max_length=512)
    supplier_bin_iin: str | None = Field(default=None, max_length=64)
    buyer_name: str | None = Field(default=None, max_length=512)
    buyer_bin_iin: str | None = Field(default=None, max_length=64)
    vat_mode: str | None = Field(default=None, max_length=32)
    vat_amount: Decimal | None = Field(default=None, ge=0)


class DocumentReviewRequest(BaseModel):
    """Request payload for submitting a human-in-the-loop review decision."""

    decision: Literal["approved", "rejected", "edited"]
    reviewer: str = Field(min_length=1, max_length=128)
    notes: str | None = Field(default=None, max_length=2000)
    overrides: DocumentReviewOverrides | None = None

    @model_validator(mode="after")
    def _validate_review_payload(self) -> "DocumentReviewRequest":
        if not self.reviewer.strip():
            raise ValueError("reviewer must not be blank.")
        override_fields = (
            self.overrides.model_dump(exclude_unset=True) if self.overrides is not None else {}
        )
        if self.decision == "edited" and not override_fields:
            raise ValueError("overrides must include at least one field when decision is 'edited'.")
        if self.decision != "edited" and override_fields:
            raise ValueError("overrides are only allowed when decision is 'edited'.")
        return self


class MetricsSummaryResponse(BaseModel):
    """Aggregated operational and quality metrics across stored documents."""

    total_documents: int
    by_status: dict[str, int]
    by_document_type: dict[str, int]
    by_review_status: dict[str, int]
    by_human_decision: dict[str, int]
    human_reviewed_count: int
    processed_count: int
    auto_accept_rate: float
    validation_pass_rate: float | None = None
    avg_llm_latency_ms: float | None = None
    avg_ocr_latency_ms: float | None = None
    total_estimated_cost_usd: float
    ocr_applied_count: int


class ContractQARequest(BaseModel):
    """Request payload for grounded contract Q&A."""

    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def _reject_blank_question(self) -> "ContractQARequest":
        if len(self.question.strip()) < 3:
            raise ValueError("question must contain at least 3 non-whitespace characters.")
        return self


class DocumentChunkSummaryResponse(BaseModel):
    """Indexed RAG chunk metadata without exposing raw embedding vectors."""

    chunk_index: int
    page_number: int
    section_heading: str | None = None
    token_estimate: int
    has_embeddings: bool
    embedding_model: str | None = None
    preview: str


class DocumentChunksListResponse(BaseModel):
    """Summary list of indexed RAG chunks for a single document."""

    document_id: str
    total_chunks: int
    has_embeddings: bool
    chunks: list[DocumentChunkSummaryResponse]
