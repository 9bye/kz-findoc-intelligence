# Roadmap Completion, Benchmarks & Architecture Reference

> [← Back to `README.md`](../README.md) · Related reports: [5-model LLM benchmark](model_benchmark.md) ([CSV](model_benchmark_summary.csv)) · [Phase 7 RAG benchmark](rag_benchmark.md) · [Cloud Gemini benchmark](cloud_gemini_benchmark.md) · [Technical report (RU, PDF)](PROJECT_REPORT_RU.pdf) · [Markdown](PROJECT_REPORT_RU.md)

Complete archive of completed phases (`v0.2.0` → **`v1.11.2`**), evaluation methodology and benchmark tables, module catalog, FastAPI endpoint reference, and local 4 GiB VRAM reproduction instructions for **KZ FinDoc Intelligence**.

---

## Table of Contents

1. [Roadmap & Release Completion Log (`v0.2.0` → `v1.11.2`)](#1-roadmap--release-completion-log-v020--v1112)
2. [Evaluation & Benchmark Archive](#2-evaluation--benchmark-archive)
3. [Implemented Modules Catalog (`src/invoice_intelligence/` & `web/`)](#3-implemented-modules-catalog-srcinvoice_intelligence--web)
4. [FastAPI Endpoints Reference](#4-fastapi-endpoints-reference)
5. [Reproducing Local Evals & 4 GiB VRAM Tuning](#5-reproducing-local-evals--4-gib-vram-tuning)

---

## 1. Roadmap & Release Completion Log (`v0.2.0` → `v1.11.2`)

- **Phase 0–1 (Done, `v0.2.0-phase1-core`):** KZ schemas, `pypdf` parser, PII masking, prompt-injection guardrails, deterministic `InvoiceValidator`, reproducible 50-PDF KZ golden set, `pytest` suite, and GitHub Actions CI.
- **Phase 2 (Done, `v0.3.0-phase2-evals`):** Dual-provider LLM extractor (`Ollama` + OpenAI-compatible), end-to-end `InvoicePipeline`, field-level `evals` CLI, live `qwen2.5:3b` 50-PDF Golden Set benchmark (`99.2%`), 14-PDF real-world OOD benchmark (`v3 → v4`: `25% → 83.3%` processed), and Russian 16-page PDF/Markdown report (`docs/`).
- **Phase 3 (Done, `v0.4.0-phase3-api-postgres` & `v0.4.1-phase3-reliability`):** Async `FastAPI` service, `PostgreSQL 16` (`SQLAlchemy 2.0 async` + `Alembic`), atomic `ON CONFLICT` idempotency (verified 8-way concurrent on real PG16), failure recovery & safe `?retry=true`, centralized scan guard, sanitized errors/logs, strict OOD matchers, and `Docker Compose`.
- **Phase 4 (Done, `v0.5.0-phase4-router-windowing` & `v0.6.0-phase4-ocr-fallback`):** Deterministic document router (`invoice` / `contract` / `act`), nullable `ContractActExtraction` decoupled from business validation, page windowing with token-budget guard (`ptok=4098`: `3 → 0`), optional local CPU `RapidOCR PP-OCRv5 cyrillic` fallback (`total_amount`: `19/19` on 20 real scanned contracts/acts, `kz_07`: `7/7`).
- **Phase 5 (Done, `v0.7.0-phase5-lean`):** Anti-overfit prompt/windowing leak cleanup, structured OCR (`OcrBlock`, 90°/270° auto-rotation, 2-column reading order), targeted Page-1 ROI Re-OCR (`ROI_OCR_ENABLED`), generalized hybrid reconciler (`no_invented_total_02`: `false → true`, `DEM`: `6/20 → 8/20`, `0` regressions on Sample 2 dev set), PII-safe field evidence & hard-gate `review_status`, and versioned DB/API (`Alembic 0003`, deferred OCR after SHA-256, `?force_reprocess=true`).
- **Phase 5.1 & `v0.8.0` (Done, `v0.7.1-phase5.1` & `v0.8.0-qwen3-gpu-ocr`):** Blind `Sample 3` lockbox evaluation (`v0.6.0` vs `v0.7.0`), universal router/reconciler/guardrail/evidence fixes, 5-model local LLM benchmark, switch to Apache 2.0 `qwen3:4b-instruct-2507-q4_K_M @ num_ctx=6144` with dynamic windowing, and subprocess-isolated DirectML/CUDA GPU OCR (`2.25×` faster scans, `0 MiB` VRAM leak).
- **Phase 6 (Done, `v0.9.0-phase6-hitl-ui`):** Alembic `0004` HITL audit columns, `PATCH /documents/{id}/review` (immutable run history), `GET /metrics/summary`, `GET /documents` review/type filters, and modular Streamlit HITL Review UI + in-memory PDF `bbox` evidence viewer & Quality Dashboard.
- **Blind `Sample 4` Lockbox Evaluation (Done):** `21` unseen real public PDFs (`0` SHA-256 overlap, `qwen3:4b`), Router `52.4% → 81.0%`, DirectML GPU OCR `2.23×` faster (`p95 2.93×`), `doc_FAR=0.0%` (`3/21` auto-accepted).
- **Phase 7 (Done, `v1.0.0-phase7-pgvector-rag`):** Local `pgvector` Hybrid RAG + Grounded Contract Q&A (`Alembic 0005`, `pgvector/pgvector:pg16`, `bge-m3` with `keep_alive=0`, BM25 + Cosine RRF, `GET /documents/{id}/chunks`, `POST /documents/{id}/qa`, UI Q&A expander, `12/12` Recall@5, `100%` grounding & refusal, `0 MiB` VRAM leak).
- **`v1.0.1` Hygiene Core (Done, `v1.0.1-hygiene-core`):** Universal garbled embedded-OCR detector, KZ/RU POA preamble date exclusion, null-safe blank template normalization on `ContractActExtraction`, and tightened `math_tolerance=0.05`.
- **Phase 8 Live Web Demo & Hardening (Done, `v1.1.0` → `v1.4.0`):** Vercel Services (`Next.js 16` + `FastAPI`), Neon Postgres `pgvector` with safe auto-migrations, Gemini API Free Tier with automatic model failover (`gemini-3.5-flash-lite`), `AbortController` race-safe fetching, `DELETE /documents/{id}` with inline confirmation, cross-instance `DatabaseRateLimiter` (`Alembic 0006`), Kazakhstan 2026 Tax Code VAT rates (`16%` / `10%` / `5%` + legacy `12%`), Streamlit retirement, and Vitest + React Testing Library CI checks.
- **Code Review Hardening, Integrity & Cloud Benchmark (Done, `v1.8.0` → `v1.10.1`):**
  - `v1.8.0`: Dynamic Alembic head + `GET /ready`, stale `pending`/`processing` reclamation (>300 s), HITL override preservation on failed reprocess, reconciler VAT regex fixes, `window_truncated` / unread-scan downgrade to `needs_review`, stopword-filtered OR `to_tsquery` for Postgres FTS, stateful cross-page `PIIMasker` (spaced IBAN/BIN & KZ landlines), strict numeric grounding in `verify_citation`, `AbortController`/docId guards & `unknown` VAT localization.
  - `v1.9.0`: Critical invoice fields + counterparty role-swap detection, `pg_advisory_xact_lock` in `DatabaseRateLimiter`, business duplicate detection (`DUPLICATE_DOCUMENT`), `VAT_RATE_DATE_MISMATCH` warning + 2026 16% dataset generator, chunked 64 KiB upload cap, SQL aggregate `/metrics/summary`, `postgres-check` (`pgvector/pgvector:pg16`) CI job.
  - `v1.10.0`: Warning-only compliance banner, exempt/`zero_0` VAT text grounding, clean override reset when switching away from `"edited"`, English comma-thousands parsing in `rag/qa.py`, safe vector-only CTE when `q_or` is empty, landing localization & status badges.
  - `v1.10.1`: Live Neon showcase cleanup and measured Cloud Gemini 3.5 Flash-Lite benchmark ([cloud_gemini_benchmark.md](cloud_gemini_benchmark.md)).
- **Sky-Cyan Landing Redesign, FAQ, Typography & Direct Contact (Done, `v1.11.0` → `v1.11.2`):**
  - `v1.11.0`: Redesigned landing page in an airy sky-cyan palette (Light mode default + glacial slate-teal Dark mode, zero navy blue), added plain-language 3-step explainer (`#how-it-works`), supported documents strip, and interactive trilingual RU/KK/EN FAQ accordion (`FaqAccordion.tsx`).
  - `v1.11.1`: Switched typography to `Manrope` + `JetBrains Mono` (full `latin` / `cyrillic` / `cyrillic-ext` Kazakh alphabet support).
  - `v1.11.2`: Added direct Telegram contact button (`https://t.me/rauanyan`) with custom gradient SVG badge (`TelegramIcon.tsx`) across header, hero, FAQ CTA card, and footer (`14/14` Vitest tests).
- **Optional Backlog (Commercial B2B SaaS Stage):**
  - Authentication/RBAC + `organization_id` tenant isolation with PostgreSQL RLS.
  - Cloud multimodal Vision / OCR worker for scanned PDFs on Vercel.
  - Async job queue (`ARQ` / `Celery` + `Redis`) replacing FastAPI `BackgroundTasks`.
  - Immutable `review_events` table + post-edit deterministic re-validation.
  - Multi-document PDF splitting (`b01–b03`, `d03`).
  - Nullable `Invoice` extraction for blank international forms (`s4_d01`).
  - Controlled A/B test of two-pass `line_items` extraction on long tables (`kz_03`).
  - Fresh 100+ real-document blind holdout.

---

## 2. Evaluation & Benchmark Archive

### 2.1 Iteration History (`v1 → v2 → v3`, 5 PDFs smoke set, `qwen2.5:3b`)

| Metric | `v1` (zero-shot) | `v2` (RU label mapping) | `v3` (strict JSON Schema) |
| --- | --- | --- | --- |
| Extraction success rate | 100.0% | 100.0% | **100.0%** |
| Overall field accuracy | 84.7% | 87.1% | **98.8%** |
| `line_items_count` / `totals` | 80.0% | 100.0% | **100.0%** |
| `delivery_date` / `due_date` | 0.0% | 0.0% | **100.0%** |
| Avg latency | 14.5 s | 13.1 s | 18.0 s *(incl. cold load)* |

**Why `v3` jumped +11.7 pp:** Pydantic v2 omits optional fields (`delivery_date`, `due_date`, `vat_mode`, `currency`, `iban`) from `required` and emits `default: null`. Ollama's grammar-constrained decoding biased optional `date | None` fields straight to `null`. Marking all object properties `required`, setting `additionalProperties: false`, and stripping `default` in `build_extraction_schema()` fixed both dates from `0% → 100%`.

### 2.2 Full 50-PDF KZ Golden Set Benchmark (`v3`, `qwen2.5:3b`, `seed=42`)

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

### 2.3 Real-World Out-of-Distribution (OOD) Stress Test (`14 PDFs`: `v3 → v4`, `qwen2.5:3b`)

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

**Observed OOD Failure Modes on 3B Local Model:**
- **Multipage 45-line invoice (`kz_03`):** timed out at `180 s` generating 45 structured `line_items` on a 4 GB GTX 1650 Ti (needs chunked/two-pass extraction or a faster/cloud model for long tables).
- **Currency-prefixed decimal (`int_09` Stripe USD):** `qwen2.5:3b` emitted `"USD 480.00"` inside a `Decimal` field, cleanly rejected by strict Pydantic parsing.
- **Multi-column 1C header (`kz_02`, `kz_04`):** `pypdf` flattened `ИИК + Кбе` right above `БИН`, causing the 3B model to place `KZ476012518540050123 17` into `supplier.bin_iin` — **and the deterministic `InvoiceValidator` caught `INVALID_SUPPLIER_BIN` automatically**.
- **Image-only scans (`kz_07`, `kz_08`):** 100% detected and routed to `scanned_needs_ocr` when `OCR_ENABLED=false`. With `OCR_ENABLED=true` (`RapidOCR PP-OCRv5 cyrillic`, CPU, `0 VRAM`), **`kz_07` scores 7/7 (100%)** in `5.9 s` CPU OCR, and `kz_08` (`4.3 s` CPU OCR) extracts end-to-end while `InvoiceValidator` catches the known 1C header BIN/VAT issue (`SUBTOTAL_MISMATCH`, `VAT_MISMATCH`, `INVALID_SUPPLIER_BIN`).

### 2.4 Real-World OOD Sample 2: Scanned KZ Contracts & Acts (`20 PDFs`, `113 pages`)

A second real-world holdout set (gitignored in `data/real_samples/collected/` and `ocr_derived/`) tests **17 scanned Kazakhstan charity supply contracts** (up to 10 pages, ~26k chars Cyrillic) and **3 free-form acts** with handwritten numbers and dates:

- **Original scans (`collected/`, `OCR_ENABLED=false`):** **20/20 (100%)** detected as `scanned_needs_ocr`, **0 LLM calls**, **0 `pypdf` warnings**.

| Metric (`evaluate.py`, `qwen2.5:3b`) | Baseline (`main`, Tesseract) | Phase 4a (`v0.5.0`, Tesseract) | Phase 4b (`v0.6.0`, **RapidOCR `cyrillic v5`**) |
| --- | --- | --- | --- |
| Document Router | — | 20/20 (`17 contract`, `3 act`) | **20/20 (`17 contract`, `3 act`)** |
| `processed` | 19/20 | 20/20 | **20/20 (100.0%)** |
| Silent `ptok=4098` overflow | 3 docs (`01, 10, 15`) | **0** | **0** |
| **`total_amount`** | 12/19 (63.2%) | 18/19 (94.7%) | **`19/19 (100.0%)`** |
| **`currency`** | 19/20 (95.0%) | 20/20 (100.0%) | **`20/20 (100.0%)`** |
| **`document_date`** | 5/20 (25.0%) | 4/20 (20.0%) | **`6/20 (30.0%)`** |
| **`document_number`** | 4/17 (23.5%) | 6/17 (35.3%) | **`6/17 (35.3%)`** *(much cleaner strings)* |
| `no_invented_total_02` | `false` | `false` | `false` *(unit-price-only `9M` on 3B)* |
| CPU OCR latency (113 pages) | — | — | `6.0 s/page` (`683.4 s` total, `0 VRAM`) |
| Avg LLM latency | `37.3 s` | **`26.1 s`** | `30.2 s` |

**Honest Remaining Limitations (Sample 2):**
- **Handwritten dates & numbers** (`document_date: 30.0%`, `document_number: 35.3%`): `RapidOCR cyrillic v5` eliminated Tesseract's garbled tokens and read Kazakh `Қ` accurately, yet handwritten digits still cause 1-character confusions.
- **Unit-price-only contract (`kz_ext_02`):** solved in Phase 5 by the sentence-scoped unit-price guard (see below).

### 2.5 Phase 5 Lean Anti-Overfit Ablation (Dev Set Sample 2, 20 PDFs, 113 pages)

> **Methodological note:** Both Sample 1 and Sample 2 are **Development Sets** (not blind holdouts) because error inspection informed Phase 5 design. All literal Sample 1/2 prompt examples and hardcoded windowing rules were scrubbed first (`A0-clean`) before running the ablation below (`qwen2.5:3b`, `0` `ptok=4098` overflows).

| Configuration | DEM | All Fields | `total_amount` | `currency` | `document_date` | `document_number` | `no_invented_total_02` | `null_specificity` | `hallucination_rate` | `doc_cov / doc_FAR` | Regressions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `A0_phase4b` (pre-scrub baseline) | 6/20 (30.0%) | 54/80 (67.5%) | 19/19 | 20/20 | 6/20 | 6/17 | `false` | 3/4 (75.0%) | 0.013 | 0.00 / — | — |
| `A_clean_E2_E4` (clean prompt + structured/ROI OCR) | 6/20 (30.0%) | 57/80 (71.3%) | 19/19 | 20/20 | 6/20 | 9/17 | `false` | 3/4 (75.0%) | 0.013 | 0.00 / — | 0 |
| `+E1_amounts` (sentence-scoped unit-price guard) | 6/20 (30.0%) | 58/80 (72.5%) | 19/19 | 20/20 | 6/20 | 9/17 | **`true`** | **4/4 (100.0%)** | **0.000** | 0.00 / — | 0 |
| **`A_full (+E5)`** (+ header grounding & evidence gates) | **8/20 (40.0%)** | **61/80 (76.3%)** | **19/19** | **20/20** | **8/20** | **10/17** | **`true`** | **4/4 (100.0%)** | **0.000** | **0.10 / 0.00** *(field: 0.738 / 0.102)* | **0** |

- **Leave-One-Out verification:** `LOO (-E1)` reverts `no_invented_total_02=false`, `null_specificity=3/4`, and `hallucination_rate=0.0149`; `LOO (-E3_hdr)` drops DEM back to `6/20`, `document_date` to `6/20`, and `document_number` to `9/17` (`hallucination_rate=0.1184`, `field_FAR=0.1746`).
- **CPU OCR latency (`E2+E4`):** `796.2 s` total (`7.05 s/page`, `+16.5%` vs Phase 4b `6.05 s/page`, `0 VRAM`).
- **Sample 1 scan regression (clean prompt):** `kz_07` scores **`6/6`** (`review_status="auto_accepted"`, OCR `4.43 s`); `kz_08` scores **`6/7`** with `supplier_bin=true` recovered without any prompt example (`review_status="rejected"`, OCR `4.20 s`).
- **5-PDF Golden Set smoke:** `100.0%` extraction success & guardrail accuracy, `96.5%` overall field accuracy (`avg 19.8 s`).

### 2.6 Blind `Sample 3` Lockbox Evaluation (`v0.6.0` vs `v0.7.0`, 22 Unseen PDFs)

Executed under a strict one-way lockbox protocol (`REFERENCE_JSON_SHA256=d3a3c4a46f872d2f8d5b70d85fbab6bfb9d916c3742f9cdaa0cbc5971a8e6cf4`, **`0` SHA-256 overlap** with Golden Set / Sample 1 / Sample 2, frozen `git worktree` checkouts, cold CPU `RapidOCR PP-OCRv5 cyrillic`, `qwen2.5:3b`). Dataset: **`N=22`** (`21 real_public` + `1 real_stress_transform`).

| Metric | `v0.6.0-phase4-ocr-fallback` | `v0.7.0-phase5-lean` | Δ |
| --- | --- | --- | --- |
| `processed` | `20/22` | `19/22` | `-1` |
| **`DEM` (all 22 PDFs)** | `5/22` (`22.7%`) | **`7/22` (`31.8%`)** | **`+9.1 pp`** |
| **`DEM` (`real_public`, N=21)** | `4/21` (`19.0%`) | **`6/21` (`28.6%`)** | **`+9.5 pp`** |
| `all_fields` (`k/88`) | `57/88` (`64.8%`) | `55/88` (`62.5%`) | `-2.3 pp` |
| **Stratum C (KZ Invoices/ESF, N=4)** | `DEM 1/4`, `12/16` fields | **`DEM 3/4 (75.0%)`, `15/16 (93.8%)`** | **`0` regressions** |
| **`vat_mode`** | `6/22` (`27.3%`) | **`11/22` (`50.0%`)** | **`+22.7 pp`** |
| `router` | `13/22` (`59.1%`) | `13/22` (`59.1%`) | `0` |
| `doc_FAR` / `field_FAR` | `0` false doc auto-accepts | **`0/22` doc auto-accepts (`0` `doc_FAR`)** / `8/36` (`22.2%`) `field_FAR` | — |
| Regressions (`v0.7.0` vs `v0.6.0`) | — | **`5`** | **`PARTIAL_SUCCESS`** |

**Root causes surfaced only by the blind lockbox:**
- False `unit_price_only_demoted` triggers in `reconciler.py` on table headers without a period (`s3_b04`, `s3_d01`, `s3_d02` — 3 of 5 regressions).
- Router misses on Kazakh contracts, Russian Form Р-1 acts, and `Klarna` invoice (`9/22` routed to the wrong schema).
- False `prompt_injection` quarantine on a Kazakh subsidy addendum (`s3_a02`) in both `v0.6.0` and `v0.7.0`.
- `ReadTimeout` on the 8-page Kazakh scan (`s3_a08`, 2 of 5 regressions).

### 2.7 5-Model Local LLM Benchmark on 4 GiB VRAM (GTX 1650 Ti)

Full methodology, error-diff matrix, quantization analysis (`Q4_K_M` vs `Q5_K_M`), and raw CSV: [model_benchmark.md](model_benchmark.md) · [model_benchmark_summary.csv](model_benchmark_summary.csv). Evaluated on 5 RU/KZ invoices (`35` key fields, `temperature=0.0`, `100% GPU`, `0/5 <think>` tags):

| Model | License | `num_ctx` | VRAM (`100% GPU`) | Field Accuracy | Perfect (`7/7`) | Pydantic | Avg Latency (`tok/s`) |
| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`qwen3:4b-instruct-2507-q4_K_M`** *(default)* | **Apache 2.0** | `4096` | `2.9 GB` | **`33/35` (`94.3%`)** | **`3/5`** | **`5/5`** | `20.02 s` (`36.27 tok/s`) |
| `qwen2.5:3b` *(prev. baseline)* | Qwen Research *(Non-Commercial)* | `4096` | `2.1 GB` | `30/35` (`85.7%`) | `1/5` | `5/5` | `13.92 s` (`50.65 tok/s`) |
| `qwen3:4b-instruct-2507 (Q5_K_M)` | Apache 2.0 | `2048`\* | `3.1 GB` | `26/35` (`74.3%`) | `3/5` | `4/5` | `14.84 s` (`37.00 tok/s`) |
| `gemma3:4b` | Gemma Terms | `4096` | `2.8 GB` | `26/35` (`74.3%`) | `2/5` | `4/5` | `16.91 s` (`40.04 tok/s`) |
| `phi4-mini` | MIT | `4096` | `2.8 GB` | `24/35` (`68.6%`) | `2/5` | `5/5` | `13.76 s` (`39.78 tok/s`) |

*\*`Q5_K_M` hit `HTTP 400` on `kz_06` (`2484` prompt tok > `2048`); on the 4 shared docs it scored `26/28` vs `Q4_K_M` `27/28`. `LLAMA_ARG_FIT_TARGET=256` unlocks `100% GPU` up to **`num_ctx=6144`** (`3.1 GB`, `744–847 MiB` free VRAM).*

### 2.8 Phase 5.1 & `Qwen3-4B` Upgrade (`Dev Set C`, 11 Targeted Docs + `kz_ext_02`)

> **Methodological note:** Once `Sample 3` errors were inspected to build Phase 5.1 universal fixes, `Sample 3` ceased to be a blind holdout and is tracked strictly as **`Dev Set C`**.

| Metric (11 targeted `Dev Set C` docs) | `v0.7.0` (`qwen2.5:3b`) | `v0.7.1` Phase 5.1 (`qwen2.5:3b`) | **`v0.8.0` (`qwen3:4b @ 6144`)** |
| --- | :---: | :---: | :---: |
| `processed` | `9/11` | `11/11` | **`11/11`** |
| `router` | `2/11` | `11/11` | **`11/11`** |
| **`DEM`** | `1/11` | `2/11` | **`4/11`** *(2× vs Phase 5.1, 4× vs v0.7.0)* |
| **`all_fields`** | `19/44` (`43.2%`) | `28/44` (`63.6%`) | **`35/44` (`79.5%`)** *(+15.9 pp from Qwen3-4B)* |
| `doc_auto_accepted (errors)` | `0/11` (`0`) | `2/11` (`0`) | **`2/11` (`0`)** *(`0% doc_FAR`)* |
| `field_FAR` | `9/21` (`42.9%`) | `8/31` (`25.8%`) | **`7/32` (`21.9%`)** |
| `max prompt_tokens` | `7250` | `7032` | **`4754`** *(`0` HTTP 400 under `num_ctx=6144`)* |
| `avg LLM latency` | `15.7 s` | `9.6 s` | `23.8 s` |

- **`kz_ext_02` unit-price-only guard:** continues to **PASS** (`total_amount=null`, `unit_price=9000000`).

### 2.9 Local GPU OCR on 4 GiB VRAM (DirectML + Subprocess Isolation)

Benchmarked back-to-back on two real scans (`s3_a08`, 8-page KZ scan → `s3_d01`, 90°-rotated scan) with `qwen3:4b-instruct-2507-q4_K_M @ num_ctx=6144`:

| Mode | `s3_a08` OCR | `s3_a08` LLM | `s3_a08` E2E | `s3_d01` OCR | VRAM after OCR | VRAM during LLM |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **CPU** (`onnxruntime`) | `73.84 s` | `38.1 s` | `115.4 s` | `14.99 s` | `94 MiB` | `3089 / 4096 MiB` (`100% GPU`) |
| **In-Process DirectML** *(rejected)* | `27.63 s` | `112.7 s` *(WDDM thrash)* | `143.2 s` | `5.79 s` | `1274 → 1948 MiB` *(leak)* | `3917 / 4096 MiB` (`19 MiB` free) |
| **Subprocess DirectML** *(shipped)* | **`32.81 s`** (`2.25×` faster) | **`44.18 s`** *(incl. ~6s cold reload)* | **`80.10 s`** (`-35.3 s`) | **`8.40 s`** (`1.78×` faster, E2E `31.94 s`) | **`94 MiB`** *(`0 MiB` leak)* | **`3089 / 4096 MiB`** *(`847 MiB` free, `100% GPU`)* |

- **Why subprocess isolation was required:** on Windows WDDM/D3D12, `onnxruntime-directml` retains allocator pools for the lifetime of the process (`gc.collect()` freed `0 MiB`). Running GPU OCR inside a short-lived worker subprocess (`python -m invoice_intelligence.ocr`, ephemeral temp dir wiped on exit with no persistent PII) + scan-only best-effort Ollama unload returns VRAM to `94 MiB` after every scan.
- **Upstream fix & fidelity:** includes a targeted workaround for `RapidOCR 3.10.1` passing `OmegaConf DictConfig` instead of `dict` to DirectML; OCR output matched CPU verbatim (`s3_a08`: `12,632` chars, `avg_conf=0.9554`; `s3_d01`: `1,591` chars, `avg_conf=0.9479`).

### 2.10 Blind `Sample 4` Lockbox Evaluation (`v0.7.0` vs `v0.9.0`, 21 Unseen Real Public PDFs, `qwen3:4b`)

Executed under the one-way lockbox protocol (`REFERENCE_JSON_SHA256=84e6bf5d1e2892bb1da698ae96afb4f1cd699cebc0aedab0c85607ffdf9da3aa`, **`0` SHA-256 overlap** with Golden Set / Sample 1 / Sample 2 / Sample 3, frozen `git worktree` checkouts, cold start at `3849 MiB` free VRAM, `qwen3:4b-instruct-2507-q4_K_M`). Verdict: **`PARTIAL_SUCCESS`**.

| Metric | `v0.7.0-phase5-lean` (CPU OCR, `num_ctx=8192`) | `v0.9.0-phase6-hitl-ui` (DirectML GPU OCR, `num_ctx=6144`) | Δ |
| --- | :---: | :---: | --- |
| **Document Router (`document_type`)** | `11/21` (`52.4%`) | **`17/21` (`81.0%`)** | **`+28.6 pp`** |
| **`clean_single_doc_only` (`N=17`) `DEM / all_fields`** | `8/17 (47.1%)` / `50/68 (73.5%)` | **`8/17 (47.1%)` / `51/68 (75.0%)`** | **`0` / `+1.5 pp`** |
| **All 21 PDFs `DEM / all_fields`** | `9/21 (42.9%)` / `59/84 (70.2%)` | `8/21 (38.1%)` / `56/84 (66.7%)`\* | `-4.8 pp` / `-3.6 pp`\* |
| **`doc_coverage / doc_FAR` (Auto-accepted)** | `3/21 (14.3%)` / `0.0%` | **`3/21 (14.3%)` / `0.0%` (`0/3` errors)** | **`0` false accepts** |
| `hallucination_rate` | `16.7%` | **`14.1%`** | **`-2.6 pp`** |
| **OCR latency (scans total / p95)** | `430.1 s` / `136.8 s` | **`193.0 s` / `46.7 s`** | **`2.23×` (`p95 2.93×`)** |
| **E2E latency (total / p95)** | `1127.7 s` / `167.7 s` | **`810.7 s` / `76.9 s`** | **`-28.1%` (`p95 2.18×`)** |
| `VRAM free / Timeouts` | `752 MiB` / `0` | **`854 MiB` (`0 MiB` leak) / `0`** | `0` timeouts |

*\*4 of 6 formal regressions were page-2 selection on multi-act PDFs (`s4_b01`, `s4_b03`) where two separate R-1 acts are bundled in one PDF.*

**`v1.0.1` universal hygiene fixes prompted by Blind `Sample 4`:**
- **Garbled embedded-OCR detector** (`is_garbled_ocr_text()` in `parser.py`): `0` false positives across `35` text PDFs and caught `3/3` corrupted embedded-OCR PDFs (`s4_a01`, `s4_c05`, `s4_d04`).
- **KZ/RU POA preamble date exclusion** (`reconciler.py`): ignores power-of-attorney dates (`сенімхат` / `доверенность`) in the `[-40, +100]` char window before `document_date_from_p1_header` override (fixes `s4_a05`).
- **Null-safe blank template normalization** (`ContractActExtraction` in `schemas.py`): normalizes `"___"`, `"-"`, `"null"`, and `buyer: None` placeholders to `None` / `ExtractedParty()`.
- **Tightened tiyin math tolerance** (`config.py`): `Decimal("1.00")` → `Decimal("0.05")`.
- *Methodological note:* after post-seal root-cause inspection, `Sample 4` is no longer a blind holdout for future code tuned on its findings.

### 2.11 Phase 7 Local `pgvector` Hybrid RAG & Grounded Contract Q&A (`bge-m3` + `qwen3:4b`)

Full report: [rag_benchmark.md](rag_benchmark.md) · harness: [../scripts/eval_rag.py](../scripts/eval_rag.py). Benchmarked on **3 real bilingual RU+KK KZ contracts** (`52` pages, `234` PII-masked chunks `1000/180`, `16` manually verified questions: `12` answerable + `4` unanswerable):

| Metric | Measured Value |
| --- | :---: |
| **BM25 Lexical `Recall@5`** | `11/12 (91.7%)` *(missed `u_03`, 24p UralOil Appendix 1)* |
| **Vector-only `bge-m3` `Recall@5`** | **`12/12 (100.0%)`** |
| **Hybrid RRF (BM25 + `bge-m3`) `Recall@5`** | **`12/12 (100.0%)`** |
| **Citation Grounding Rate** | **`12/12 (100.0%)`** *(exact page + substring/token overlap)* |
| **Answer Fact Hit Rate (RU+KK)** | **`12/12 (100.0%)`** |
| **Unanswerable Refusal Rate** | **`4/4 (100.0%)`** *(`0` hallucinations)* |
| **Q&A Latency (`avg / p95`)** | `19.01 s / 26.18 s` |
| **4 GiB VRAM Isolation (`nvidia-smi`)** | `3849 MiB` start → **`3849 MiB`** after `bge-m3` (`keep_alive=0`, **`0 MiB` leaked**) → `852 MiB` end (`qwen3:4b` warm) |

### 2.12 Live Cloud Production Benchmark (`v1.10.0`, Vercel + Neon `pgvector` + Gemini 3.5 Flash-Lite)

Full report: [cloud_gemini_benchmark.md](cloud_gemini_benchmark.md). Measured on `https://kz-findoc-intelligence.vercel.app` using 5 synthetic 2026 KZ Tax Code invoices (`16%` / `0%` / `exempt`, text-layer PDFs, `seed=2026`, `PII_MASKING_ENABLED=true`):

| Metric | Measured Value |
| --- | :---: |
| **Field Accuracy (`compare_invoices`, 17 fields)** | **`85/85 (100.0%)`** |
| **Document Exact Match** | **`5/5 (100.0%)`** |
| **Discrepancy Exact Match** | **`5/5 (100.0%)`** |
| **Review Gate** | `2/2` valid → `auto_accepted` (`zero_0` & `standard_16`), `3/3` invalid → `rejected` |
| **Avg LLM Latency (5 new / 6 total in Neon)** | **`3.0 s` / `2.8 s`** (`1.56 – 5.22 s`) |
| **Live `hybrid_pgvector` RAG Q&A (answerable)** | `answered=true`, `grounding_verified=true`, `lexical_score=0.3`, `vector_score=0.706`, `1.22 s` |
| **Live `hybrid_pgvector` RAG Q&A (unanswerable)** | `answered=false`, `grounding_verified=true`, `0.51 s` |

> **Scope note:** synthetic text-layer sample (`n=5` new + `KZ_INV_050.pdf`); real scanned document behavior is better represented by `Blind Sample 4` above.

---

## 3. Implemented Modules Catalog (`src/invoice_intelligence/` & `web/`)

| Module | Responsibility |
| --- | --- |
| `config.py` | Typed `pydantic-settings` config (`llm_provider`: `local` or `openai`, default local `qwen3:4b-instruct-2507-q4_K_M` @ `ollama_num_ctx=6144`, `math_tolerance=0.05`, `ocr_device`: `auto\|cpu\|cuda\|dml`, `ocr_release_gpu_after_doc`, RAG settings: `rag_enabled`, `ollama_embed_model=bge-m3`, `rag_embed_dim=1024`) |
| `kz_rules.py` | Official KZ BIN/IIN mod-11 & ISO 13616 KZ IBAN mod-97 validators and deterministic generators |
| `schemas.py` | Pydantic v2 contracts (`Party`, `LineItem`, `Invoice`, `ContractMeta`) with KZ 2026 Tax Code `VatMode` (`standard_16`/`included_16`, `standard_10`/`included_10`, `standard_5`/`included_5`, legacy `12%`, `zero_0`, `exempt`, `other_tax`) plus nullable `ExtractedParty` & `ContractActExtraction` |
| `parser.py` | Page-level `pypdf` extraction, SHA-256 hashing, early `PdfPageLimitError`, universal `is_garbled_ocr_text()` corruption detector, structured `OcrBlock` |
| `ocr.py` | Optional pluggable ONNX OCR (`RapidOcrEngine`, `PP-OCRv5 cyrillic` + `pypdfium2`) supporting CPU, Windows DirectML (`onnxruntime-directml`), and CUDA (`onnxruntime-gpu`) with subprocess VRAM isolation (`0 MiB` leak on 4 GiB VRAM), `needs_quarter_turn()` auto-rotation & 2-column reading order |
| `roi_ocr.py` | Title-anchored Page-1 300 DPI ROI crop, 1–6° deskew, mild CLAHE, safe `box_thresh` restore & non-regression merge (`ROI_OCR_ENABLED`) |
| `router.py` | Deterministic `classify_document()` routing `invoice` / `contract` / `act` from pages 1–2 |
| `windowing.py` | High-signal `select_page_window()` and `max_window_chars_for_ctx(num_ctx)` calibrated for Cyrillic (`0.62 tok/char`) |
| `pii.py` | Stateful reversible masking of KZ IBAN (incl. spaced/hyphenated), email, KZ mobile/landline phones, and 12-digit BIN/IIN |
| `guardrails.py` | EN/RU prompt-injection scanner and zero-width unicode sanitizer |
| `reconciler.py` | Sentence-scoped unit-price vs total guard, RU/KZ/EN VAT mode reconciliation (ignoring `"без НДС"`), BIN/IBAN cleanup, RU/KZ POA preamble date exclusion & cross-page annex completion |
| `validator.py` | Rule-based `InvoiceValidator` producing `DiscrepancyReport` incl. `VAT_RATE_DATE_MISMATCH` and `DUPLICATE_DOCUMENT` |
| `evidence.py` | PII-masked `FieldEvidence` spans, counterparty role-conflict detection, exempt/`zero_0` VAT grounding, and hard-gate `review_status` |
| `dataset.py` | Reproducible synthetic KZ PDF invoice + JSON ground-truth generator (2026 `16%` VAT) |
| `extractor.py` | Dual-provider `LLMExtractor` (Ollama `/api/chat` + OpenAI-compatible `/chat/completions`) with retries, failover & cost tracking |
| `pipeline.py` | End-to-end `InvoicePipeline` orchestrating parse, scan-only Ollama VRAM unload before GPU OCR, routing, windowing, guardrails, PII masking, extraction, reconciliation, validation & evidence gates |
| `evals.py` / `eval_ood.py` / `eval_suite.py` | Field-level accuracy, OOD evaluation, Wilson 95% CI, `doc_FAR`, null specificity, hallucination rate & regression tracking |
| `db/` | Async SQLAlchemy 2.0 ORM (`documents`, `line_items`, `validations`, `extraction_runs`, `document_chunks` with `vector(1024)` HNSW + `search_tsv` GIN, `rate_limit_events`, Alembic `0001`–`0006`), dynamic Alembic head & readiness check |
| `api/` | Async FastAPI service with deferred OCR, `?retry=true` / `?force_reprocess=true`, `pg_advisory_xact_lock` `DatabaseRateLimiter`, `PATCH /review`, `GET /ready`, SQL aggregate `/metrics/summary`, RAG endpoints & `DELETE /documents/{id}` |
| `rag/` | Hybrid RAG package: `chunker.py` (stateful PII masking), `embedder.py` (`bge-m3` `keep_alive=0` / OpenAI-Gemini), `retriever.py` (BM25 + cosine RRF, stopword-filtered OR `to_tsquery` + `pgvector`), `qa.py` (`ContractQAEngine`, strict numeric `verify_citation`, Refusal Gate) |
| `web/` | Next.js 16 + Tailwind v4 sky-cyan UI (`Manrope` + `JetBrains Mono`, Light default + glacial Dark theme): landing `/` with 3-step explainer, `InteractiveXRayCard`, live Neon ledger, trilingual `FaqAccordion`, direct Telegram contact (`TelegramIcon`), and audit workbench `/workspace` (Vitest + RTL) |
| `scripts/benchmark_models.py` | 5-model local LLM benchmark harness producing [model_benchmark.md](model_benchmark.md) & [model_benchmark_summary.csv](model_benchmark_summary.csv) |
| `scripts/eval_rag.py` | Phase 7 bilingual RU+KK RAG benchmark harness producing [rag_benchmark.md](rag_benchmark.md) |

---

## 4. FastAPI Endpoints Reference

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service liveness and active LLM provider/model |
| `GET` | `/ready` | Database readiness probe checking live Alembic revision matches code head |
| `POST` | `/documents` | Upload PDF (`multipart/form-data`). Runs fast `pypdf` parse + atomic `ON CONFLICT` SHA-256 idempotency **before** OCR (`200` on replay). Supports `?sync=true` (`201`), `?retry=true`, and `?force_reprocess=true` (reclaims stale `pending`/`processing` >300 s) |
| `GET` | `/documents` | Paginated document list with optional `?status=`, `?review_status=`, and `?document_type=` filters |
| `GET` | `/documents/{id}` | Full dossier: `document_type`, `review_status`, guardrail status, PII counts, `extracted` JSON, PII-safe `evidence`, HITL audit fields, validation summary & telemetry |
| `PATCH` | `/documents/{id}/review` | Submit HITL review (`approved` \| `edited` \| `rejected`) with whitelisted field overrides (`extraction_runs` stay immutable; `409` while `pending`/`processing`) |
| `GET` | `/documents/{id}/report` | Structured + human-readable `DiscrepancyReport` (`409` if validation is unavailable yet) |
| `GET` | `/documents/{id}/chunks` | List PII-masked page-scoped RAG chunks indexed for the document |
| `POST` | `/documents/{id}/qa` | Grounded Hybrid RAG Q&A (`pgvector` + FTS OR / BM25 RRF + strict numeric Refusal Gate + verbatim page citations) |
| `DELETE` | `/documents/{id}` | Delete a document and cascade items, validation, extraction runs, and RAG chunks (`204`, `404` if missing) |
| `GET` | `/metrics/summary` | SQL-aggregated operational & quality metrics (counts by status/type/review/decision, `auto_accept_rate`, `validation_pass_rate`, avg LLM/OCR latency, estimated cost) |

> **Production queue note:** `BackgroundTasks` keeps the MVP/demo stack simple. For horizontal scaling and crash-safe retries in commercial production, swap the task runner to `ARQ` or `Celery` backed by `Redis` while keeping `DocumentRepository.save_pipeline_result()` atomic.

---

## 5. Reproducing Local Evals & 4 GiB VRAM Tuning

### Python & Optional OCR Extras

```bash
uv sync --dev
# Optional mutually exclusive ONNX OCR extras (choose one):
uv sync --dev --extra ocr       # CPU ONNX (Linux CI)
uv sync --dev --extra ocr-dml   # Windows GPU via DirectML (no CUDA Toolkit needed)
uv sync --dev --extra ocr-cuda  # Linux/NVIDIA GPU via CUDA

uv run ruff check .
uv run pytest --cov=invoice_intelligence --cov-report=term-missing
```

### Generate Synthetic Golden Set (50 KZ PDFs)

```bash
uv run python -m invoice_intelligence.dataset --count 50 --output data/golden_set --seed 42
```

### Ollama Setup for 4 GiB VRAM (GTX 1650 Ti)

Ollama v0.40+ defaults `LLAMA_ARG_FIT_TARGET` to `1024 MiB`, which forces CPU spill on 4 GiB cards. Set these environment variables before starting Ollama to unlock **`100% GPU` up to `num_ctx=6144`**:

```text
OLLAMA_FLASH_ATTENTION=1
OLLAMA_KV_CACHE_TYPE=q8_0
OLLAMA_NUM_PARALLEL=1
LLAMA_ARG_FIT_TARGET=256
```

```powershell
winget install Ollama.Ollama
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull bge-m3   # required for Phase 7 Hybrid RAG embeddings (1.2 GB, dim=1024)

uv run python -m invoice_intelligence.evals --provider local --model qwen3:4b-instruct-2507-q4_K_M --limit 5 --output reports/eval_qwen3_4b_smoke.json
uv run python -m invoice_intelligence.evals --provider local --model qwen3:4b-instruct-2507-q4_K_M --limit 50 --output reports/eval_qwen3_4b_full.json
uv run python scripts/eval_rag.py          # Phase 7 bilingual RU+KK Hybrid RAG benchmark
uv run python scripts/benchmark_models.py  # 5-model local LLM benchmark
```

### Frontend Checks (`web/`)

```bash
cd web
npm ci
npm run lint     # tsc --noEmit
npm test         # Vitest + React Testing Library
npm run build    # production build
npm run dev      # local dev server
```
