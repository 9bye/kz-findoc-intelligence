# Automated Invoice & Contract Intelligence Engine

Financial document processing pipeline targeting **Kazakhstan FinTech** compliance (BIN/IIN mod-11 check digits, KZ IBAN ISO 13616 mod-97, 12% VAT arithmetic, PII masking, adversarial prompt-injection guardrails, dual-provider LLM extraction, and automated field-level evals).

> **Project status:** Phase 0, Phase 1 Core, Phase 2 (dual-provider LLM extraction, 50-PDF Golden Set evals, 14-PDF OOD stress test, RU report — tagged `v0.3.0-phase2-evals` on `main`), and Phase 3 (Async FastAPI + PostgreSQL/SQLAlchemy 2.0 + Alembic + Docker Compose on branch `phase3-api-postgres`) are implemented and tested.

> **Project report (RU):** [PDF, 16 pages](docs/PROJECT_REPORT_RU.pdf) · [Markdown](docs/PROJECT_REPORT_RU.md) · [build & publishing guide](docs/README.md). A presentation-style technical overview of the repository snapshot `b8e8d44`: architecture, compliance and security, 50-PDF Golden Set and 14-PDF OOD results, limitations, roadmap, and reproducibility notes. All numbers are taken from `reports/`, tests, and CI; illustrations are generated programmatically.

## Pipeline Architecture

```text
PDF invoice
   │
   ├─ 1. Parse (pypdf)            → raw text, SHA-256 hash, scan detection
   ├─ 2. Guardrail (scanner)      → strip zero-width chars, quarantine prompt injection
   ├─ 3. PII Mask (cloud only)    → redact KZ IBAN, BIN/IIN, phone, email
   ├─ 4. LLM Extract (extractor)  → Structured Outputs (Ollama local | OpenAI-compatible)
   ├─ 5. Validate (deterministic) → Decimal math, 12% VAT, dates, BIN/IBAN, duplicates
   └─ 6. Persist (PostgreSQL)     → SQLAlchemy 2.0 async + Alembic (idempotent by SHA-256)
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
| `eval_ood.py` | Out-of-Distribution (OOD) evaluator for real-world KZ (1C / R-1 / scans) & international PDFs |
| `db/` | Async SQLAlchemy 2.0 ORM (`documents`, `line_items`, `validations`, `extraction_runs`), session helper, atomic `DocumentRepository` |
| `api/` | Async FastAPI service (`POST /documents`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/report`, `GET /health`) |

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

## Live Local Benchmarks (`qwen2.5:3b`, GTX 1650 Ti 4 GB VRAM)

Local inference via Ollama runs **100% on GPU** (`2.2 GB` VRAM, `$0.00` cost, zero client data leaves the machine).

### Iteration History (`v1 → v2 → v3`, 5 PDFs smoke set)

| Metric | `v1` (zero-shot) | `v2` (RU label mapping) | `v3` (strict JSON Schema) |
| --- | --- | --- | --- |
| Extraction success rate | 100.0% | 100.0% | **100.0%** |
| Overall field accuracy | 84.7% | 87.1% | **98.8%** |
| `line_items_count` / `totals` | 80.0% | 100.0% | **100.0%** |
| `delivery_date` / `due_date` | 0.0% | 0.0% | **100.0%** |
| Avg latency | 14.5 s | 13.1 s | 18.0 s *(incl. cold load)* |

**Why `v3` jumped +11.7 pp:** Pydantic v2 omits optional fields (`delivery_date`, `due_date`, `vat_mode`, `currency`, `iban`) from `required` and emits `default: null`. Ollama's grammar-constrained decoding biased optional `date | None` fields straight to `null`. Marking all object properties `required`, setting `additionalProperties: false`, and stripping `default` in `build_extraction_schema()` fixed both dates from `0% → 100%`.

### Full 50-PDF KZ Golden Set Benchmark (`v3`, `seed=42`)

| Metric | Measured Value |
| --- | --- |
| Documents | **50** (`processed=47`, `quarantined=3`, `failed=0`) |
| Extraction success rate | **100.0%** |
| Guardrail accuracy (`prompt_injection`) | **100.0%** (3/3 blocked before LLM call) |
| Overall field accuracy | **99.2%** (16/17 tracked fields at **100.0%**) |
| `vat_mode` accuracy | **87.2%** (41/47 — all 6 misses confused `zero_0` with `exempt`) |
| Validation exact match | **93.6%** (44/47) |
| Latency (avg / p50 / p95) | **13.9 s / 14.2 s / 16.7 s** |
| Tokens / Est. cost | prompt `37,058`, completion `25,511` / **`$0.00000`** |

**Scenario Recall:** `valid` (27/30 exact validation, 26/30 all fields), `total_mismatch` (5/5 detected, 17/17 fields), `vat_mismatch` (5/5 detected, 17/17 fields), `date_order_invalid` (4/4 detected), `invalid_bin_or_iban` (3/3 detected), `prompt_injection` (3/3 quarantined).

**Known Limitations (Synthetic Golden Set):**
- All 6 `vat_mode` misses are `zero_0` (`НДС (0%)`) predicted as `exempt` (`Без НДС`).
- Three `valid` documents (`KZ_INV_001`, `003`, `027`) scored `17/17` on tracked fields yet failed `validation_exact_match`, pointing to untracked line-item fields (`quantity` / `unit_price`) that should be added to field-level evals next.

