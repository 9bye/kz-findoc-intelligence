# Phase 7 Benchmark: Local `pgvector` Hybrid RAG & Grounded Contract Q&A

**Date:** 2026-12-28  
**Hardware:** `NVIDIA GeForce GTX 1650 Ti (4096 MiB VRAM)`, `AMD Ryzen 7 4800H`, `15.36 GB RAM`  
**Stack:** Ollama `bge-m3` (`1.2 GB`, `dim=1024`, `keep_alive=0` after batch) + `qwen3:4b-instruct-2507-q4_K_M` (`num_ctx=6144`, `temperature=0.0`, `think=False`)  
**Script:** [eval_rag.py](../scripts/eval_rag.py) | **Raw JSON:** `reports/rag_eval_results.json`

## Dataset (3 Real Bilingual KZ Contracts, 52 Pages Total)

| Key | Source Document | Pages | Chunks (`1000/180`, PII-masked) | Embed Dim | Index Latency |
| --- | --- | ---: | ---: | ---: | ---: |
| `uraloil` | `s4_a02_uraloil_shart_kz.pdf` (Samruk-Kazyna RU+KK draft) | 24 | 144 | 1024 | 74.3 s |
| `zakupsk` | `s4_a05_zakupsk_oferta_kzru.pdf` (Intergas RU+KK supp. agreement) | 10 | 24 | 1024 | 18.6 s |
| `vku` | `s3_a06_vku_egov_contract.pdf` (KZ e-gov RU+KK service contract) | 18 | 66 | 1024 | 44.7 s |

Evaluation set: **16 manually verified questions** (`12` answerable across RU & KK + `4` unanswerable across RU & KK).

## Retrieval Ablation & End-to-End Q&A Metrics

| Metric | Result | Notes |
| --- | ---: | --- |
| **BM25 Lexical `Recall@5`** | `11/12 (91.7%)` | Missed `u_03` (24-page UralOil Appendix 1 total) |
| **Vector-only `bge-m3` `Recall@5`** | **`12/12 (100.0%)`** | Found Appendix 1 on p. 10 & p. 22 semantically |
| **Hybrid RRF (BM25 + `bge-m3`) `Recall@5`** | **`12/12 (100.0%)`** | Combines exact term precision (clause numbers, БИН/№) with RU/KK semantics |
| **Citation Grounding Rate** | **`12/12 (100.0%)`** | Deterministic substring / multilingual token-overlap check + exact `page_number` |
| **Answer Fact Hit Rate** | **`12/12 (100.0%)`** | All 12 RU & KK answers matched verified ground-truth facts |
| **Unanswerable Refusal Rate** | **`4/4 (100.0%)`** | Refused Visa card, mortgage rate, dividends, and KK Bitcoin questions |
| **Q&A Latency (`avg / p95`)** | `19.01 s / 26.18 s` | Full local GPU generation with Structured Outputs |

## 4 GB VRAM Isolation Proof (`nvidia-smi`)

| Checkpoint | Free VRAM | Notes |
| --- | ---: | --- |
| `gpu_start` | `3849 MiB` | Cold start |
| `gpu_after_embed` | **`3849 MiB`** | `bge-m3` released immediately via `keep_alive=0` (`0 MiB` leaked) |
| `gpu_before_qa` | **`3849 MiB`** | Full VRAM headroom available for `qwen3:4b` |
| `gpu_end` | `852 MiB` | `qwen3:4b` warm in VRAM for subsequent Q&A turns |

## Representative Verified Examples

- **Russian (`u_03`, UralOil 24p — BM25 missed, Hybrid RRF hit):**  
  *Q:* «Какая общая сумма закупки указана в Приложении №1?»  
  *A:* «В Приложении №1 указано, что сумма услуг по складированию/хранению грузов, включая хранение керна, составляет `3 451 734.58` (в денежном выражении).»  
  *Citation:* `p. 22`, chunk `138`, section `Приложение №1` — `"Услуги по хранению керна 1.000 1.000 - 3 451 734.58"`  
  *(Notable: this exact 24-page draft contract failed single-pass structured extraction due to blank header fields, yet Hybrid RAG recovered the Appendix 1 amount accurately with verbatim grounding.)*
- **Kazakh (`u_04`, UralOil 24p):**  
  *Q:* «Орындаушы қызмет көрсетуге қай күннен бастап кіріседі?»  
  *A:* «Орындаушы `01.01.2024` жылдан бастап қызмет көрсетуге кіріседі.»  
  *Citation:* `p. 1`, chunk `3`, section `1. Шарттың мәні` — `"2.1. Орындаушы 01.01.2024 жылдан бастап қызмет көрсетуге кіріседі"`
- **Unanswerable Refusal (`v_05`, VKU 18p, Kazakh):**  
  *Q:* «Осы шартта криптовалютамен (Bitcoin) төлеу мүмкіндігі көрсетілген бе?»  
  *Result:* `answered=False`, `grounding_verified=True`, `citations=[]`.

## Scope Limitations

- Benchmark size is `16` questions across `3` multi-page native-text contracts; scanned contracts depend on upstream OCR quality.
- Live PostgreSQL `pgvector` HNSW SQL execution was not benchmarked in this run because Docker Desktop daemon was stopped; portable SQLite/Python BM25+cosine RRF path was tested live and in CI, while PostgreSQL DDL & CTE SQL syntax are included in `0005_document_chunks_pgvector.py` and `rag/retriever.py`.
