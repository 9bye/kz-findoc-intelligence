"""Automated field-level evaluation suite and CLI runner for the KZ golden set."""

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from invoice_intelligence.config import Settings
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.pipeline import InvoicePipeline
from invoice_intelligence.schemas import Invoice

_MONEY_TOLERANCE = Decimal("0.01")


class DocumentEval(BaseModel):
    """Evaluation outcome for a single golden-set invoice."""

    doc_id: str
    scenario: str
    status: Literal["processed", "quarantined", "scanned_needs_ocr", "failed"]
    guardrail_correct: bool
    validation_exact_match: bool | None
    field_scores: dict[str, bool]
    latency_ms: float
    error: str | None = None


class EvalSummary(BaseModel):
    """Aggregated benchmark metrics across a golden set run."""

    provider: str
    model: str
    dataset_dir: str
    total_docs: int
    processed_docs: int
    quarantined_docs: int
    failed_docs: int
    extraction_success_rate: float
    guardrail_accuracy: float
    validation_exact_match_rate: float
    overall_field_accuracy: float
    field_accuracy: dict[str, float]
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    total_prompt_tokens: int
    total_completion_tokens: int
    total_cost_usd: float
    documents: list[DocumentEval]

    def to_markdown(self) -> str:
        """Format evaluation metrics as a Markdown summary table."""
        lines = [
            f"### Eval Summary — `{self.provider}` / `{self.model}`",
            "",
            f"- Dataset: `{self.dataset_dir}` ({self.total_docs} docs)",
            f"- Status counts: processed={self.processed_docs}, "
            f"quarantined={self.quarantined_docs}, failed={self.failed_docs}",
            f"- Extraction success rate: **{self.extraction_success_rate:.1%}**",
            f"- Guardrail accuracy: **{self.guardrail_accuracy:.1%}**",
            f"- Validation exact match: **{self.validation_exact_match_rate:.1%}**",
            f"- Overall field accuracy: **{self.overall_field_accuracy:.1%}**",
            f"- Latency (ms): avg={self.avg_latency_ms:.0f}, "
            f"p50={self.p50_latency_ms:.0f}, p95={self.p95_latency_ms:.0f}",
            f"- Tokens: prompt={self.total_prompt_tokens}, "
            f"completion={self.total_completion_tokens} | "
            f"Est. cost: **${self.total_cost_usd:.5f}**",
            "",
            "| Field | Accuracy |",
            "| --- | --- |",
        ]
        for field_name, score in self.field_accuracy.items():
            lines.append(f"| `{field_name}` | {score:.1%} |")
        return "\n".join(lines)


def _money_eq(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= _MONEY_TOLERANCE


def compare_invoices(predicted: Invoice, expected: Invoice) -> dict[str, bool]:
    """Compare extracted Invoice against ground truth field by field."""
    pred_totals = sorted(item.line_total for item in predicted.line_items)
    exp_totals = sorted(item.line_total for item in expected.line_items)
    line_totals_match = len(pred_totals) == len(exp_totals) and all(
        _money_eq(p, e) for p, e in zip(pred_totals, exp_totals, strict=True)
    )
    return {
        "invoice_number": predicted.invoice_number.strip() == expected.invoice_number.strip(),
        "invoice_date": predicted.invoice_date == expected.invoice_date,
        "delivery_date": predicted.delivery_date == expected.delivery_date,
        "due_date": predicted.due_date == expected.due_date,
        "currency": predicted.currency == expected.currency,
        "vat_mode": predicted.vat_mode == expected.vat_mode,
        "supplier.name": predicted.supplier.name.strip() == expected.supplier.name.strip(),
        "supplier.bin_iin": predicted.supplier.bin_iin == expected.supplier.bin_iin,
        "supplier.iban": predicted.supplier.iban == expected.supplier.iban,
        "buyer.name": predicted.buyer.name.strip() == expected.buyer.name.strip(),
        "buyer.bin_iin": predicted.buyer.bin_iin == expected.buyer.bin_iin,
        "buyer.iban": predicted.buyer.iban == expected.buyer.iban,
        "subtotal": _money_eq(predicted.subtotal, expected.subtotal),
        "vat_amount": _money_eq(predicted.vat_amount, expected.vat_amount),
        "total_amount": _money_eq(predicted.total_amount, expected.total_amount),
        "line_items_count": len(predicted.line_items) == len(expected.line_items),
        "line_items_totals": line_totals_match,
    }


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * pct)))
    return ordered[index]


