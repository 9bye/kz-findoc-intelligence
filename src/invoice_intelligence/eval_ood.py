"""Out-of-Distribution (OOD) baseline evaluator for real-world KZ & international PDFs."""

import argparse
import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from invoice_intelligence.config import DEFAULT_OLLAMA_MODEL, Settings
from invoice_intelligence.extractor import LLMExtractor
from invoice_intelligence.pipeline import InvoicePipeline

_MONEY_TOLERANCE = Decimal("1.00")

_MONTH_MAP: dict[str, int] = {
    # Russian
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
    # Kazakh
    "қаңтар": 1,
    "ақпан": 2,
    "наурыз": 3,
    "сәуір": 4,
    "мамыр": 5,
    "маусым": 6,
    "шілде": 7,
    "тамыз": 8,
    "қыркүйек": 9,
    "қазан": 10,
    "қараша": 11,
    "желтоқсан": 12,
    # English
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
    # French
    "janvier": 1,
    "février": 2,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
    # Dutch
    "januari": 1,
    "februari": 2,
    "maart": 3,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "augustus": 8,
    "oktober": 10,
}

_PAREN_RE = re.compile(r"\([^)]*\)")
_QUOTED_RU_DATE_RE = re.compile(
    r"[«\"']?(\d{1,2})[»\"']?\s+([а-яёәіңғүұқөһa-zûé]+)\s+(\d{4})",
    re.I,
)
_EN_MONTH_FIRST_RE = re.compile(r"([a-z]+)\s+(\d{1,2}),?\s+(\d{4})", re.I)


class OODDocumentEval(BaseModel):
    """Evaluation outcome for a single real-world OOD PDF."""

    filename: str
    group: Literal["kz_text", "kz_scan", "international"]
    status: Literal["processed", "scanned_needs_ocr", "quarantined", "failed"]
    scan_detection_correct: bool
    field_scores: dict[str, bool]
    validator_is_valid: bool | None = None
    validator_codes: list[str] = []
    latency_ms: float = 0.0
    extracted_preview: dict[str, str | None] = {}
    error: str | None = None


def parse_manifest_date(raw: str | None) -> date | None:
    """Normalize multilingual real-world date strings from manifest.json to date."""
    if not raw:
        return None
    text = raw.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass

    m = _QUOTED_RU_DATE_RE.search(text)
    if m:
        day_s, month_s, year_s = m.groups()
        month = _MONTH_MAP.get(month_s.lower())
        if month:
            return date(int(year_s), month, int(day_s))

    m2 = _EN_MONTH_FIRST_RE.search(text)
    if m2:
        month_s, day_s, year_s = m2.groups()
        month = _MONTH_MAP.get(month_s.lower())
        if month:
            return date(int(year_s), month, int(day_s))
    return None


def parse_manifest_money(raw: str | None) -> Decimal | None:
    """Normalize money strings with spaces, currency symbols, and comma decimals."""
    if raw is None:
        return None
    cleaned = _PAREN_RE.sub("", str(raw))
    cleaned = re.sub(r"[^0-9,.\-]", "", cleaned)
    if not cleaned:
        return None
    # Handle comma decimal (e.g., "1851561,50" or "717,97") vs thousand separators
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


_LEGAL_FORMS = frozenset(
    {
        "тоо",
        "ао",
        "ип",
        "жшс",
        "ооо",
        "пао",
        "llc",
        "llp",
        "inc",
        "ltd",
        "pvt",
        "bv",
        "b",
        "v",
        "sas",
        "gmbh",
        "corp",
        "co",
        "limited",
        "private",
    }
)
_INV_DATE_SUFFIX_RE = re.compile(r"\s+(?:от|from|dated|du)\s+\d.*$", re.I)


