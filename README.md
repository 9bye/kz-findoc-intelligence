# Automated Invoice & Contract Intelligence Engine

Financial document processing pipeline targeting **Kazakhstan FinTech** compliance (BIN/IIN mod-11 check digits, KZ IBAN ISO 13616 mod-97, 12% VAT arithmetic, PII masking, adversarial prompt-injection guardrails, dual-provider LLM extraction, and automated field-level evals).

> **Project status:** Phase 0, Phase 1 Core, and Phase 2 (LLM extraction + pipeline + eval suite) are implemented and tested offline on branch `phase2-extraction-evals`. Live Ollama benchmark and Phase 3 (FastAPI + PostgreSQL/Alembic + Docker Compose) are next.

## Pipeline Architecture

```text
PDF invoice
   │
   ├─ 1. Parse (pypdf)            → raw text, SHA-256 hash, scan detection
   ├─ 2. Guardrail (scanner)      → strip zero-width chars, quarantine prompt injection
   ├─ 3. PII Mask (cloud only)    → redact KZ IBAN, BIN/IIN, phone, email
   ├─ 4. LLM Extract (extractor)  → Structured Outputs (Ollama local | OpenAI-compatible)
   ├─ 5. Validate (deterministic) → Decimal math, 12% VAT, dates, BIN/IBAN, duplicates
   └─ 6. [Planned] Persist        → PostgreSQL (SQLAlchemy 2.0 async + Alembic)
```

## Implemented Modules (`src/invoice_intelligence/`)

| Module | Responsibility |
| --- | --- |
| `config.py` | Typed `pydantic-settings` config (`llm_provider`: `local` or `openai`) |
| `kz_rules.py` | Official KZ BIN/IIN mod-11 & ISO 13616 KZ IBAN mod-97 validators and deterministic generators |
| `schemas.py` | Pydantic v2 contracts (`Party`, `LineItem`, `Invoice`, `ContractMeta`) using `Decimal` for money |
| `parser.py` | `pypdf` text extraction, SHA-256 content hashing, and scanned-PDF heuristic |
| `pii.py` | Reversible deterministic masking of KZ IBAN, email, KZ phone, and 12-digit BIN/IIN |
| `guardrails.py` | EN/RU prompt-injection scanner and zero-width unicode sanitizer |
| `validator.py` | Rule-based `InvoiceValidator` producing structured and human-readable `DiscrepancyReport` |
| `dataset.py` | Reproducible synthetic KZ PDF invoice + JSON ground-truth golden-set generator |
| `extractor.py` | Dual-provider `LLMExtractor` (Ollama `/api/chat` & OpenAI-compatible `/chat/completions`) with retries & cost tracking |
| `pipeline.py` | End-to-end `InvoicePipeline` orchestrating parsing, guardrails, PII masking, extraction, and validation |
| `evals.py` | Field-level accuracy, guardrail accuracy, validation match, p50/p95 latency, and Markdown reporting |

## Quickstart

```bash
uv sync --dev
uv run ruff check .
uv run pytest --cov=invoice_intelligence --cov-report=term-missing
```

Generate a reproducible 50-PDF Kazakhstan invoice golden set (saved to gitignored `data/golden_set/`):

```bash
uv run python -m invoice_intelligence.dataset --count 50 --output data/golden_set --seed 42
```

## Running Local Evals (Ollama)

For 4 GB VRAM GPUs (e.g. GTX 1650 Ti), `qwen2.5:3b` fits comfortably on GPU; on >=6 GB VRAM you can pass `--model qwen2.5:7b`:

```powershell
winget install Ollama.Ollama
ollama pull qwen2.5:3b
uv run python -m invoice_intelligence.evals --provider local --model qwen2.5:3b --limit 5 --output reports/eval_qwen3b_smoke.json
uv run python -m invoice_intelligence.evals --provider local --model qwen2.5:3b --limit 50 --output reports/eval_qwen3b_full.json
```

## Live Smoke Benchmark (`qwen2.5:3b`, GTX 1650 Ti 4 GB VRAM, 5 PDFs)

Local inference runs **100% on GPU** (`2.2 GB` VRAM, `$0.00` cost, `~13.1 s` avg latency per invoice).

| Metric | `v1` (zero-shot) | `v2` (RU label mapping) |
| --- | --- | --- |
| Extraction success rate | 100.0% | 100.0% |
| Guardrail accuracy | 100.0% | 100.0% |
| Overall field accuracy | 84.7% | **87.1%** |
| Validation exact match | 40.0% | **60.0%** |
| `line_items_count` / `totals` | 80.0% | **100.0%** |
| `delivery_date` / `due_date` | 0.0% | 0.0% *(schema quirk below)* |
| Avg latency | 14.5 s | **13.1 s** |

**Known finding from `v2` error analysis:** Pydantic v2 emits `default: null` + `anyOf` for optional `date | None` fields (`delivery_date`, `due_date`), which causes Ollama's grammar-constrained decoding to consistently output `null` even when both dates are clearly present in the PDF text. Fixing `build_extraction_schema()` (and running the full 50-PDF benchmark) is the next iteration.

## Roadmap

- **Phase 0–1 (Done):** KZ schemas, `pypdf` parser, PII masking, prompt-injection guardrails, deterministic `InvoiceValidator`, reproducible 50-PDF KZ golden set, `pytest` suite, and GitHub Actions CI.
- **Phase 2 (Done offline, live run next):** Dual-provider LLM extractor (`Ollama` + OpenAI-compatible), end-to-end `InvoicePipeline`, field-level `evals` CLI, and offline `MockTransport` tests.
- **Phase 3 (Planned):** Async `FastAPI` service (`POST /documents`, `GET /documents/{id}`, `GET /documents/{id}/report`), `PostgreSQL` (`SQLAlchemy 2.0 async` + `Alembic`), idempotency by `sha256`, and `Docker Compose`.
