"""Pydantic v2 HTTP response contracts for the FastAPI service."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from invoice_intelligence.validator import DiscrepancyReport


class HealthResponse(BaseModel):
    """Service liveness and active LLM backend metadata."""

    status: str
    provider: str
    model: str
    app_env: str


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
