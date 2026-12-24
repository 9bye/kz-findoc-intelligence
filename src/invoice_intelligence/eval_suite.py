"""Comprehensive evaluation suite for contract/act & invoice extraction ablations.

Computes field accuracy, strict document exact match (including null expectations),
null-field specificity, hallucination rate, CER/NED, selective error rate (FAR) vs
coverage, regression rate against a baseline report, Wilson 95% CIs, and p50/p95 latency.
"""

import argparse
import json
import math
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from pydantic import BaseModel

EVAL_FIELDS: tuple[str, ...] = (
    "total_amount",
    "currency",
    "document_date",
    "document_number",
)


def _normalize_amount(val: Any) -> Decimal | None:
    if val is None:
        return None
    text = "".join(str(val).split()).replace(",", ".")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _normalize_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip().upper()
    return s if s else None


def levenshtein_distance(a: str, b: str) -> int:
    """Compute exact character-level Levenshtein edit distance."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr[j] = min(
                curr[j - 1] + 1,
                prev[j] + 1,
                prev[j - 1] + cost,
            )
        prev = curr
    return prev[-1]


def normalized_edit_distance(predicted: str | None, expected: str) -> float:
    """Return Levenshtein distance normalized by max(len(pred), len(exp))."""
    exp = expected.strip().upper()
    if predicted is None:
        return 1.0 if exp else 0.0
    pred = predicted.strip().upper()
    denom = max(len(pred), len(exp), 1)
    return levenshtein_distance(pred, exp) / denom


def char_error_rate(predicted: str | None, expected: str) -> float:
    """Return character error rate distance / max(len(expected), 1)."""
    exp = expected.strip().upper()
    if predicted is None:
        return 1.0 if exp else 0.0
    pred = predicted.strip().upper()
    return levenshtein_distance(pred, exp) / max(len(exp), 1)


def wilson_ci_95(hits: int, total: int) -> tuple[float, float]:
    """Compute 95% Wilson score confidence interval for a binomial proportion."""
    if total <= 0:
        return (0.0, 0.0)
    z = 1.959963984540054
    p = hits / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4))


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * pct)))
    return round(ordered[idx], 2)


def _match_field(field: str, actual: Any, expected: Any) -> bool:
    if expected is None:
        return actual is None
    if actual is None:
        return False
    if field == "total_amount":
        a = _normalize_amount(actual)
        e = _normalize_amount(expected)
        return a is not None and e is not None and a == e
    return _normalize_str(actual) == _normalize_str(expected)


class FieldMetric(BaseModel):
    """Accuracy and edit-distance summary for a single field."""

    correct: int
    total: int
    accuracy: float
    wilson_95: tuple[float, float]
    errors: list[str]
    avg_cer: float | None = None
    avg_ned: float | None = None


class LatencyStats(BaseModel):
    """Latency distribution in seconds."""

    avg_s: float
    p50_s: float
    p95_s: float
    total_s: float


class SuiteReport(BaseModel):
    """Full evaluation suite report for a single run."""

    label: str
    total_docs: int
    processed_docs: int
    document_exact_match_count: int
    document_exact_match_rate: float
    document_exact_match_wilson_95: tuple[float, float]
    non_null_field_hits: int
    non_null_field_total: int
    non_null_field_accuracy: float
    all_field_hits: int
    all_field_total: int
    all_field_accuracy: float
    null_tp: int
    null_fp: int
    null_specificity: float
    ungrounded_count: int
    hallucination_rate: float
    no_invented_total_02: bool
    field_metrics: dict[str, FieldMetric]
    auto_accepted_docs: int
    auto_accepted_doc_errors: int
    doc_coverage: float
    doc_far: float | None
    auto_accepted_fields: int
    auto_accepted_field_errors: int
    field_coverage: float
    field_far: float | None
    regression_count: int | None = None
    regression_baseline_ok: int | None = None
    regression_rate: float | None = None
    regressions: list[str] = []
    ocr_latency: LatencyStats | None = None
    llm_latency: LatencyStats | None = None
    e2e_latency: LatencyStats | None = None
    per_doc_scores: dict[str, dict[str, bool]] = {}


def _extract_doc_records(raw_data: dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(raw_data, list):
        return raw_data
    if "documents" in raw_data and isinstance(raw_data["documents"], list):
        return raw_data["documents"]
    raise ValueError(
        "Unsupported prediction payload format; expected list or dict with 'documents'"
    )


def evaluate_suite(
    reference: list[dict[str, Any]],
    raw_predictions: dict[str, Any] | list[dict[str, Any]],
    *,
    label: str = "run",
    baseline_report: SuiteReport | None = None,
) -> SuiteReport:
    """Evaluate predictions or detailed pipeline reports against a reference list."""
    records = _extract_doc_records(raw_predictions)
    by_name: dict[str, dict[str, Any]] = {}
    for rec in records:
        fname = str(rec["filename"]).replace("_ocr.pdf", ".pdf")
        by_name[fname] = rec

    field_hits: dict[str, int] = {f: 0 for f in EVAL_FIELDS}
    field_totals: dict[str, int] = {f: 0 for f in EVAL_FIELDS}
    field_errors: dict[str, list[str]] = {f: [] for f in EVAL_FIELDS}
    cer_vals: dict[str, list[float]] = {"document_number": [], "document_date": []}
    ned_vals: dict[str, list[float]] = {"document_number": [], "document_date": []}

    null_tp = 0
    null_fp = 0
    predicted_non_null = 0
    ungrounded_count = 0
    doc_exact_hits = 0
    processed_docs = 0

    auto_docs = 0
    auto_doc_errors = 0
    auto_fields = 0
    auto_field_errors = 0

    ocr_secs: list[float] = []
    llm_secs: list[float] = []
    e2e_secs: list[float] = []
    per_doc_scores: dict[str, dict[str, bool]] = {}

    for ref in reference:
        fn = str(ref["filename"])
        rec = by_name.get(fn)
        if rec is None:
            pred: dict[str, Any] = {}
            status = "missing"
            review_status = None
            field_review: dict[str, str] = {}
            field_ungrounded: dict[str, bool] = {}
        else:
            pred = rec.get("pred") if isinstance(rec.get("pred"), dict) else rec
            status = str(rec.get("status", "processed"))
            review_status = rec.get("review_status")
            ev_map = rec.get("evidence") or {}
            field_review = {
                k: str(v.get("review_status", ""))
                for k, v in ev_map.items()
                if isinstance(v, dict)
            }
            field_ungrounded = {
                k: ("ungrounded" in (v.get("review_reasons") or []))
                for k, v in ev_map.items()
                if isinstance(v, dict)
            }
            ocr_ms = rec.get("ocr_ms")
            llm_ms = rec.get("llm_ms", rec.get("latency_ms"))
            if isinstance(ocr_ms, (int, float)) and ocr_ms >= 0:
                ocr_secs.append(ocr_ms / 1000.0)
            if isinstance(llm_ms, (int, float)) and llm_ms >= 0:
                llm_secs.append(llm_ms / 1000.0)
            if isinstance(ocr_ms, (int, float)) and isinstance(llm_ms, (int, float)):
                e2e_secs.append((ocr_ms + llm_ms) / 1000.0)
            elif isinstance(llm_ms, (int, float)):
                e2e_secs.append(llm_ms / 1000.0)

        if status == "processed":
            processed_docs += 1

        doc_ok = True
        doc_map: dict[str, bool] = {}
        for field in EVAL_FIELDS:
            expected = ref.get(field)
            actual = pred.get(field)
            ok = _match_field(field, actual, expected)
            doc_map[field] = ok
            if not ok:
                doc_ok = False

            if actual is not None:
                predicted_non_null += 1
            if field_ungrounded.get(field):
                ungrounded_count += 1

            if expected is None:
                if actual is None:
                    null_tp += 1
                else:
                    null_fp += 1
            else:
                field_totals[field] += 1
                if ok:
                    field_hits[field] += 1
                else:
                    field_errors[field].append(fn)
                if field in cer_vals:
                    act_s = None if actual is None else str(actual)
                    cer_vals[field].append(char_error_rate(act_s, str(expected)))
                    ned_vals[field].append(normalized_edit_distance(act_s, str(expected)))

            if field_review.get(field) == "auto_accepted":
                auto_fields += 1
                if not ok:
                    auto_field_errors += 1

        if doc_ok:
            doc_exact_hits += 1
        if review_status == "auto_accepted":
            auto_docs += 1
            if not doc_ok:
                auto_doc_errors += 1
        per_doc_scores[fn] = doc_map

    total_docs = len(reference)
    field_metrics: dict[str, FieldMetric] = {}
    for field in EVAL_FIELDS:
        tot = field_totals[field]
        cor = field_hits[field]
        field_metrics[field] = FieldMetric(
            correct=cor,
            total=tot,
            accuracy=round(cor / tot, 4) if tot else 0.0,
            wilson_95=wilson_ci_95(cor, tot),
            errors=field_errors[field],
            avg_cer=(
                round(sum(cer_vals[field]) / len(cer_vals[field]), 4)
                if field in cer_vals and cer_vals[field]
                else None
            ),
            avg_ned=(
                round(sum(ned_vals[field]) / len(ned_vals[field]), 4)
                if field in ned_vals and ned_vals[field]
                else None
            ),
        )

    non_null_hits = sum(field_hits.values())
    non_null_total = sum(field_totals.values())
    all_hits = non_null_hits + null_tp
    all_total = non_null_total + null_tp + null_fp
    null_total = null_tp + null_fp
    hall_denom = max(predicted_non_null, 1)

    special = by_name.get("kz_ext_02.pdf", {})
    special_pred = special.get("pred") if isinstance(special.get("pred"), dict) else special
    no_inv_02 = "total_amount" in special_pred and special_pred["total_amount"] is None

    def _lat_stats(vals: list[float]) -> LatencyStats | None:
        if not vals:
            return None
        total = round(sum(vals), 2)
        return LatencyStats(
            avg_s=round(total / len(vals), 2),
            p50_s=_percentile(vals, 0.50),
            p95_s=_percentile(vals, 0.95),
            total_s=total,
        )

    reg_count: int | None = None
    reg_base_ok: int | None = None
    reg_rate: float | None = None
    regressions: list[str] = []
    if baseline_report is not None:
        reg_count = 0
        reg_base_ok = 0
        for fn, b_fields in baseline_report.per_doc_scores.items():
            c_fields = per_doc_scores.get(fn, {})
            for field, was_ok in b_fields.items():
                if was_ok:
                    reg_base_ok += 1
                    if not c_fields.get(field, False):
                        reg_count += 1
                        regressions.append(f"{fn}:{field}")
        reg_rate = round(reg_count / reg_base_ok, 4) if reg_base_ok else 0.0

    return SuiteReport(
        label=label,
        total_docs=total_docs,
        processed_docs=processed_docs,
        document_exact_match_count=doc_exact_hits,
        document_exact_match_rate=round(doc_exact_hits / total_docs, 4) if total_docs else 0.0,
        document_exact_match_wilson_95=wilson_ci_95(doc_exact_hits, total_docs),
        non_null_field_hits=non_null_hits,
        non_null_field_total=non_null_total,
        non_null_field_accuracy=round(non_null_hits / non_null_total, 4) if non_null_total else 0.0,
        all_field_hits=all_hits,
        all_field_total=all_total,
        all_field_accuracy=round(all_hits / all_total, 4) if all_total else 0.0,
        null_tp=null_tp,
        null_fp=null_fp,
        null_specificity=round(null_tp / null_total, 4) if null_total else 1.0,
        ungrounded_count=ungrounded_count,
        hallucination_rate=round((null_fp + ungrounded_count) / hall_denom, 4),
        no_invented_total_02=no_inv_02,
        field_metrics=field_metrics,
        auto_accepted_docs=auto_docs,
        auto_accepted_doc_errors=auto_doc_errors,
        doc_coverage=round(auto_docs / total_docs, 4) if total_docs else 0.0,
        doc_far=round(auto_doc_errors / auto_docs, 4) if auto_docs else None,
        auto_accepted_fields=auto_fields,
        auto_accepted_field_errors=auto_field_errors,
        field_coverage=round(auto_fields / all_total, 4) if all_total else 0.0,
        field_far=round(auto_field_errors / auto_fields, 4) if auto_fields else None,
        regression_count=reg_count,
        regression_baseline_ok=reg_base_ok,
        regression_rate=reg_rate,
        regressions=regressions,
        ocr_latency=_lat_stats(ocr_secs),
        llm_latency=_lat_stats(llm_secs),
        e2e_latency=_lat_stats(e2e_secs),
        per_doc_scores=per_doc_scores,
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Evaluate extraction predictions with full metrics."
    )
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--label", type=str, default="run")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    ref = json.loads(args.reference.read_text(encoding="utf-8"))
    preds = json.loads(args.predictions.read_text(encoding="utf-8"))
    base = (
        SuiteReport.model_validate_json(args.baseline.read_text(encoding="utf-8"))
        if args.baseline
        else None
    )
    report = evaluate_suite(ref, preds, label=args.label, baseline_report=base)
    text = report.model_dump_json(indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(
        json.dumps(
            {
                "label": report.label,
                "DEM": (
                    f"{report.document_exact_match_count}/{report.total_docs} "
                    f"({report.document_exact_match_rate:.1%})"
                ),
                "DEM_wilson_95": report.document_exact_match_wilson_95,
                "all_fields": (
                    f"{report.all_field_hits}/{report.all_field_total} "
                    f"({report.all_field_accuracy:.1%})"
                ),
                "total": (
                    f"{report.field_metrics['total_amount'].correct}"
                    f"/{report.field_metrics['total_amount'].total}"
                ),
                "currency": (
                    f"{report.field_metrics['currency'].correct}"
                    f"/{report.field_metrics['currency'].total}"
                ),
                "date": (
                    f"{report.field_metrics['document_date'].correct}"
                    f"/{report.field_metrics['document_date'].total}"
                ),
                "date_cer": report.field_metrics["document_date"].avg_cer,
                "number": (
                    f"{report.field_metrics['document_number'].correct}"
                    f"/{report.field_metrics['document_number'].total}"
                ),
                "number_cer": report.field_metrics["document_number"].avg_cer,
                "null_spec": (
                    f"{report.null_tp}/{report.null_tp + report.null_fp} "
                    f"({report.null_specificity:.1%})"
                ),
                "hall_rate": report.hallucination_rate,
                "no_inv_02": report.no_invented_total_02,
                "doc_cov": report.doc_coverage,
                "doc_far": report.doc_far,
                "field_cov": report.field_coverage,
                "field_far": report.field_far,
                "regression_rate": report.regression_rate,
                "regressions": report.regressions,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
