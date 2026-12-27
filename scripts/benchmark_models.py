"""Benchmark local Ollama models on RU/KZ invoices without modifying production code.

Compares 5 local models on the exact same 5 RU/KZ invoices using the production
``Invoice`` Pydantic v2 schema, ``SYSTEM_PROMPT``, and JSON-schema constrained decoding:
  1. qwen2.5:3b (baseline)
  2. qwen3:4b-instruct-2507-q4_K_M (previous winner)
  3. Qwen3-4B-Instruct-2507 (Q5_K_M)
  4. gemma3:4b
  5. phi4-mini
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from invoice_intelligence.extractor import (
    SYSTEM_PROMPT,
    _extract_json_payload,
    build_extraction_schema,
)
from invoice_intelligence.parser import parse_pdf
from invoice_intelligence.schemas import Invoice

REPO_ROOT = Path(__file__).resolve().parent.parent
OLLAMA_BASE_URL = "http://localhost:11434"
AMOUNT_TOL = Decimal("0.01")
_NUM_PREFIX_RE = re.compile(r"^[№#]\s*")


@dataclass(frozen=True)
class ModelSpec:
    key: str
    display_name: str
    ollama_tag: str
    default_num_ctx: int
    license: str
    notes: str = ""


DEFAULT_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        key="qwen25_3b",
        display_name="qwen2.5:3b",
        ollama_tag="qwen2.5:3b",
        default_num_ctx=4096,
        license="Qwen Research (Non-Commercial)",
        notes="Baseline",
    ),
    ModelSpec(
        key="qwen3_4b_q4",
        display_name="qwen3:4b-instruct-2507 (Q4_K_M)",
        ollama_tag="qwen3:4b-instruct-2507-q4_K_M",
        default_num_ctx=4096,
        license="Apache 2.0",
        notes="Previous winner",
    ),
    ModelSpec(
        key="qwen3_4b_q5",
        display_name="qwen3:4b-instruct-2507 (Q5_K_M)",
        ollama_tag="qwen3-4b-instruct-2507-q5_k_m",
        default_num_ctx=4096,
        license="Apache 2.0",
        notes="Higher-bit quant candidate",
    ),
    ModelSpec(
        key="gemma3_4b",
        display_name="gemma3:4b",
        ollama_tag="gemma3:4b",
        default_num_ctx=4096,
        license="Gemma Terms",
        notes="Google multimodal 4B",
    ),
    ModelSpec(
        key="phi4_mini",
        display_name="phi4-mini",
        ollama_tag="phi4-mini",
        default_num_ctx=4096,
        license="MIT",
        notes="Microsoft 3.8B instruct",
    ),
)

FIELD_KEYS: tuple[str, ...] = (
    "invoice_number",
    "invoice_date",
    "supplier_bin",
    "buyer_bin",
    "total_amount",
    "line_items_count",
    "line_items_values",
)


@dataclass(frozen=True)
class ExpectedLineItem:
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


@dataclass(frozen=True)
class ExpectedInvoice:
    doc_id: str
    pdf_path: Path
    description: str
    invoice_number: str
    invoice_date: str
    supplier_bin: str
    buyer_bin: str
    total_amount: Decimal
    line_items: tuple[ExpectedLineItem, ...]


def _load_golden_case(doc_id: str, description: str) -> ExpectedInvoice:
    json_path = REPO_ROOT / "data" / "golden_set" / f"{doc_id}.json"
    pdf_path = REPO_ROOT / "data" / "golden_set" / f"{doc_id}.pdf"
    gt = json.loads(json_path.read_text(encoding="utf-8"))["ground_truth"]
    items = tuple(
        ExpectedLineItem(
            quantity=Decimal(str(item["quantity"])),
            unit_price=Decimal(str(item["unit_price"])),
            line_total=Decimal(str(item["line_total"])),
        )
        for item in gt["line_items"]
    )
    return ExpectedInvoice(
        doc_id=doc_id,
        pdf_path=pdf_path,
        description=description,
        invoice_number=str(gt["invoice_number"]),
        invoice_date=str(gt["invoice_date"]),
        supplier_bin=str(gt["supplier"]["bin_iin"]),
        buyer_bin=str(gt["buyer"]["bin_iin"]),
        total_amount=Decimal(str(gt["total_amount"])),
        line_items=items,
    )


def build_dataset() -> list[ExpectedInvoice]:
    return [
        _load_golden_case("KZ_INV_001", "Synthetic KZ ЭСФ (RU, standard_12, 4 items)"),
        _load_golden_case("KZ_INV_002", "Synthetic KZ ЭСФ (RU, exempt, 3 items)"),
        ExpectedInvoice(
            doc_id="kz_01",
            pdf_path=REPO_ROOT / "data" / "real_samples" / "kz_01_invoiceskz_sample_1c_nds16.pdf",
            description="Real KZ 1C invoice (RU, included_16, 2 items)",
            invoice_number="1",
            invoice_date="2026-01-15",
            supplier_bin="000000000000",
            buyer_bin="000000000001",
            total_amount=Decimal("149400.00"),
            line_items=(
                ExpectedLineItem(Decimal("1"), Decimal("120000.00"), Decimal("120000.00")),
                ExpectedLineItem(Decimal("12"), Decimal("2450.00"), Decimal("29400.00")),
            ),
        ),
        ExpectedInvoice(
            doc_id="kz_05",
            pdf_path=(
                REPO_ROOT / "data" / "real_samples" / "kz_05_findh_schet_faktura_2026-112_nds12.pdf"
            ),
            description="Real KZ Счет-фактура Р-1 (RU, standard_12, 2 items)",
            invoice_number="2026-112",
            invoice_date="2026-12-22",
            supplier_bin="970340003759",
            buyer_bin="240240024022",
            total_amount=Decimal("352083.20"),
            line_items=(
                ExpectedLineItem(Decimal("12"), Decimal("18030.00"), Decimal("216360.00")),
                ExpectedLineItem(Decimal("40"), Decimal("2450.00"), Decimal("98000.00")),
            ),
        ),
        ExpectedInvoice(
            doc_id="kz_06",
            pdf_path=(
                REPO_ROOT
                / "data"
                / "real_samples"
                / "kz_06_workwork_r1_2026-114_nds12_quoted_date.pdf"
            ),
            description="Real bilingual KZ/RU Form Р-1 (quoted date, standard_12, 2 items)",
            invoice_number="2026-114",
            invoice_date="2026-05-15",
            supplier_bin="970340003759",
            buyer_bin="240240024022",
            total_amount=Decimal("1642323.20"),
            line_items=(
                ExpectedLineItem(Decimal("1"), Decimal("1250000.00"), Decimal("1250000.00")),
                ExpectedLineItem(Decimal("12"), Decimal("18030.00"), Decimal("216360.00")),
            ),
        ),
    ]


def _normalize_doc_num(val: str | None) -> str:
    if val is None:
        return ""
    cleaned = _NUM_PREFIX_RE.sub("", val.strip())
    return cleaned.strip().lower()


def _dec_equal(a: Decimal | None, b: Decimal) -> bool:
    if a is None:
        return False
    return abs(a - b) <= AMOUNT_TOL


def _match_line_items(
    actual_items: list[Any],
    expected_items: tuple[ExpectedLineItem, ...],
) -> bool:
    if len(actual_items) != len(expected_items):
        return False
    remaining = list(expected_items)
    for act in actual_items:
        matched_idx: int | None = None
        for idx, exp in enumerate(remaining):
            if (
                _dec_equal(act.quantity, exp.quantity)
                and _dec_equal(act.unit_price, exp.unit_price)
                and _dec_equal(act.line_total, exp.line_total)
            ):
                matched_idx = idx
                break
        if matched_idx is None:
            return False
        remaining.pop(matched_idx)
    return not remaining


def _run_ollama_cmd(args: list[str], timeout: int = 15) -> str:
    for binary in ("ollama", "ollama.exe"):
        try:
            proc = subprocess.run(
                [binary, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            return (proc.stdout or "").strip()
        except OSError:
            continue
    return ""


def _capture_ollama_ps() -> dict[str, str]:
    raw = _run_ollama_cmd(["ps"], timeout=15)
    lines = [line for line in raw.splitlines() if line.strip()]
    if len(lines) < 2:
        return {"raw": raw, "size": "n/a", "processor": "n/a", "context": "n/a"}

    data_line = lines[1]
    parts = re.split(r"\s{2,}", data_line.strip())
    size = parts[2] if len(parts) >= 3 else "n/a"
    processor = parts[3] if len(parts) >= 4 else "n/a"
    context = parts[4] if len(parts) >= 5 else "n/a"
    return {"raw": raw, "size": size, "processor": processor, "context": context}


def _unload_model(client: httpx.Client, model: str) -> None:
    try:
        client.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=30,
        )
    except httpx.HTTPError:
        pass
    _run_ollama_cmd(["stop", model], timeout=20)


def _unload_all_loaded(client: httpx.Client) -> None:
    try:
        resp = client.get(f"{OLLAMA_BASE_URL}/api/ps", timeout=10)
        resp.raise_for_status()
        for entry in resp.json().get("models", []):
            name = entry.get("name") or entry.get("model")
            if name:
                _unload_model(client, name)
    except httpx.HTTPError:
        pass


def _warmup_model(client: httpx.Client, model: str, num_ctx: int) -> float:
    started = time.perf_counter()
    resp = client.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={
            "model": model,
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0.0, "num_ctx": num_ctx, "num_predict": 8},
            "messages": [{"role": "user", "content": "Reply with OK."}],
        },
        timeout=180,
    )
    resp.raise_for_status()
    return round(time.perf_counter() - started, 2)


def _probe_max_gpu_ctx(
    client: httpx.Client,
    model: str,
    candidates: tuple[int, ...] = (4096, 3072, 2048),
) -> tuple[int, dict[str, str], float]:
    last_ps: dict[str, str] = {"raw": "", "size": "n/a", "processor": "n/a", "context": "n/a"}
    last_warmup = 0.0
    for ctx in candidates:
        _unload_all_loaded(client)
        time.sleep(1.0)
        last_warmup = _warmup_model(client, model, ctx)
        last_ps = _capture_ollama_ps()
        print(
            f"  [ctx probe] {model} num_ctx={ctx} -> "
            f"SIZE={last_ps['size']} | PROCESSOR={last_ps['processor']}"
        )
        if "100% GPU" in last_ps["processor"]:
            return ctx, last_ps, last_warmup
    # If none achieved 100% GPU, prefer 3072 to avoid truncating kz_06 (~2925 tokens).
    fallback_ctx = 3072 if 3072 in candidates else candidates[0]
    _unload_all_loaded(client)
    time.sleep(1.0)
    last_warmup = _warmup_model(client, model, fallback_ctx)
    last_ps = _capture_ollama_ps()
    return fallback_ctx, last_ps, last_warmup


def _format_validation_error(exc: ValidationError) -> str:
    errs = exc.errors()
    parts = []
    for err in errs[:3]:
        loc = ".".join(str(x) for x in err.get("loc", ()))
        parts.append(f"{loc}: {err.get('msg', 'invalid')}")
    suffix = f" (+{len(errs) - 3} more)" if len(errs) > 3 else ""
    return "; ".join(parts) + suffix


def _enrich_summary(
    raw_summary: dict[str, Any],
    spec: ModelSpec,
    *,
    source: str = "live",
) -> dict[str, Any]:
    docs = raw_summary["docs"]
    n = len(docs)
    total_possible_fields = 7 * n
    b_bins = int(raw_summary["supplier_bin_ok"]) + int(raw_summary["buyer_bin_ok"])
    total_fields_ok = (
        int(raw_summary["invoice_number_ok"])
        + int(raw_summary["invoice_date_ok"])
        + b_bins
        + int(raw_summary["total_amount_ok"])
        + int(raw_summary["line_items_count_ok"])
        + int(raw_summary["line_items_values_ok"])
    )
    perfect_docs = sum(
        1
        for doc in docs
        if doc.get("pydantic_ok") and all(bool(doc["checks"].get(k)) for k in FIELD_KEYS)
    )
    enriched = dict(raw_summary)
    enriched.update(
        {
            "key": spec.key,
            "display_name": spec.display_name,
            "model": raw_summary.get("model") or spec.ollama_tag,
            "license": spec.license,
            "notes": spec.notes,
            "source": source,
            "total_fields_ok": total_fields_ok,
            "total_fields_possible": total_possible_fields,
            "total_fields_pct": round(100.0 * total_fields_ok / total_possible_fields, 1)
            if total_possible_fields
            else 0.0,
            "perfect_docs": perfect_docs,
            "perfect_docs_pct": round(100.0 * perfect_docs / n, 1) if n else 0.0,
        }
    )
    return enriched


def _load_cache(cache_path: Path) -> dict[str, dict[str, Any]]:
    if not cache_path.exists():
        return {}
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    by_model: dict[str, dict[str, Any]] = {}
    if isinstance(data.get("models"), list):
        for entry in data["models"]:
            if isinstance(entry, dict) and entry.get("model"):
                by_model[str(entry["model"])] = entry
    for legacy_key in ("baseline", "candidate"):
        entry = data.get(legacy_key)
        if isinstance(entry, dict) and entry.get("model"):
            by_model.setdefault(str(entry["model"]), entry)
    return by_model


def _run_model(
    spec: ModelSpec,
    dataset: list[ExpectedInvoice],
    parsed_texts: dict[str, str],
    schema: dict[str, Any],
    num_ctx: int,
    num_predict: int,
    auto_ctx: bool,
) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    model = spec.ollama_tag
    with httpx.Client(timeout=180.0) as client:
        _unload_all_loaded(client)
        time.sleep(1.0)
        print(f"\n=== Benchmarking {spec.display_name} [{model}] (temperature=0.0) ===")
        if auto_ctx:
            chosen_ctx, ps_info, warmup_s = _probe_max_gpu_ctx(client, model)
        else:
            chosen_ctx = num_ctx
            warmup_s = _warmup_model(client, model, chosen_ctx)
            ps_info = _capture_ollama_ps()
        print(
            f"Warmup: {warmup_s:.2f}s | num_ctx={chosen_ctx} | ollama ps -> "
            f"SIZE={ps_info['size']} | PROCESSOR={ps_info['processor']} | "
            f"CONTEXT={ps_info['context']}"
        )

        for case in dataset:
            text = parsed_texts[case.doc_id]
            payload = {
                "model": model,
                "stream": False,
                "format": schema,
                "keep_alive": "10m",
                "options": {
                    "temperature": 0.0,
                    "num_ctx": chosen_ctx,
                    "num_predict": num_predict,
                },
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"Extract structured JSON from:\n\n{text}"},
                ],
            }
            started = time.perf_counter()
            raw_content = ""
            thinking_field = ""
            eval_count = 0
            eval_duration_ns = 0
            prompt_eval_count = 0
            prompt_eval_duration_ns = 0
            tok_per_s = 0.0
            pydantic_ok = False
            pydantic_error = ""
            has_think_tag = False
            checks = {key: False for key in FIELD_KEYS}
            extracted_summary: dict[str, Any] = {}

            try:
                resp = client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
                message = body.get("message") or {}
                raw_content = str(message.get("content") or "")
                thinking_field = str(message.get("thinking") or "")
                eval_count = int(body.get("eval_count") or 0)
                eval_duration_ns = int(body.get("eval_duration") or 0)
                prompt_eval_count = int(body.get("prompt_eval_count") or 0)
                prompt_eval_duration_ns = int(body.get("prompt_eval_duration") or 0)
                if eval_duration_ns > 0:
                    tok_per_s = eval_count / (eval_duration_ns / 1e9)

                lowered = raw_content.lower()
                has_think_tag = (
                    "<think>" in lowered or "</think>" in lowered or bool(thinking_field.strip())
                )

                cleaned = _extract_json_payload(raw_content)
                try:
                    json.loads(cleaned)
                    invoice = Invoice.model_validate_json(cleaned)
                    pydantic_ok = True
                except json.JSONDecodeError as exc:
                    pydantic_error = f"JSONDecodeError: {exc.msg} (pos {exc.pos})"
                except ValidationError as exc:
                    pydantic_error = _format_validation_error(exc)
                else:
                    checks["invoice_number"] = _normalize_doc_num(
                        invoice.invoice_number
                    ) == _normalize_doc_num(case.invoice_number)
                    checks["invoice_date"] = invoice.invoice_date.isoformat() == case.invoice_date
                    checks["supplier_bin"] = (invoice.supplier.bin_iin or "").strip() == (
                        case.supplier_bin
                    )
                    checks["buyer_bin"] = (invoice.buyer.bin_iin or "").strip() == case.buyer_bin
                    checks["total_amount"] = _dec_equal(invoice.total_amount, case.total_amount)
                    checks["line_items_count"] = len(invoice.line_items) == len(case.line_items)
                    checks["line_items_values"] = _match_line_items(
                        invoice.line_items, case.line_items
                    )
                    extracted_summary = {
                        "invoice_number": invoice.invoice_number,
                        "invoice_date": invoice.invoice_date.isoformat(),
                        "supplier_bin": invoice.supplier.bin_iin,
                        "buyer_bin": invoice.buyer.bin_iin,
                        "total_amount": str(invoice.total_amount),
                        "vat_mode": invoice.vat_mode,
                        "vat_amount": str(invoice.vat_amount),
                        "line_items": [
                            {
                                "qty": str(li.quantity),
                                "unit_price": str(li.unit_price),
                                "line_total": str(li.line_total),
                            }
                            for li in invoice.line_items
                        ],
                    }
            except Exception as exc:  # noqa: BLE001
                pydantic_error = f"{type(exc).__name__}: {exc}"

            wall_s = round(time.perf_counter() - started, 2)
            row = {
                "doc_id": case.doc_id,
                "description": case.description,
                "wall_s": wall_s,
                "prompt_eval_count": prompt_eval_count,
                "prompt_eval_duration_ns": prompt_eval_duration_ns,
                "eval_count": eval_count,
                "eval_duration_ns": eval_duration_ns,
                "tok_per_s": round(tok_per_s, 2),
                "has_think_tag": has_think_tag,
                "pydantic_ok": pydantic_ok,
                "pydantic_error": pydantic_error,
                "checks": checks,
                "extracted": extracted_summary,
                "raw_preview": raw_content[:300] if not pydantic_ok else "",
            }
            results.append(row)
            passed_checks = sum(1 for v in checks.values() if v)
            status = "PASS" if pydantic_ok else "FAIL"
            print(
                f"  [{case.doc_id}] {status} | fields={passed_checks}/7 | "
                f"{wall_s:5.2f}s | {tok_per_s:5.1f} tok/s | think={has_think_tag}"
                + (f" | err={pydantic_error}" if pydantic_error else "")
            )

        _unload_model(client, model)

    n = len(results)
    avg_latency = round(sum(r["wall_s"] for r in results) / n, 2) if n else 0.0
    tps_vals = [r["tok_per_s"] for r in results if r["eval_duration_ns"] > 0]
    avg_tok_s = round(sum(tps_vals) / len(tps_vals), 2) if tps_vals else 0.0
    total_eval_tokens = sum(r["eval_count"] for r in results)
    total_eval_s = sum(r["eval_duration_ns"] for r in results) / 1e9
    weighted_tok_s = round(total_eval_tokens / total_eval_s, 2) if total_eval_s > 0 else 0.0

    raw_summary = {
        "model": model,
        "num_ctx": chosen_ctx,
        "warmup_s": warmup_s,
        "ollama_ps": ps_info,
        "docs_total": n,
        "pydantic_pass": sum(1 for r in results if r["pydantic_ok"]),
        "think_tag_hits": sum(1 for r in results if r["has_think_tag"]),
        "invoice_number_ok": sum(1 for r in results if r["checks"]["invoice_number"]),
        "invoice_date_ok": sum(1 for r in results if r["checks"]["invoice_date"]),
        "supplier_bin_ok": sum(1 for r in results if r["checks"]["supplier_bin"]),
        "buyer_bin_ok": sum(1 for r in results if r["checks"]["buyer_bin"]),
        "bin_pair_ok": sum(
            1 for r in results if r["checks"]["supplier_bin"] and r["checks"]["buyer_bin"]
        ),
        "total_amount_ok": sum(1 for r in results if r["checks"]["total_amount"]),
        "line_items_count_ok": sum(1 for r in results if r["checks"]["line_items_count"]),
        "line_items_values_ok": sum(1 for r in results if r["checks"]["line_items_values"]),
        "avg_latency_s": avg_latency,
        "avg_tok_per_s": avg_tok_s,
        "weighted_tok_per_s": weighted_tok_s,
        "docs": results,
    }
    return _enrich_summary(raw_summary, spec, source="live")


def _short_cell(doc: dict[str, Any], exp: ExpectedInvoice) -> str:
    if not doc["pydantic_ok"]:
        err = doc.get("pydantic_error") or "validation failed"
        return f"FAIL ({err[:45]})"
    misses = [k for k in FIELD_KEYS if not doc["checks"][k]]
    if not misses:
        return "7/7 OK"
    parts: list[str] = []
    ext = doc.get("extracted") or {}
    for k in misses:
        if k == "line_items_values":
            items = ext.get("line_items") or []
            short = [(i["qty"], i["unit_price"], i["line_total"]) for i in items]
            parts.append(f"items={short}")
        elif k == "line_items_count":
            items = ext.get("line_items") or []
            parts.append(f"count={len(items)}/{len(exp.line_items)}")
        else:
            parts.append(f"{k}=`{ext.get(k)}`")
    return "; ".join(parts)


def _fmt_pct(k: int, total: int) -> str:
    return f"{k}/{total} ({100.0 * k / total:.1f}%)" if total else "0/0"


def _render_markdown(
    summaries: list[dict[str, Any]],
    dataset: list[ExpectedInvoice],
    q5_note: str,
) -> str:
    n = len(dataset)
    headers = [f"`{m['display_name']}`" for m in summaries]
    sep = [" :---: " for _ in summaries]

    def _row(label: str, values: list[str]) -> str:
        return f"| {label} | " + " | ".join(values) + " |"

    lines = [
        "# Local 5-Model Benchmark (GTX 1650 Ti 4 GiB VRAM)",
        "",
        "## Environment & Parameters",
        "",
        "- **Hardware**: NVIDIA GeForce GTX 1650 Ti (4 GiB VRAM)",
        "- **Ollama**: Windows host v0.40.26 | env: `OLLAMA_FLASH_ATTENTION=1`, "
        "`OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_NUM_PARALLEL=1`, `LLAMA_ARG_FIT_TARGET=256`",
        "- **Prompt / Schema**: identical production `SYSTEM_PROMPT` + strict JSON Schema "
        "(`Invoice` Pydantic v2), `temperature=0.0`, `num_predict=2048`",
        f"- **Dataset**: {n} RU/KZ invoices with line-item tables "
        "(2 synthetic KZ ЭСФ + 3 real/service KZ invoices incl. bilingual KZ/RU Form Р-1)",
        "- **Model tags tested**: "
        + ", ".join(f"`{m['model']}` ({m['source']})" for m in summaries),
    ]
    if q5_note:
        lines.append(f"- **Qwen3 Q5_K_M note**: {q5_note}")
    lines.extend(
        [
            "- **Context note**: `kz_06` uses `2484` prompt + `~441` output = `~2925` tokens; "
            "any model run at `num_ctx=2048` truncates its prompt.",
            "",
            "## 1. Master Comparison Table",
            "",
            "| Metric | " + " | ".join(headers) + " |",
            "| :--- |" + "|".join(sep) + "|",
            _row(
                "Total field accuracy",
                [f"**{m['total_fields_ok']}/{m['total_fields_possible']}** "
                 f"({m['total_fields_pct']:.1f}%)" for m in summaries],
            ),
            _row(
                "Perfect docs (`7/7` fields)",
                [f"**{m['perfect_docs']}/{n}** ({m['perfect_docs_pct']:.1f}%)" for m in summaries],
            ),
            _row(
                "Pydantic v2 validation",
                [_fmt_pct(m["pydantic_pass"], n) for m in summaries],
            ),
            _row(
                "`invoice_number`",
                [_fmt_pct(m["invoice_number_ok"], n) for m in summaries],
            ),
            _row(
                "`invoice_date`",
                [_fmt_pct(m["invoice_date_ok"], n) for m in summaries],
            ),
            _row(
                "Supplier + Buyer BIN/IIN",
                [_fmt_pct(m["supplier_bin_ok"] + m["buyer_bin_ok"], 2 * n) for m in summaries],
            ),
            _row(
                "`total_amount`",
                [_fmt_pct(m["total_amount_ok"], n) for m in summaries],
            ),
            _row(
                "`LineItem` count",
                [_fmt_pct(m["line_items_count_ok"], n) for m in summaries],
            ),
            _row(
                "`LineItem` values",
                [_fmt_pct(m["line_items_values_ok"], n) for m in summaries],
            ),
            _row(
                "Avg latency (warm, s)",
                [f"{m['avg_latency_s']:.2f}s" for m in summaries],
            ),
            _row(
                "Throughput (`eval_count / eval_duration`)",
                [f"{m['weighted_tok_per_s']:.2f} tok/s" for m in summaries],
            ),
            _row(
                "`ollama ps` VRAM / SIZE",
                [str(m["ollama_ps"]["size"]) for m in summaries],
            ),
            _row(
                "`ollama ps` PROCESSOR (% GPU)",
                [str(m["ollama_ps"]["processor"]) for m in summaries],
            ),
            _row("Actual `num_ctx`", [str(m["num_ctx"]) for m in summaries]),
            _row(
                "`<think>` tags detected",
                [f"{m['think_tag_hits']}/{n}" for m in summaries],
            ),
            _row("License", [str(m["license"]) for m in summaries]),
            "",
            "## 2. Error Diff Matrix",
            "",
            "| Doc | " + " | ".join(headers) + " |",
            "| :--- |" + "|".join(" :--- " for _ in summaries) + "|",
        ]
    )

    for idx, exp in enumerate(dataset):
        cells = [_short_cell(m["docs"][idx], exp) for m in summaries]
        lines.append(f"| `{exp.doc_id}` | " + " | ".join(cells) + " |")

    lines.append("")
    lines.extend(_render_quant_analysis(summaries))
    lines.extend(_render_verdict(summaries, n))
    return "\n".join(lines)


def _render_quant_analysis(summaries: list[dict[str, Any]]) -> list[str]:
    by_key = {m["key"]: m for m in summaries}
    q4 = by_key.get("qwen3_4b_q4")
    q5 = by_key.get("qwen3_4b_q5")
    lines = ["## 3. Quantization Analysis (`Q4_K_M` vs `Q5_K_M`)", ""]
    if not q4 or not q5:
        lines.append("Both `Q4_K_M` and `Q5_K_M` runs are required for quantization analysis.")
        lines.append("")
        return lines

    df = q5["total_fields_ok"] - q4["total_fields_ok"]
    dp = q5["perfect_docs"] - q4["perfect_docs"]
    dl = round(q5["avg_latency_s"] - q4["avg_latency_s"], 2)
    dl_pct = (100.0 * dl / q4["avg_latency_s"]) if q4["avg_latency_s"] else 0.0
    dt = round(q5["weighted_tok_per_s"] - q4["weighted_tok_per_s"], 2)
    dt_pct = (100.0 * dt / q4["weighted_tok_per_s"]) if q4["weighted_tok_per_s"] else 0.0
    q4_items = q4["line_items_values_ok"]
    q5_items = q5["line_items_values_ok"]

    q5_kz05 = next((d for d in q5["docs"] if d["doc_id"] == "kz_05"), None)
    q5_kz06 = next((d for d in q5["docs"] if d["doc_id"] == "kz_06"), None)
    kz05_status = "FIXED" if (q5_kz05 and q5_kz05["checks"]["line_items_values"]) else "STILL MISS"
    kz06_status = "FIXED" if (q5_kz06 and q5_kz06["checks"]["line_items_values"]) else "STILL MISS"

    lines.extend(
        [
            f"- **Total fields**: `Q4_K_M` {q4['total_fields_ok']}/{q4['total_fields_possible']} "
            f"({q4['total_fields_pct']:.1f}%) vs `Q5_K_M` "
            f"{q5['total_fields_ok']}/{q5['total_fields_possible']} "
            f"({q5['total_fields_pct']:.1f}%) (`{df:+d}` fields).",
            f"- **Perfect docs (7/7)**: `Q4_K_M` {q4['perfect_docs']}/5 vs "
            f"`Q5_K_M` {q5['perfect_docs']}/5 (`{dp:+d}` docs).",
            f"- **`LineItem` values**: `Q4_K_M` {q4_items}/5 vs `Q5_K_M` {q5_items}/5 "
            f"(`kz_05`: **{kz05_status}**, `kz_06`: **{kz06_status}**).",
            f"- **Latency**: `Q4_K_M` {q4['avg_latency_s']:.2f}s vs "
            f"`Q5_K_M` {q5['avg_latency_s']:.2f}s (`{dl:+.2f}s`, `{dl_pct:+.1f}%`).",
            f"- **Throughput**: `Q4_K_M` {q4['weighted_tok_per_s']:.2f} tok/s vs "
            f"`Q5_K_M` {q5['weighted_tok_per_s']:.2f} tok/s (`{dt:+.2f} tok/s`, `{dt_pct:+.1f}%`).",
            f"- **VRAM / GPU offload**: `Q4_K_M` {q4['ollama_ps']['size']} "
            f"({q4['ollama_ps']['processor']}, `num_ctx={q4['num_ctx']}`) vs "
            f"`Q5_K_M` {q5['ollama_ps']['size']} "
            f"({q5['ollama_ps']['processor']}, `num_ctx={q5['num_ctx']}`).",
            "",
        ]
    )

    q5_gpu = "100% GPU" in q5["ollama_ps"]["processor"]
    if df > 0 and q5_gpu and q5["num_ctx"] >= q4["num_ctx"]:
        takeaway = (
            f"**Worth it**: `Q5_K_M` gained `{df:+d}` field(s) while staying `100% GPU` "
            f"at `num_ctx={q5['num_ctx']}`."
        )
    elif df > 0 and not q5_gpu:
        takeaway = (
            f"**Mixed tradeoff**: `Q5_K_M` gained `{df:+d}` field(s), but lost `100% GPU` "
            f"or had to reduce `num_ctx` ({q5['num_ctx']}), hurting speed and headroom."
        )
    elif df == 0:
        takeaway = (
            "**Not worth it**: `Q5_K_M` tied `Q4_K_M` on accuracy while consuming more VRAM "
            "and running slower — stick with `Q4_K_M`."
        )
    else:
        takeaway = (
            f"**Not worth it**: `Q5_K_M` scored lower (`{df:+d}` fields) than `Q4_K_M` "
            "on this test set while using more VRAM."
        )
    lines.extend([takeaway, ""])
    return lines


def _render_verdict(summaries: list[dict[str, Any]], n: int) -> list[str]:
    def _rank_key(m: dict[str, Any]) -> tuple[int, int, int, int, int, float]:
        is_commercial = 1 if m["license"] in ("Apache 2.0", "MIT") else 0
        is_full_gpu = 1 if "100% GPU" in str(m["ollama_ps"]["processor"]) else 0
        no_trunc = 1 if int(m["num_ctx"]) >= 3072 else 0
        no_think = 1 if int(m["think_tag_hits"]) == 0 else 0
        return (
            is_full_gpu,
            no_trunc,
            no_think,
            int(m["total_fields_ok"]),
            is_commercial,
            -float(m["avg_latency_s"]),
        )

    ranked = sorted(summaries, key=_rank_key, reverse=True)
    winner = ranked[0]
    lines = [
        "## 4. Final Verdict",
        "",
        f"- **Recommended default local model (4 GiB VRAM)**: **`{winner['model']}`** "
        f"({winner['display_name']})",
        f"- **Why**: `{winner['total_fields_ok']}/{winner['total_fields_possible']}` fields "
        f"({winner['total_fields_pct']:.1f}%), `{winner['perfect_docs']}/{n}` perfect docs, "
        f"`{winner['avg_latency_s']:.2f}s` avg latency, `{winner['ollama_ps']['size']}` "
        f"(`{winner['ollama_ps']['processor']}`, `num_ctx={winner['num_ctx']}`), "
        f"license **`{winner['license']}`**, `{winner['think_tag_hits']}/{n}` `<think>` tags.",
        "- **License note**: `qwen2.5:3b` uses the Qwen Research License "
        "(non-commercial only), whereas `Qwen3-4B-Instruct-2507` (`Apache 2.0`) and "
        "`phi4-mini` (`MIT`) are clean for commercial deployment.",
        "- **Next prod step (not done here)**: keep `extractor.py` untouched until ready, "
        "then lower hardcoded `num_ctx=8192` to match the winning model's `100% GPU` context "
        "and validate on contracts/acts (`Sample 2` / `Dev Set C`).",
        "",
    ]
    return lines


def _parse_ctx_map(entries: list[str]) -> dict[str, int]:
    ctx_map: dict[str, int] = {}
    for item in entries:
        if "=" not in item:
            raise ValueError(f"Invalid --ctx-map entry (expected tag=ctx): {item}")
        k, v = item.split("=", 1)
        ctx_map[k.strip()] = int(v.strip())
    return ctx_map


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark 5 Ollama models on RU/KZ invoices")
    parser.add_argument(
        "--q5-tag",
        default="qwen3-4b-instruct-2507-q5_k_m",
        help="Ollama tag for Qwen3-4B-Instruct-2507 Q5_K_M",
    )
    parser.add_argument(
        "--q5-note",
        default="",
        help="Optional provenance note for Qwen3 Q5_K_M tag/source",
    )
    parser.add_argument(
        "--ctx-map",
        action="append",
        default=[],
        help="Override num_ctx per model tag or key (e.g. gemma3:4b=3072)",
    )
    parser.add_argument("--auto-ctx", action="store_true", help="Auto-probe 4096->3072->2048")
    parser.add_argument("--num-predict", type=int, default=2048)
    parser.add_argument("--rerun-all", action="store_true", help="Ignore cache and re-run all 5")
    parser.add_argument(
        "--reuse-cache",
        type=Path,
        default=Path("reports/model_benchmark_results.json"),
    )
    parser.add_argument(
        "--out-json",
        type=Path,
        default=Path("reports/model_benchmark_results.json"),
    )
    parser.add_argument(
        "--out-md", type=Path, default=Path("docs/model_benchmark.md")
    )
    parser.add_argument(
        "--skip-missing",
        action="store_true",
        help="Skip models not currently installed in Ollama",
    )
    args = parser.parse_args()

    models = [
        ModelSpec(
            key=s.key,
            display_name=s.display_name,
            ollama_tag=args.q5_tag if s.key == "qwen3_4b_q5" else s.ollama_tag,
            default_num_ctx=s.default_num_ctx,
            license=s.license,
            notes=s.notes,
        )
        for s in DEFAULT_MODELS
    ]
    ctx_map = _parse_ctx_map(args.ctx_map)

    cache_path = (
        args.reuse_cache if args.reuse_cache.is_absolute() else REPO_ROOT / args.reuse_cache
    )
    cached_by_model = {} if args.rerun_all else _load_cache(cache_path)

    dataset = build_dataset()
    parsed_texts = {case.doc_id: parse_pdf(case.pdf_path).text for case in dataset}
    schema = build_extraction_schema(allow_pii_placeholders=False)

    installed_tags: set[str] = set()
    if args.skip_missing:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(f"{OLLAMA_BASE_URL}/api/tags")
            r.raise_for_status()
            for entry in r.json().get("models", []):
                name = str(entry.get("name") or "")
                installed_tags.add(name)
                if name.endswith(":latest"):
                    installed_tags.add(name[:-7])

    summaries: list[dict[str, Any]] = []
    for spec in models:
        cached = cached_by_model.get(spec.ollama_tag)
        if cached is not None and len(cached.get("docs", [])) == len(dataset):
            print(f"\n=== Reusing cached results for {spec.display_name} [{spec.ollama_tag}] ===")
            summaries.append(_enrich_summary(cached, spec, source="cached"))
            continue

        if args.skip_missing and spec.ollama_tag not in installed_tags:
            print(f"\n=== Skipping {spec.display_name} [{spec.ollama_tag}] (not installed) ===")
            continue

        chosen_ctx = ctx_map.get(spec.ollama_tag, ctx_map.get(spec.key, spec.default_num_ctx))
        summary = _run_model(
            spec=spec,
            dataset=dataset,
            parsed_texts=parsed_texts,
            schema=schema,
            num_ctx=chosen_ctx,
            num_predict=args.num_predict,
            auto_ctx=args.auto_ctx and spec.ollama_tag not in ctx_map and spec.key not in ctx_map,
        )
        summaries.append(summary)

    out_json = args.out_json if args.out_json.is_absolute() else REPO_ROOT / args.out_json
    out_json.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {"models": summaries}
    if len(summaries) >= 2:
        payload["baseline"] = summaries[0]
        payload["candidate"] = summaries[1]
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    report_md = _render_markdown(summaries, dataset, args.q5_note)
    out_md = args.out_md if args.out_md.is_absolute() else REPO_ROOT / args.out_md
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(report_md, encoding="utf-8")

    print("\n" + "=" * 72)
    print(report_md)
    print(f"Saved JSON: {out_json}")
    print(f"Saved report: {out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