def _norm_text(value: str) -> str:
    cleaned = re.sub(r"[«»\"'`.,;:()]+", " ", value.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _name_tokens(value: str) -> tuple[list[str], list[str]]:
    all_tokens = _norm_text(value).split()
    core_tokens = [tok for tok in all_tokens if tok not in _LEGAL_FORMS]
    return all_tokens, core_tokens


def _compare_name(predicted: str, expected: str) -> bool:
    all_p, core_p = _name_tokens(predicted)
    if not all_p:
        return False
    for part in expected.split("/"):
        all_e, core_e = _name_tokens(part)
        if not all_e:
            continue
        if all_p == all_e:
            return True
        if core_p and core_e and core_p == core_e:
            return True
    return False


def _compare_inv_number(predicted: str, expected: str) -> bool:
    def _norm_inv(val: str) -> str:
        s = val.strip().lstrip("№#").strip().lower()
        s = _INV_DATE_SUFFIX_RE.sub("", s)
        return re.sub(r"\s+", " ", s).strip()

    p = _norm_inv(predicted)
    e = _norm_inv(expected)
    return bool(e) and p == e


def evaluate_ood(
    dataset_dir: Path,
    model: str = DEFAULT_OLLAMA_MODEL,
    pipeline: InvoicePipeline | None = None,
) -> dict:
    """Run pipeline over real_samples manifest and collect OOD metrics."""
    manifest = json.loads((dataset_dir / "manifest.json").read_text(encoding="utf-8"))
    if pipeline is None:
        settings = Settings(
            _env_file=None, llm_provider="local", ollama_model=model, api_timeout=180
        )
        extractor = LLMExtractor(settings=settings, max_attempts=2, retry_wait_seconds=0.5)
        pipeline = InvoicePipeline(settings=settings, extractor=extractor)

    results: list[OODDocumentEval] = []
    items = manifest["items"]

    for idx, item in enumerate(items, start=1):
        fname = item["filename"]
        is_scan_gt = bool(item["is_scan"])
        group: Literal["kz_text", "kz_scan", "international"] = (
            "kz_scan" if is_scan_gt else ("kz_text" if fname.startswith("kz_") else "international")
        )
        pdf_path = dataset_dir / fname
        res = pipeline.process_pdf(pdf_path)
        scan_ok = res.parsed.is_scanned_likely is is_scan_gt

        if res.status == "scanned_needs_ocr":
            ev = OODDocumentEval(
                filename=fname,
                group=group,
                status="scanned_needs_ocr",
                scan_detection_correct=scan_ok,
                field_scores={},
            )
            results.append(ev)
            print(f"[{idx}/{len(items)}] {fname}: scanned_needs_ocr (scan_ok={scan_ok})")
            continue
        if res.status == "processed" and res.extraction and res.validation:
            inv = res.extraction.invoice
            scores: dict[str, bool] = {}

            scores["invoice_number"] = _compare_inv_number(
                inv.invoice_number, str(item["invoice_number"])
            )
            exp_date = parse_manifest_date(item.get("invoice_date"))
            if exp_date is not None:
                scores["invoice_date"] = inv.invoice_date == exp_date
            scores["supplier_name"] = _compare_name(inv.supplier.name, str(item["supplier_name"]))
            if item.get("supplier_bin"):
                scores["supplier_bin"] = inv.supplier.bin_iin == str(item["supplier_bin"])
            exp_total = parse_manifest_money(item.get("total_amount"))
            if exp_total is not None:
                scores["total_amount"] = abs(inv.total_amount - exp_total) <= _MONEY_TOLERANCE
            exp_vat = parse_manifest_money(item.get("vat_amount"))
            if exp_vat is not None:
                scores["vat_amount"] = abs(inv.vat_amount - exp_vat) <= _MONEY_TOLERANCE
            if item.get("currency"):
                scores["currency"] = inv.currency.upper() == str(item["currency"]).upper()

            ev = OODDocumentEval(
                filename=fname,
                group=group,
                status="processed",
                scan_detection_correct=scan_ok,
                field_scores=scores,
                validator_is_valid=res.validation.is_valid,
                validator_codes=[d.code for d in res.validation.discrepancies],
                latency_ms=res.extraction.latency_ms,
                extracted_preview={
                    "invoice_number": inv.invoice_number,
                    "invoice_date": str(inv.invoice_date),
                    "supplier_name": inv.supplier.name,
                    "supplier_bin": inv.supplier.bin_iin,
                    "subtotal": str(inv.subtotal),
                    "vat_mode": inv.vat_mode,
                    "vat_amount": str(inv.vat_amount),
                    "total_amount": str(inv.total_amount),
                    "currency": inv.currency,
                },
            )
            hit = f"{sum(scores.values())}/{len(scores)}"
            print(
                f"[{idx}/{len(items)}] {fname}: {hit} "
                f"val={res.validation.is_valid} {ev.validator_codes} ({ev.latency_ms:.0f} ms)"
            )
        else:
            err_short = (res.error or "").replace("\n", " ")[:240]
            ev = OODDocumentEval(
                filename=fname,
                group=group,
                status=res.status,
                scan_detection_correct=scan_ok,
                field_scores={},
                error=err_short,
            )
            print(f"[{idx}/{len(items)}] {fname}: {res.status} — {err_short[:110]}")
        results.append(ev)

    def _group_stats(target: str) -> dict:
        subset = [r for r in results if r.group == target]
        processed = [r for r in subset if r.status == "processed"]
        hits = sum(sum(r.field_scores.values()) for r in processed)
        checks = sum(len(r.field_scores) for r in processed)
        return {
            "total": len(subset),
            "processed": len(processed),
            "failed": sum(1 for r in subset if r.status == "failed"),
            "scan_detected": sum(1 for r in subset if r.status == "scanned_needs_ocr"),
            "field_hits": hits,
            "field_checks": checks,
            "field_accuracy_on_processed": round(hits / checks, 4) if checks else 0.0,
        }

    return {
        "model": model,
        "dataset": str(dataset_dir),
        "total_docs": len(results),
        "scan_detection_accuracy": sum(1 for r in results if r.scan_detection_correct)
        / max(len(results), 1),
        "groups": {
            "kz_text": _group_stats("kz_text"),
            "kz_scan": _group_stats("kz_scan"),
            "international": _group_stats("international"),
        },
        "documents": [r.model_dump() for r in results],
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run OOD baseline eval on real_samples.")
    parser.add_argument("--dataset", type=Path, default=Path("data/real_samples"))
    parser.add_argument("--model", type=str, default=DEFAULT_OLLAMA_MODEL)
    parser.add_argument("--output", type=Path, default=Path("reports/eval_ood_v3_baseline.json"))
    args = parser.parse_args()

    report = evaluate_ood(args.dataset, model=args.model)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== OOD BASELINE SUMMARY ===")
    print(f"Scan detection accuracy: {report['scan_detection_accuracy']:.1%}")
    for gname, gstats in report["groups"].items():
        print(f"  {gname:14s}: {gstats}")
    print(f"Saved report to {args.output}")


if __name__ == "__main__":
    main()
