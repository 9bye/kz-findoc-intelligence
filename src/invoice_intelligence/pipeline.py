"""End-to-end pipeline: parse -> scan guard -> route -> window -> guardrail -> PII -> extract."""

from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from invoice_intelligence.config import Settings
from invoice_intelligence.evidence import (
    FieldEvidence,
    ReviewStatus,
    build_contract_evidence,
    build_invoice_evidence,
)
from invoice_intelligence.extractor import (
    ContractExtractionResult,
    ExtractionResult,
    LLMExtractor,
)
from invoice_intelligence.guardrails import GuardrailResult, scan_prompt_injection
from invoice_intelligence.ocr import OcrEngine, RapidOcrEngine
from invoice_intelligence.parser import ParsedDocument, apply_ocr_to_parsed, parse_pdf
from invoice_intelligence.pii import mask_pii
from invoice_intelligence.reconciler import ReconciliationMeta, reconcile_contract_act
from invoice_intelligence.router import DocumentType, classify_document
from invoice_intelligence.validator import DiscrepancyReport, InvoiceValidator
from invoice_intelligence.windowing import (
    DEFAULT_MAX_WINDOW_CHARS,
    WindowedDocument,
    max_window_chars_for_ctx,
    select_page_window,
)


class PipelineResult(BaseModel):
    """Complete outcome of processing a single PDF document through the pipeline."""

    status: Literal["processed", "quarantined", "scanned_needs_ocr", "failed"]
    review_status: ReviewStatus = "missing"
    document_type: DocumentType = "invoice"
    parsed: ParsedDocument
    windowed: WindowedDocument | None = None
    guardrail: GuardrailResult
    pii_counts: dict[str, int]
    extraction: ExtractionResult | None = None
    contract_extraction: ContractExtractionResult | None = None
    reconciliation: ReconciliationMeta | None = None
    evidence: dict[str, FieldEvidence] = Field(default_factory=dict)
    validation: DiscrepancyReport | None = None
    error: str | None = None


def _unload_local_ollama_best_effort(settings: Settings) -> None:
    """Ask local Ollama to release VRAM before GPU OCR on 4 GiB cards."""
    url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
    try:
        httpx.post(url, json={"model": settings.ollama_model, "keep_alive": 0}, timeout=10.0)
    except httpx.HTTPError:
        pass