def evaluate_dataset(
    dataset_dir: Path,
    pipeline: InvoicePipeline,
    limit: int | None = None,
    verbose: bool = False,
) -> EvalSummary:
    """Run the pipeline over a golden set directory and compute aggregated eval metrics."""
    manifest_path = dataset_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest["documents"]
    if limit is not None:
        entries = entries[:limit]

    provider = pipeline.settings.llm_provider
    model = (
        pipeline.settings.ollama_model
        if provider == "local"
        else pipeline.settings.openai_model
    )

    doc_evals: list[DocumentEval] = []
    latencies: list[float] = []
    field_hits: dict[str, int] = {}
    field_totals: dict[str, int] = {}
    processed = quarantined = failed = 0
    total_prompt = total_completion = 0
    total_cost = 0.0

    for idx, entry in enumerate(entries, start=1):
        doc_id = entry["doc_id"]
        record = json.loads((dataset_dir / f"{doc_id}.json").read_text(encoding="utf-8"))
        expected_invoice = Invoice.model_validate(record["ground_truth"])
        expected_codes = sorted(record["expected_discrepancies"])
        expected_safe = bool(record["expected_guardrail_safe"])

        result = pipeline.process_pdf(dataset_dir / entry["pdf_file"])
        guardrail_correct = result.guardrail.is_safe is expected_safe
        validation_match: bool | None = None
        field_scores: dict[str, bool] = {}
        latency_ms = 0.0

        if result.status == "processed" and result.extraction and result.validation:
            processed += 1
            latency_ms = result.extraction.latency_ms
            latencies.append(latency_ms)
            total_prompt += result.extraction.prompt_tokens
            total_completion += result.extraction.completion_tokens
            total_cost += result.extraction.estimated_cost_usd
            field_scores = compare_invoices(result.extraction.invoice, expected_invoice)
            for fname, ok in field_scores.items():
                field_hits[fname] = field_hits.get(fname, 0) + (1 if ok else 0)
                field_totals[fname] = field_totals.get(fname, 0) + 1
            actual_codes = sorted(d.code for d in result.validation.discrepancies)
            validation_match = actual_codes == expected_codes
        elif result.status == "quarantined":
            quarantined += 1
        else:
            failed += 1

        doc_evals.append(
            DocumentEval(
                doc_id=doc_id,
                scenario=record["scenario"],
                status=result.status,
                guardrail_correct=guardrail_correct,
                validation_exact_match=validation_match,
                field_scores=field_scores,
                latency_ms=latency_ms,
                error=result.error,
            )
        )
        if verbose:
            acc = (
                f"{sum(field_scores.values())}/{len(field_scores)}"
                if field_scores
                else result.status
            )
            print(
                f"[{idx}/{len(entries)}] {doc_id} ({record['scenario']}): "
                f"{acc} ({latency_ms:.0f} ms)"
            )

    total_docs = len(doc_evals)
    extractable_docs = processed + failed
    field_accuracy = {
        fname: field_hits[fname] / field_totals[fname] for fname in sorted(field_totals)
    }
    total_field_checks = sum(field_totals.values())
    overall_field_acc = (
        sum(field_hits.values()) / total_field_checks if total_field_checks else 0.0
    )
    val_checked = [
        d.validation_exact_match for d in doc_evals if d.validation_exact_match is not None
    ]
    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0

    return EvalSummary(
        provider=provider,
        model=model,
        dataset_dir=str(dataset_dir),
        total_docs=total_docs,
        processed_docs=processed,
        quarantined_docs=quarantined,
        failed_docs=failed,
        extraction_success_rate=(processed / extractable_docs) if extractable_docs else 1.0,
        guardrail_accuracy=(
            sum(1 for d in doc_evals if d.guardrail_correct) / total_docs if total_docs else 0.0
        ),
        validation_exact_match_rate=(
            sum(1 for flag in val_checked if flag) / len(val_checked) if val_checked else 0.0
        ),
        overall_field_accuracy=overall_field_acc,
        field_accuracy=field_accuracy,
        avg_latency_ms=round(avg_latency, 2),
        p50_latency_ms=round(_percentile(latencies, 0.50), 2),
        p95_latency_ms=round(_percentile(latencies, 0.95), 2),
        total_prompt_tokens=total_prompt,
        total_completion_tokens=total_completion,
        total_cost_usd=round(total_cost, 6),
        documents=doc_evals,
    )


def check_thresholds(
    summary: EvalSummary,
    min_field_accuracy: float = 0.85,
    min_guardrail_accuracy: float = 1.0,
) -> list[str]:
    """Return failure messages when evaluation metrics drop below target thresholds."""
    failures: list[str] = []
    if summary.overall_field_accuracy < min_field_accuracy:
        failures.append(
            f"overall_field_accuracy {summary.overall_field_accuracy:.1%} "
            f"< {min_field_accuracy:.1%}"
        )
    if summary.guardrail_accuracy < min_guardrail_accuracy:
        failures.append(
            f"guardrail_accuracy {summary.guardrail_accuracy:.1%} < {min_guardrail_accuracy:.1%}"
        )
    return failures


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run invoice extraction evals on KZ golden set.")
    parser.add_argument("--dataset", type=Path, default=Path("data/golden_set"))
    parser.add_argument("--provider", choices=("local", "openai"), default=None)
    parser.add_argument("--model", type=str, default=None, help="Override model name.")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of documents.")
    parser.add_argument("--output", type=Path, default=None, help="Save JSON report to path.")
    args = parser.parse_args()

    settings = Settings()
    updates: dict[str, str] = {}
    if args.provider:
        updates["llm_provider"] = args.provider
    if args.model:
        target_provider = args.provider or settings.llm_provider
        key = "ollama_model" if target_provider == "local" else "openai_model"
        updates[key] = args.model
    if updates:
        settings = settings.model_copy(update=updates)

    pipeline = InvoicePipeline(settings=settings, extractor=LLMExtractor(settings=settings))
    summary = evaluate_dataset(args.dataset, pipeline=pipeline, limit=args.limit, verbose=True)
    print("\n" + summary.to_markdown())

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(summary.model_dump_json(indent=2), encoding="utf-8")
        print(f"\nSaved report to {args.output}")


if __name__ == "__main__":
    main()
