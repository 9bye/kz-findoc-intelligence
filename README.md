<div align="center">

# KZ FinDoc Intelligence

**AI reads financial PDFs. Deterministic code audits Kazakhstan compliance.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Vercel-0ea5e9?style=flat-square&logo=vercel&logoColor=white)](https://kz-findoc-intelligence.vercel.app)
[![Version](https://img.shields.io/badge/version-v1.11.2-06b6d4?style=flat-square)](docs/roadmap-completion.md)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![Next.js](https://img.shields.io/badge/Next.js-16-0a2535?style=flat-square&logo=nextdotjs&logoColor=white)](web/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?style=flat-square&logo=postgresql&logoColor=white)](docker-compose.yml)
[![Telegram](https://img.shields.io/badge/Telegram-%40rauanyan-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://t.me/rauanyan)

[Live Demo](https://kz-findoc-intelligence.vercel.app) ·
[Audit Workbench](https://kz-findoc-intelligence.vercel.app/workspace) ·
[Roadmap & Benchmarks](docs/roadmap-completion.md) ·
[Report (RU, PDF)](docs/PROJECT_REPORT_RU.pdf) ·
[Contact](https://t.me/rauanyan)

</div>

---

## What It Does

Upload a Kazakhstan **invoice / ЭСФ**, **work completion act (Р-1)**, or **bilingual RU/KK contract** in PDF — in seconds you get structured data, a strict compliance audit, plain-language error explanations, and citation-grounded Q&A.

- **Zero trust in AI math:** LLMs only extract structured JSON (`Pydantic v2`). Deterministic code verifies **KZ 2026+ VAT (`16% / 10% / 5%` + legacy `12%`)**, **BIN/IIN (mod-11)**, **KZ IBAN (mod-97)**, line-item math (`0.05 ₸`), date order, counterparty swaps, and duplicates.
- **Security before AI:** A local prompt-injection scanner quarantines malicious PDFs (`0` LLM calls), and a stateful **PII Shield** masks BIN/IIN, IBAN, phones, and emails before any cloud LLM or RAG call.
- **Grounded Hybrid RAG Q&A:** Ask questions in **RU / KK / EN** using `pgvector` + FTS `OR` retrieval with exact page citations and an anti-hallucination Refusal Gate.
- **Human-in-the-Loop Workbench:** Trilingual (**RU / KK / EN**) Next.js 16 dashboard with sky-cyan light/dark themes, interactive FAQ, immutable `extraction_runs` history, and direct auditor overrides.

---

## At a Glance

| Metric | Result | Benchmark Scope |
| --- | :---: | --- |
| **Golden Set accuracy** | **`99.2%`** | 50 synthetic KZ invoices (`16/17` fields at `100%`, local `qwen2.5:3b`) |
| **False auto-accepts (`doc_FAR`)** | **`0.0%`** | Blind `Sample 4` (`21` real PDFs) & Cloud `v1.10.0` (`0` errors slipped through) |
| **Hybrid RAG `Recall@5` & Refusal** | **`12/12` · `4/4`** | 3 real RU+KK contracts (`52` pp., `bge-m3` + BM25 RRF, `0` hallucinations) |
| **Cloud / Local GPU speed** | **`2.8 s` / `2.23×` OCR** | Gemini 3.5 Flash-Lite (Vercel + Neon) / DirectML GPU OCR (`0 MiB` leak) |

> Full tables for all **11 benchmarks**, 5-model 4 GiB VRAM shootout, ablation studies, Blind `Sample 3`/`4` lockboxes, and release log (`v0.2.0` → `v1.11.2`): **[`docs/roadmap-completion.md`](docs/roadmap-completion.md)**.

---

## How It Works

```mermaid
flowchart LR
    A["PDF Upload<br/>(Invoice / Act / Contract)"] --> B["Parse & Scan/OCR<br/>(pypdf / RapidOCR GPU)"]
    B --> C["Guardrail & PII Shield<br/>(Prompt-Injection + Mask)"]
    C --> D["LLM Extract<br/>(Gemini API / Qwen3-4B)"]
    D --> E["KZ Audit & Evidence Gate<br/>(VAT 16%/12%, BIN, IBAN)"]
    E --> F["PG16 / Neon pgvector<br/>+ Next.js 16 UI & RAG Q&A"]
```

---

## Two Ways to Run

| Mode | Stack | Best For | Cost |
| --- | --- | --- | :---: |
| **Cloud Demo** *(live)* | Vercel Services (Next.js 16 + FastAPI) · Neon `pgvector` · `gemini-3.5-flash-lite` | Instant tryout, portfolio demo, fast API (`2.8 s` avg) | `$0` (Free Tier) |
| **Local On-Premise** | Ollama `qwen3:4b-instruct-2507-q4_K_M` (`Apache 2.0`) · `bge-m3` · DirectML/CUDA RapidOCR | 100% private docs & scanned PDFs on a 4 GiB GPU | `$0` (self-hosted) |

---

## Quick Start

### 1. Try the Live Demo (no setup)
Open **[kz-findoc-intelligence.vercel.app/workspace](https://kz-findoc-intelligence.vercel.app/workspace)**, upload any PDF (up to 4 MB, 20 pages), inspect the audit verdict, or ask questions in RU / KK / EN. *(Please don't upload confidential production files to the free cloud demo.)*

### 2. Run with Docker Compose (API + PostgreSQL `pgvector`)

```bash
cp .env.example .env
docker compose up --build
```

### 3. Local Development (Python + Next.js)

```bash
# Backend (FastAPI + tests)
uv sync --dev
uv run pytest

# Frontend (Next.js 16 + Vitest)
cd web && npm ci && npm run dev
```

> Want to run **Ollama `qwen3:4b` on 4 GiB VRAM**, enable **DirectML/CUDA GPU OCR**, generate the **50-PDF Golden Set**, or reproduce the benchmarks? See **[`docs/roadmap-completion.md#5-reproducing-local-evals--4-gib-vram-tuning`](docs/roadmap-completion.md#5-reproducing-local-evals--4-gib-vram-tuning)**.

---

## Repository Layout

```text
├── api/index.py                  # Vercel Fluid Compute FastAPI entrypoint
├── alembic/                      # Migrations 0001–0006 (pgvector HNSW, FTS GIN, rate limits)
├── src/invoice_intelligence/     # Core pipeline, KZ rules, OCR, reconciler, validator, RAG, API
├── web/                          # Next.js 16 UI (landing /, workbench /workspace, RU/KK/EN, FAQ)
├── scripts/                      # Local LLM & Hybrid RAG benchmark harnesses
├── tests/                        # Unit, integration, security & PG16 CI tests
├── docs/                         # Benchmarks, roadmap log, and RU technical report (PDF/MD)
├── docker-compose.yml            # PostgreSQL 16 (pgvector) + FastAPI (+ optional Ollama profile)
└── vercel.json                   # Vercel Services topology (Next.js + FastAPI)
```

---

## Documentation & Benchmarks

- **[Roadmap Completion & Full Benchmark Archive](docs/roadmap-completion.md)** — phase log (`v0.2.0` → `v1.11.2`), all eval tables, modules catalog, API reference & repro commands.
- **[5-Model Local LLM Benchmark (4 GiB VRAM)](docs/model_benchmark.md)** — `Qwen3-4B Q4_K_M` vs `Q5_K_M`, `Qwen2.5-3B`, `Gemma3-4B`, `Phi4-Mini`.
- **[Phase 7 Local Hybrid RAG Benchmark](docs/rag_benchmark.md)** — `bge-m3` + BM25 RRF on bilingual RU+KK contracts.
- **[Cloud Gemini 3.5 Flash-Lite Benchmark](docs/cloud_gemini_benchmark.md)** — live Vercel + Neon `pgvector` run (`85/85` fields, `2.8 s` avg).
- **[Technical Report (RU)](docs/PROJECT_REPORT_RU.pdf)** · [Markdown](docs/PROJECT_REPORT_RU.md) — 16-page deep-dive report.

---

## Author & Contact

Built by **Rauan Togyzbai** · Questions, feedback, or collaboration: **[@rauanyan on Telegram](https://t.me/rauanyan)**.