class InvoicePipeline:
    """Orchestrate parsing, routing, windowing, guardrails, PII, LLM extraction, and validation."""

    def __init__(
        self,
        settings: Settings,
        extractor: LLMExtractor,
        validator: InvoiceValidator | None = None,
        block_on_injection: bool = True,
        ocr_engine: OcrEngine | None = None,
        enable_reconciler: bool = True,
    ) -> None:
        self.settings = settings
        self.extractor = extractor
        self.validator = validator or InvoiceValidator(
            vat_rate=settings.default_vat_rate,
            tolerance=settings.math_tolerance,
        )
        self.block_on_injection = block_on_injection
        self.enable_reconciler = enable_reconciler
        if ocr_engine is not None:
            self.ocr_engine: OcrEngine | None = ocr_engine
        elif settings.ocr_enabled:
            self.ocr_engine = RapidOcrEngine(
                dpi=settings.ocr_dpi,
                lang=settings.ocr_lang,
                roi_ocr_enabled=settings.roi_ocr_enabled,
                device=settings.ocr_device,
                gpu_device_id=settings.ocr_gpu_device_id,
                release_gpu_after_doc=settings.ocr_release_gpu_after_doc,
            )
        else:
            self.ocr_engine = None

    def process_parsed(
        self,
        parsed: ParsedDocument,
        seen_hashes: set[str] | None = None,
    ) -> PipelineResult:
        """Process an already-parsed PDF document without re-parsing."""
        # Centralized scan guard: ensure zero LLM calls for pure scans when OCR is disabled.
        if parsed.is_scanned_likely:
            return PipelineResult(
                status="scanned_needs_ocr",
                review_status="missing",
                parsed=parsed,
                guardrail=GuardrailResult(
                    is_safe=True,
                    risk_level="low",
                    findings=[],
                    sanitized_text="",
                ),
                pii_counts={},
            )

        route = classify_document(parsed)
        window_max_chars = (
            max_window_chars_for_ctx(self.settings.ollama_num_ctx)
            if self.settings.llm_provider == "local"
            else DEFAULT_MAX_WINDOW_CHARS
        )
        windowed = select_page_window(
            parsed, document_type=route.document_type, max_chars=window_max_chars
        )

        if self.settings.guardrails_enabled:
            guardrail = scan_prompt_injection(windowed.text)
        else:
            guardrail = GuardrailResult(
                is_safe=True,
                risk_level="low",
                findings=[],
                sanitized_text=windowed.text,
            )

        if self.block_on_injection and guardrail.risk_level == "high":
            return PipelineResult(
                status="quarantined",
                review_status="missing",
                document_type=route.document_type,
                parsed=parsed,
                windowed=windowed,
                guardrail=guardrail,
                pii_counts={},
            )

        redactions: dict[str, str] | None = None
        pii_counts: dict[str, int] = {}
        text_for_llm = guardrail.sanitized_text

        # Keep data raw on-prem for local Ollama; mask sensitive KZ identifiers for cloud APIs.
        if self.settings.pii_masking_enabled and self.settings.llm_provider == "openai":
            mask_result = mask_pii(text_for_llm)
            text_for_llm = mask_result.masked_text
            redactions = mask_result.redactions
            pii_counts = mask_result.counts

        ocr_done = set(parsed.ocr_pages)
        unread_scanned = [p for p in parsed.scanned_page_numbers if p not in ocr_done]

        if route.document_type in ("contract", "act"):
            try:
                contract_res = self.extractor.extract_contract_act(
                    text_for_llm, redactions=redactions
                )
            except Exception as exc:
                return PipelineResult(
                    status="failed",
                    review_status="missing",
                    document_type=route.document_type,
                    parsed=parsed,
                    windowed=windowed,
                    guardrail=guardrail,
                    pii_counts=pii_counts,
                    error=f"Extraction failed ({type(exc).__name__})",
                )
            rec_meta: ReconciliationMeta | None = None
            if self.enable_reconciler:
                reconciled, rec_meta = reconcile_contract_act(contract_res.extracted, parsed)
                contract_res = contract_res.model_copy(update={"extracted": reconciled})
            validation = self.validator.validate_contract_act(
                contract_res.extracted,
                content_sha256=parsed.sha256,
                seen_hashes=seen_hashes,
            )
            evidence, review_status = build_contract_evidence(
                contract_res.extracted,
                parsed,
                validation,
                reconcile_meta=rec_meta,
                window_truncated=windowed.was_truncated,
                unread_scanned_pages=unread_scanned,
            )
            return PipelineResult(
                status="processed",
                review_status=review_status,
                document_type=route.document_type,
                parsed=parsed,
                windowed=windowed,
                guardrail=guardrail,
                pii_counts=pii_counts,
                contract_extraction=contract_res,
                reconciliation=rec_meta,
                evidence=evidence,
                validation=validation,
            )

        try:
            extraction = self.extractor.extract(text_for_llm, redactions=redactions)
        except Exception as exc:
            # Avoid embedding raw exception messages that may contain PII, prompts, or secrets.
            return PipelineResult(
                status="failed",
                review_status="missing",
                document_type=route.document_type,
                parsed=parsed,
                windowed=windowed,
                guardrail=guardrail,
                pii_counts=pii_counts,
                error=f"Extraction failed ({type(exc).__name__})",
            )

        validation = self.validator.validate(
            extraction.invoice,
            content_sha256=parsed.sha256,
            seen_hashes=seen_hashes,
        )
        evidence, review_status = build_invoice_evidence(
            extraction.invoice,
            parsed,
            validation,
            window_truncated=windowed.was_truncated,
            unread_scanned_pages=unread_scanned,
        )
        return PipelineResult(
            status="processed",
            review_status=review_status,
            document_type=route.document_type,
            parsed=parsed,
            windowed=windowed,
            guardrail=guardrail,
            pii_counts=pii_counts,
            extraction=extraction,
            evidence=evidence,
            validation=validation,
        )

    def process_pdf(
        self,
        source: Path | bytes,
        filename: str | None = None,
        seen_hashes: set[str] | None = None,
    ) -> PipelineResult:
        """Parse and process a single PDF document end-to-end."""
        parsed = parse_pdf(source, filename=filename, ocr_engine=None)
        if self.ocr_engine is not None and parsed.scanned_page_numbers:
            if (
                self.settings.llm_provider == "local"
                and self.settings.ocr_release_gpu_after_doc
                and getattr(self.ocr_engine, "uses_gpu", False)
            ):
                _unload_local_ollama_best_effort(self.settings)
            raw_bytes = source.read_bytes() if isinstance(source, Path) else source
            parsed = apply_ocr_to_parsed(parsed, raw_bytes, self.ocr_engine)
        return self.process_parsed(parsed, seen_hashes=seen_hashes)
