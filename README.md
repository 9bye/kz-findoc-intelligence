# Automated Invoice & Contract Intelligence Engine

Financial document processing pipeline targeting **Kazakhstan FinTech** compliance (BIN/IIN mod-11 check digits, KZ IBAN ISO 13616 mod-97, 12% VAT arithmetic, PII masking, and adversarial prompt-injection guardrails).

> **Project status:** Phase 0 + Phase 1 Core are implemented and tested on branch `phase1-core`. Phases 2 and 3 (LLM extraction, eval benchmark, FastAPI, PostgreSQL/Alembic, Docker Compose) are planned next.

## Pipeline Architecture

```text
PDF invoice
   │
   ├─ 1. Parse (pypdf)            → raw text, SHA-256 hash, scan detection
   ├─ 2. PII Mask (regex)         → redact KZ IBAN, BIN/IIN, phone, email
   ├─ 3. Guardrail (scanner)      → strip zero-width chars, detect prompt injection
   ├─ 4. [Planned] LLM Extract    → Structured Outputs (Ollama / OpenAI-compatible)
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

Scenario mix for `--count 50`:
- `valid`: 30 (mix of `standard_12`, `zero_0`, `exempt`)
- `total_mismatch`: 5
- `vat_mismatch`: 5
- `date_order_invalid`: 4
- `invalid_bin_or_iban`: 3
- `prompt_injection`: 3

## Roadmap

- **Phase 0–1 (Done):** KZ schemas, `pypdf` parser, PII masking, prompt-injection guardrails, deterministic `InvoiceValidator`, reproducible 50-PDF KZ golden set, `pytest` suite, and GitHub Actions CI.
- **Phase 2 (Next):** Dual-provider LLM extraction (`Ollama qwen2.5:3b` for 4 GB VRAM laptops + OpenAI-compatible `gpt-4o-mini` / OpenRouter) with `Structured Outputs`, retry/backoff, and automated field-level eval benchmarks against the golden set.
- **Phase 3 (Planned):** Async `FastAPI` service (`POST /documents`, `GET /documents/{id}`, `GET /documents/{id}/report`), `PostgreSQL` (`SQLAlchemy 2.0 async` + `Alembic`), idempotency by `sha256`, and `Docker Compose`.