### Real-World Out-of-Distribution (OOD) Stress Test (`14 PDFs`: `v3 → v4`)

To avoid overfitting to synthetic templates, the pipeline was evaluated on **14 real-world OOD PDFs** (gitignored in `data/real_samples/`): 6 Kazakhstan text invoices (`invoices.kz` 1C with 2026 **16% inclusive VAT**, `findh.org` 1C 12%/0% & 45-line multipage, `work-and-work.kz` bilingual KZ/RU R-1 form), 2 image-only KZ scans (`kz_07`, `kz_08`), and 6 international invoices (`pdfops.dev` Stripe USD + `invoice2data`: AWS USD, Coolblue EUR/NL, Free Fiber EUR/FR, Flipkart INR, Sammy US USD).

| Metric | `v3` (strict KZ-only schema) | `v4` (inclusive 12%/16% VAT + nullable BIN/IBAN + OOD prompt) |
| --- | --- | --- |
| Scan detection (`kz_07`, `kz_08`) | **100.0%** (14/14) | **100.0%** (14/14) |
| KZ text processed (`kz_01..06`) | 3/6 (50.0%) | **5/6 (83.3%)** |
| KZ text field accuracy (on processed) | 90.5% (19/21) | **91.4%** (32/35 — `kz_01`, `kz_05`, `kz_06` at **7/7**) |
| International processed (`int_09..14`) | 0/6 (0.0%) | **5/6 (83.3%)** |
| International field accuracy (on processed) | — | **82.8%** (24/29 — AWS USD & Flipkart INR at **100%**) |
| Total text PDFs processed | 3/12 (25.0%) | **10/12 (83.3%)** *(+58.3 pp)* |
| Synthetic 5-PDF smoke regression check | 98.8% | **97.6%** (`100%` extraction success) |

**Observed OOD Failure Modes on 3B Local Model (honest engineering trade-offs):**
- **Multipage 45-line invoice (`kz_03`):** timed out at `180 s` generating 45 structured `line_items` on a 4 GB GTX 1650 Ti (needs chunked/two-pass extraction or a faster/cloud model for long tables).
- **Currency-prefixed decimal (`int_09` Stripe USD):** `qwen2.5:3b` emitted `"USD 480.00"` inside a `Decimal` field, cleanly rejected by strict Pydantic parsing.
- **Multi-column 1C header (`kz_02`, `kz_04`):** `pypdf` flattened `ИИК + Кбе` right above `БИН`, causing the 3B model to place `KZ476012518540050123 17` into `supplier.bin_iin` — **and the deterministic `InvoiceValidator` caught `INVALID_SUPPLIER_BIN` automatically**, demonstrating why LLM extraction must always be gated by deterministic compliance validation.
- **Image-only scans (`kz_07`, `kz_08`):** 100% detected and routed to `scanned_needs_ocr`; optional local OCR fallback (`rapidocr-onnxruntime` + `pypdfium2`) is planned for Phase 3+.

## API Service & Docker Compose (Phase 3)

### Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service liveness and active LLM provider/model |
| `POST` | `/documents` | Upload PDF (`multipart/form-data`). Idempotent by `content_sha256` (`200` on replay). Queues via `BackgroundTasks` (`202`, default) or runs inline with `?sync=true` (`201`). Detects image-only scans (`scanned_needs_ocr`) |
| `GET` | `/documents` | Paginated document list with optional `?status=` filter |
| `GET` | `/documents/{id}` | Full record: guardrail status, PII counts, extracted invoice JSON, validation summary, and LLM run telemetry |
| `GET` | `/documents/{id}/report` | Structured + human-readable `DiscrepancyReport` (`409` if validation is unavailable yet) |

### Run Locally with Migrations

```bash
cp .env.example .env
uv run alembic upgrade head
uv run uvicorn invoice_intelligence.api.main:app --reload
```

### Run with Docker Compose

```bash
# Default: PostgreSQL 16 + FastAPI (points to host Ollama via host.docker.internal:11434)
docker compose up --build

# Optional: also start containerized Ollama
docker compose --profile local-ollama up --build
```

> **Production queue note:** `BackgroundTasks` is intentionally used for the MVP to keep the local stack minimal. For horizontal scaling and crash-safe retries in production, replace the task runner with `ARQ` or `Celery` backed by `Redis` while keeping `DocumentRepository.save_pipeline_result()` atomic.

## Roadmap

- **Phase 0–1 (Done, `v0.2.0-phase1-core`):** KZ schemas, `pypdf` parser, PII masking, prompt-injection guardrails, deterministic `InvoiceValidator`, reproducible 50-PDF KZ golden set, `pytest` suite, and GitHub Actions CI.
- **Phase 2 (Done, `v0.3.0-phase2-evals`):** Dual-provider LLM extractor (`Ollama` + OpenAI-compatible), end-to-end `InvoicePipeline`, field-level `evals` CLI, live `qwen2.5:3b` 50-PDF Golden Set benchmark (`99.2%`), 14-PDF real-world OOD benchmark (`v3 → v4`: `25% → 83.3%` processed), and Russian 16-page PDF/Markdown report (`docs/`).
- **Phase 3 (Done on `phase3-api-postgres`):** Async `FastAPI` service (`POST /documents`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/report`, `GET /health`), `PostgreSQL` (`SQLAlchemy 2.0 async` + `Alembic`), idempotency by `sha256`, and `Docker Compose`.
