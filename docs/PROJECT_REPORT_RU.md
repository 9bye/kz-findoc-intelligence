# Automated Invoice & Contract Intelligence Engine — технический обзор проекта

> **Актуальность:** основной текст документа фиксирует исторический срез **`v1.0.1-hygiene-core`**. В релизе `v1.4.0` интерфейс Streamlit (`src/invoice_intelligence/ui/`) удалён и заменён на Next.js 16 (`web/`, Vercel Services); к релизу `v1.9.0` добавлены трёязычный интерфейс (RU/KK/EN), лендинг `/`, рабочая панель `/workspace`, `GET /ready`, SQL-агрегаты `/metrics/summary`, проверка реквизитов сторон, поиск бизнес-дубликатов и проверка ставок НДС по датам.
> **Срез репозитория:** ветка `feat/v1.4-cleanup-hardening` (подготовка релиза **`v1.4.0`**, базовый тег `v1.3.3-ui-contract-polish` / `6d9e2b4`, 28.12.2026).
> **Живое демо:** [kz-findoc-intelligence.vercel.app](https://kz-findoc-intelligence.vercel.app) (Vercel Services + Neon Postgres `pgvector` + Gemini API).
> **Автор:** Rauan Togyzbai · [github.com/9bye/kz-findoc-intelligence](https://github.com/9bye/kz-findoc-intelligence)
> **PDF-версия:** [`PROJECT_REPORT_RU.pdf`](PROJECT_REPORT_RU.pdf) (исторический срез `v1.0.1-hygiene-core`, 16 страниц A4 landscape).
> **Связанные отчёты:** [`model_benchmark.md`](model_benchmark.md) · [`rag_benchmark.md`](rag_benchmark.md) · [`README.md`](README.md).

Документ описывает **фактическое состояние** проекта на релизе `v1.0.1-hygiene-core` (Phases 0–7): 10-этапную архитектуру, безопасность и приватность, Golden Set v3, 5-модельный бенчмарк локальных LLM на 4 GiB VRAM, DirectML GPU OCR с subprocess-изоляцией, dev-наборы OOD S1/S2, два слепых lockbox-теста Blind `Sample 3` / Blind `Sample 4`, Phase 7 `pgvector` Hybrid RAG + Grounded Contract Q&A и 4 универсальных фикса `v1.0.1`. Непроверенные на живом Docker PG16 пути и опциональный бэклог явно отделены от подтверждённых результатов.

---

## Содержание

1. [Резюме для руководства](#1-резюме-для-руководства)
2. [Контекст и цель](#2-контекст-и-цель)
3. [Архитектура и поток данных](#3-архитектура-и-поток-данных)
4. [Реализованные модули и стек](#4-реализованные-модули-и-стек)
5. [Комплаенс и безопасность](#5-комплаенс-и-безопасность)
6. [Приватность: local vs cloud](#6-приватность-local-vs-cloud)
7. [Методика и дизайн evals](#7-методика-и-дизайн-evals)
8. [Golden Set и бенчмарк моделей](#8-golden-set-и-бенчмарк-моделей)
9. [Реальные OOD и слепые тесты](#9-реальные-ood-и-слепые-тесты)
10. [Hybrid RAG и качество инженерии](#10-hybrid-rag-и-качество-инженерии)
11. [Ограничения и риски](#11-ограничения-и-риски)
12. [Роадмап](#12-роадмап)
13. [Запуск и воспроизводимость](#13-запуск-и-воспроизводимость)
- [Приложение A. Глоссарий и артефакты](#приложение-a-глоссарий-и-артефакты)

---

## 1. Резюме для руководства

Проект доведён до полноценного релиза **`v1.0.1-hygiene-core`** (Phases 0–7, `39` коммитов в `main`): асинхронный API-сервис (`FastAPI`), `PostgreSQL 16 + pgvector`, `Alembic 0001–0005`, локальный DirectML GPU OCR, HITL-интерфейс (`Streamlit`), локальный Hybrid RAG с цитированием и строгая культура evals с двумя слепыми lockbox-выборками.

| Метрика | Значение | Контекст |
| --- | --- | --- |
| Document Router (Blind S4) | **81.0%** (`17/21`) | `+28.6 п.п.` к `v0.7.0` (`11/21`, `52.4%`) |
| DirectML GPU OCR ускорение | **2.23×** (`p95 2.93×`) | Blind S4: `430.1 с → 193.0 с`, `0 MiB` утечки VRAM |
| Phase 7 Hybrid RAG `Recall@5` | **12 / 12 (100.0%)** | 3 реальных RU+KK договора, 52 стр., 234 чанка |
| Grounding / Refusal (RAG) | **12/12 / 4/4 (100%)** | Дословные цитаты со стр. и `0` галлюцинаций |
| `doc_FAR` (Blind S4) | **0.0%** (`0/3` ошибок) | 3/21 документов `auto_accepted` без брака |
| Локальная LLM (`4 GiB VRAM`) | **`qwen3:4b` (94.3%)** | Apache 2.0, `num_ctx=6144`, `$0.00` за документ |

### Что реализовано в `v1.0.1`

- **10-этапный конвейер:** parse/garbled-OCR → DirectML GPU OCR → Router → Dynamic Windowing → Guardrail → PII → Qwen3-4B → Reconciler → Validator/Evidence → PostgreSQL 16 + pgvector RAG.
- **Production-like стек:** `FastAPI v1.0.0`, `SQLAlchemy 2.0 async`, `Alembic 0001–0005`, атомарная идемпотентность `ON CONFLICT` по SHA-256, `Docker Compose`, `GitHub Actions CI`.
- **On-premise на 4 GB VRAM:** `qwen3:4b-instruct-2507-q4_K_M` (Apache 2.0, `100% GPU`) + `bge-m3` (`keep_alive=0`, `0 MiB` утечки) + subprocess-изоляция GPU OCR (`0 MiB` утечки).
- **HITL и RAG Q&A:** `PATCH /documents/{id}/review` с неизменяемым аудит-логом `extraction_runs`, Streamlit UI с bbox-подсветкой, `POST /documents/{id}/qa` с Anti-Hallucination Refusal Gate.
- **4 универсальных фикса `v1.0.1`:** детектор битого встроенного OCR-слоя, исключение дат доверенностей (RU/KZ), нормализация пустых бланков в `ContractActExtraction`, допуск `math_tolerance=0.05` тиын.

### Честные ограничения

- **Multi-doc PDF пакеты:** 4 из 6 формальных регрессий Blind S4 (`b01`, `b03`) вызваны тем, что два отдельных Акта Р-1 физически склеены в один PDF.
- **Docker Desktop offline при прогоне Phase 7:** живой HNSW + `ts_rank_cd` SQL на PG16 не запускался; проверены Alembic `0005` DDL и portable SQLite/Python BM25+cosine RRF.
- **Пустые международные бланки:** non-nullable схема `Invoice` на `s4_d01` (`Autodesk EUR`) остаётся в бэклоге.
- **Post-seal статус:** после разбора ошибок `Sample 3` и `Sample 4` больше не считаются слепыми для новых изменений кода.

---

## 2. Контекст и цель

Финансовые документы в Казахстане приходят в разных формах и языках: 1С-счета, ЭСФ, акты Р-1, двуязычные RU/KK договоры Самрук-Казына, сканы с рукописью и международные инвойсы. Цель проекта — превращать их в строго типизированные, проверенные и цитируемые данные на **локальном железе (4 GiB VRAM)** без утечки данных во внешние API.

- **Входит (`Phases 0–7 + v1.0.1`):** FastAPI, PG16 + pgvector, Alembic `0005`, DirectML GPU OCR, Router, Windowing, Evidence, HITL Streamlit UI, Hybrid RAG Q&A, CI и evals.
- **Принципы:** LLM только извлекает (источник истины — детерминированный валидатор); приватность по умолчанию (`local` + PII-маскирование для cloud и RAG); измерения с разделением dev-наборов и lockbox-выборок.
- **В бэклоге:** live Docker PG16 HNSW прогон, multi-doc PDF splitting, nullable `Invoice`, `ARQ`/`Celery` + `Redis` и полировка UI.

---

## 3. Архитектура и поток данных

10-этапный сквозной конвейер `v1.0.1-hygiene-core`:

![Сквозной конвейер обработки документа](assets/architecture.png)

1. **Парсинг и OCR (`parser.py`, `ocr.py`, `roi_ocr.py`):** постраничный `pypdf`, SHA-256, универсальный детектор битого OCR-слоя (`is_garbled_ocr_text()`), автоповорот 90°/270°, 2-колоночный порядок чтения, Page-1 ROI Re-OCR (300 DPI) и subprocess-изолированный DirectML GPU OCR.
2. **Router (`router.py`):** title-first классификация `invoice | contract | act` по стр. 1–2 (RU/KK/EN).
3. **Windowing (`windowing.py`):** отбор сигнальных страниц под `num_ctx=6144` (`0.62 tok/char` для кириллицы, `0` переполнений `ptok=4098`).
4. **Guardrail (`guardrails.py`):** regex + ChatML-токены + очистка zero-width Unicode; угроза → `quarantined` до LLM.
5. **PII Mask (`pii.py`):** обратимое маскирование KZ IBAN, БИН/ИИН, телефона и e-mail перед cloud-LLM и перед эмбеддингами RAG.
6. **LLM Extract (`extractor.py`):** `Qwen3-4B` (Apache 2.0) или OpenAI-compatible API; `Invoice` либо nullable `ContractActExtraction`.
7. **Reconciler (`reconciler.py`):** unit-price vs total guard, RU/KZ/EN НДС, очистка БИН/IBAN, исключение дат доверенностей в преамбуле, кросс-страничные приложения.
8. **Validate & Evidence (`validator.py`, `evidence.py`):** Decimal-арифметика (`0.05` тиын), БИН mod-11, IBAN mod-97, PII-safe `FieldEvidence` и hard-gate `review_status`.
9. **Persist & HITL (`db/`, `api/`, `ui/`):** PostgreSQL 16 + `pgvector`, Alembic `0005`, `ON CONFLICT` SHA-256, неизменяемые `extraction_runs`, `PATCH /review` и Streamlit UI.
10. **Hybrid RAG Q&A (`rag/`):** PII-маскированные чанки `1000/180`, `bge-m3` (`keep_alive=0`), BM25 + cosine RRF, Refusal Gate и дословные цитаты со страницей.

---

## 4. Реализованные модули и стек

| Пакет / модуль | Ответственность |
| --- | --- |
| `config.py` | Typed `Settings`: `qwen3:4b-instruct-2507-q4_K_M @ 6144`, `math_tolerance=0.05`, `ocr_device`, `rag_enabled`, `ollama_embed_model=bge-m3` |
| `parser.py` / `ocr.py` | `pypdf`, SHA-256, `is_garbled_ocr_text()`, `RapidOCR PP-OCRv5 cyrillic` + DirectML/CUDA subprocess (`0 MiB` утечки) |
| `roi_ocr.py` | Page-1 300 DPI ROI crop, deskew 1–6°, CLAHE, безопасный merge без регрессий |
| `router.py` / `windowing.py` | RU/KK/EN title-first роутер и динамический бюджет окна под `num_ctx` |
| `pii.py` / `guardrails.py` | Обратимая PII-маска (cloud и RAG) и EN/RU prompt-injection сканер |
| `schemas.py` / `kz_rules.py` | `Invoice`, nullable `ContractActExtraction` (нормализация пустых бланков), БИН mod-11, KZ IBAN mod-97 |
| `extractor.py` / `pipeline.py` | Dual-provider LLM extractor (Ollama / OpenAI-compat), strict JSON Schema, сквозной пайплайн |
| `reconciler.py` | Generalized unit-price vs total guard, RU/KZ/EN НДС, исключение дат доверенностей (`сенімхат` / `доверенность`) |
| `validator.py` / `evidence.py` | Decimal-проверки (`0.05`), PII-safe `FieldEvidence`, hard-gate `review_status` |
| `db/` (`Alembic 0001–0005`) | Async SQLAlchemy 2.0, `ON CONFLICT`, `extraction_runs` (`run_version`/`is_current`), `document_chunks` (`vector(1024)` HNSW + FTS GIN) |
| `api/` + `ui/` | `FastAPI v1.0.0` (`/documents`, `/review`, `/metrics/summary`, `/chunks`, `/qa`) и Streamlit HITL UI |
| `rag/` (Phase 7) | `chunker.py`, `embedder.py` (`keep_alive=0`), `retriever.py` (BM25 + cosine RRF + PG16 CTE), `qa.py` (Refusal Gate) |
| `eval*.py` + `scripts/` | Golden Set, OOD, `eval_suite` (Wilson 95% CI, `doc_FAR`), `benchmark_models.py`, `eval_rag.py` |

**Стек:** Python 3.12 · `uv` · FastAPI · PostgreSQL 16 + `pgvector` · SQLAlchemy 2.0 async · Alembic · Pydantic v2 · `RapidOCR` (CPU / DirectML / CUDA) · Streamlit · `pytest` · Ruff · GitHub Actions · Ollama `qwen3:4b` + `bge-m3`.

---

## 5. Комплаенс и безопасность

Четыре контура защиты работают независимо от LLM:

1. **Guardrail до LLM:** EN/RU regex-паттерны, ChatML-токены, удаление zero-width Unicode; небезопасные документы уходят в `quarantined` с `0` вызовов LLM (`3/3` на Golden Set).
2. **PII-маскирование:** KZ IBAN, БИН/ИИН, телефон и e-mail заменяются на обратимые токены для cloud-LLM и маскируются до хранения/эмбеддингов в `rag/chunker.py`.
3. **Deterministic Validator:** Decimal-арифметика (`ROUND_HALF_UP`, допуск **`0.05`** тиын в `v1.0.1`), НДС (`standard_12`, `included_12`, `included_16`, `zero_0`, `exempt`, `other_tax`), БИН/ИИН mod-11, KZ IBAN ISO 13616 mod-97, порядок дат и дубли SHA-256.
4. **Hard-gate Evidence & санитизация API:** только подтверждённые спанами и валидацией поля проходят в `auto_accepted` (`doc_FAR = 0.0%` на Blind S3/S4); API не отдаёт наружу сырые исключения PG/LLM/PDF и PII в логах.

---

## 6. Приватность: local vs cloud

![Два контура обработки данных: локальный и облачный](assets/privacy-routing.png)

- **Локальный контур (`llm_provider=local`):** `qwen3:4b-instruct-2507-q4_K_M` (Apache 2.0, `num_ctx=6144`, ~3.1 GB VRAM) + `bge-m3` (`keep_alive=0`, `0 MiB` утечки) + subprocess DirectML GPU OCR (`0 MiB` утечки). Стоимость — **`$0.00`**, данные не покидают машину.
- **Облачный контур (`llm_provider=openai`):** в API уходят только PII-плейсхолдеры; модель обязана вернуть их дословно, после чего выполняется локальный `unmask`. Проверен `httpx.MockTransport`-тестами (живой cloud-бенчмарк не проводился).

---

## 7. Методика и дизайн evals

Качество измеряется раздельно на синтетике, dev-наборах и односторонних слепых lockbox-выборках:

- **Golden Set v3 (50 PDF, `seed=42`):** воспроизводимый синтетический набор (`30 valid`, `5 total_mismatch`, `5 vat_mismatch`, `4 date_order_invalid`, `3 invalid_bin_or_iban`, `3 prompt_injection`).
- **5-model LLM Benchmark:** 5 RU/KZ счетов (`35` полей) в идентичных условиях (`temperature=0`, `100% GPU`).
- **Dev Set `OOD S1` (14 реальных PDF) и `Dev S2` (20 сканов, 113 стр.):** используются для отладки и ablation study.
- **Blind Lockbox `Sample 3` (22 PDF) и `Sample 4` (21 PDF):** `0` пересечений SHA-256 с предыдущими наборами, замороженные `reference.json` и изолированные `git worktree` без правок кода до снятия результатов.

![Эволюция извлечения на smoke-наборе: v1 84.7%, v2 87.1%, v3 98.8%](assets/chart_iterations.png)

---

## 8. Golden Set и бенчмарк моделей

На **Golden Set v3** (50 PDF, `qwen2.5:3b`) строгий JSON Schema дал **`99.2%`** overall field accuracy (`793/799`, `16/17` полей на `100%`), `93.6%` validation exact match (`44/47`) и `100%` guardrail accuracy (`3/3`). Все 6 ошибок `vat_mode`: `zero_0 → exempt`.

Для выбора коммерческой локальной модели на **GTX 1650 Ti (4 GiB VRAM)** выполнен единый бенчмарк 5 моделей ([`model_benchmark.md`](model_benchmark.md)):

![Бенчмарк 5 локальных LLM на 4 GiB VRAM](assets/chart_field_accuracy.png)

| Модель | Лицензия | `num_ctx` | VRAM (`100% GPU`) | Точность | `7/7` | Avg latency |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| **`qwen3:4b-instruct-2507-q4_K_M`** *(default)* | **Apache 2.0** | `4096` (`6144`*) | `2.9 GB` (`3.1 GB`*) | **`33/35` (`94.3%`)** | **`3/5`** | `20.02 s` |
| `qwen2.5:3b` *(prev. baseline)* | Non-Commercial | `4096` | `2.1 GB` | `30/35` (`85.7%`) | `1/5` | `13.92 s` |
| `qwen3:4b-instruct-2507 (Q5_K_M)`** | Apache 2.0 | `2048` | `3.1 GB` | `26/35` (`74.3%`) | `3/5` | `14.84 s` |
| `gemma3:4b` | Gemma Terms | `4096` | `2.8 GB` | `26/35` (`74.3%`) | `2/5` | `16.91 s` |
| `phi4-mini` | MIT | `4096` | `2.8 GB` | `24/35` (`68.6%`) | `2/5` | `13.76 s` |

*\*С `LLAMA_ARG_FIT_TARGET=256` `Q4_K_M` держит `100% GPU` до `num_ctx=6144` (~`3.1 GB`, `744–847 MiB` свободно).*  
*\*\*`Q5_K_M` получил `HTTP 400` на `kz_06` (`2484 tok > 2048`); на 4 общих документах: `26/28` vs `Q4_K_M` `27/28`.*

**DirectML GPU OCR с subprocess-изоляцией:** на 8-стр. скане `s3_a08` ускорил OCR с `73.84 с` до **`32.81 с` (`2.25×`)**, тогда как in-process DirectML вызывал утечку WDDM VRAM (`1274→1948 MiB`). Subprocess-воркер возвращает VRAM к `94 MiB` (`0 MiB` утечки).

---

## 9. Реальные OOD и слепые тесты

![Прогрессия на OOD S1/S2 и слепых тестах Blind S3/S4](assets/chart_ood.png)

- **`OOD S1` (14 реальных PDF):** `processed` вырос с `25.0%` (`3/12`) до **`83.3%` (`10/12`)**; скан `kz_07` с RapidOCR набрал `7/7`.
- **`Dev S2` (20 сканов, 113 стр.):** `total_amount` **`19/19`**, `DEM` **`30% → 40%`**, `no_invented_total_02: true`, `0` переполнений `ptok=4098`.
- **`Blind S3` (22 PDF, lockbox):** `DEM` **`22.7% → 31.8%`** (`+9.1 п.п.`), KZ Invoices `75%` (`0` регрессий); выявил ложный `unit_price_only_demoted` и промахи роутера. После перехода на `Qwen3-4B` на 11 целевых док. Dev Set C `all_fields` вырос с `63.6% → 79.5%`.

### Blind `Sample 4` Lockbox (`v0.7.0` vs `v0.9.0`, `N=21` real_public, `qwen3:4b`)

`REFERENCE_JSON_SHA256 = 84e6bf5d1e2892bb1da698ae96afb4f1cd699cebc0aedab0c85607ffdf9da3aa`, **`0` пересечений SHA-256**. Вердикт: **`PARTIAL_SUCCESS`**.

| Метрика | `v0.7.0` (CPU OCR, `8192`) | `v0.9.0` (DirectML GPU, `6144`) | Δ |
| --- | :---: | :---: | :---: |
| **Document Router (`document_type`)** | `11/21` (`52.4%`) | **`17/21` (`81.0%`)** | **`+28.6 п.п.`** |
| **`clean_single_doc_only` (`N=17`)** | `8/17` / `50/68 (73.5%)` | **`8/17` / `51/68 (75.0%)`** | **`0` / `+1.5 п.п.`** |
| All 21 PDFs `DEM / all_fields`* | `9/21` / `59/84 (70.2%)` | `8/21` / `56/84 (66.7%)` | `−1` / `−3` |
| **`doc_coverage / doc_FAR`** | `3/21 (14.3%)` / `0.0%` | **`3/21 (14.3%)` / `0.0%`** | **`0` брака** |
| `hallucination_rate` | `16.7%` | **`14.1%`** | **`−2.6 п.п.`** |
| **OCR scans (`total / p95`)** | `430.1 с / 136.8 с` | **`193.0 с / 46.7 с`** | **`2.23×` (`p95 2.93×`)** |
| **E2E (`total / p95`)** | `1127.7 с / 167.7 с` | **`810.7 с / 76.9 с`** | **`−28.1%` (`p95 2.18×`)** |
| `VRAM free / Timeouts` | `752 MiB / 0` | **`854 MiB / 0`** | **`0 MiB` утечки** |

*\*4 из 6 формальных регрессий — выбор 2-го Акта вместо 1-го в multi-act PDF (`s4_b01`, `s4_b03`).*

**4 универсальных фикса `v1.0.1` по итогам Blind S4:**
1. Детектор битого OCR-слоя (`is_garbled_ocr_text()` в `parser.py`): `0` ложных срабатываний на `35` текстовых PDF и поймал `3/3` битых (`s4_a01`, `s4_c05`, `s4_d04`).
2. Исключение дат доверенностей (`сенімхат` / `доверенность`) в преамбуле (`reconciler.py`, чинит `s4_a05`).
3. Null-safe нормализация пустых бланков (`"___"`, `"-"`, `"null"`, `buyer: None`) в `ContractActExtraction`.
4. Ужесточение допуска `math_tolerance` с `Decimal("1.00")` до `Decimal("0.05")`.

---

## 10. Hybrid RAG и качество инженерии

![Phase 7 Hybrid RAG метрики и покрытие ключевых модулей](assets/quality_dashboard.png)

### Phase 7: Local `pgvector` Hybrid RAG (`bge-m3` + `qwen3:4b`, [`rag_benchmark.md`](rag_benchmark.md))

3 реальных двуязычных RU+KK договора (`52` страницы, `234` PII-маскированных чанка `1000/180`, `16` вопросов: `12` ответимых + `4` неответимых):

- **BM25 Lexical `Recall@5`:** `11/12 (91.7%)` *(пропустил Прил. №1 в 24-стр. UralOil)*.
- **Vector `bge-m3` `Recall@5`:** **`12/12 (100.0%)`**.
- **Hybrid RRF `Recall@5`:** **`12/12 (100.0%)`**.
- **Citation Grounding / Fact Hit (RU+KK):** **`12/12 (100.0%)`**.
- **Unanswerable Refusal Rate:** **`4/4 (100.0%)`** (`0` галлюцинаций).
- **Latency / VRAM:** avg `19.01 с`, `p95` `26.18 с`; `3849 MiB` старт → **`3849 MiB`** после `bge-m3` (`keep_alive=0`, **`0 MiB` утечки**) → `852 MiB` end.
- **Кейс `u_03` (`s4_a02` UralOil 24p):** проект договора, не прошедший single-pass извлечение, получил точный ответ `3 451 734.58` с цитатой со стр. 22.

### Тесты и покрытие (`v1.0.1-hygiene-core`)

- **CI (`uv run --isolated --group dev pytest --cov`):** **`99 passed, 4 skipped`**, `4 603` statements, `71%` общее покрытие *(из-за отсутствия optional `ui/app.py`, `roi_ocr.py`, `ocr` и live PG16; ядро покрыто на `90–100%`: `guardrails`/`kz_rules`/`pii` `100%`, `extractor` `98%`, `schemas` `97%`, `validator` `94%`, `parser` `92%`, `windowing` `91%`, `pipeline` `90%`)*.
- **Local (`.venv` с `ocr-dml` + `ui`):** **`102 passed, 1 skipped`** (пропущен только live `TEST_POSTGRES_URL`).
- **Ruff:** `All checks passed!`.

---

## 11. Ограничения и риски

| Область | Ограничение / риск | Как снижать |
| --- | --- | --- |
| Документы | Multi-doc PDF пакеты (`s4_b01`–`b03`, `d03`): 2 акта или счёт+платёжка в одном файле | Multi-document page splitter перед классификацией |
| Инфра | Docker Desktop offline при прогоне Phase 7 (live PG16 HNSW + `ts_rank_cd` не замерялся) | Прогнать `docker compose up -d db` + `TEST_POSTGRES_URL` pytest |
| Схема | Non-nullable `Invoice` на пустых бланках (`s4_d01` Autodesk EUR) и bias `KZT` | Nullable extraction-схема для `Invoice` + нормализация `RUB`/`UAH` |
| OCR | Рукописные цифры (`s4_a06`, Sample 2) | Evidence-gate отправляет в `needs_review` (HITL) |
| Performance | Длинные 45-позиционные таблицы (`kz_03`) на 4 GB VRAM | Chunked / two-pass или cloud-модель с PII-маской |
| Метрика | После RCA `Sample 3` и `Sample 4` уже не слепые | Собирать свежий SHA-256 lockbox для крупных релизов |
| Очередь | `BackgroundTasks` вместо брокера в FastAPI | Заменить на `ARQ`/`Celery` + `Redis` |
| Облако | Живой OpenAI-бенчмарк не проводился | Прогон после аудита PII и бюджета |

---

## 12. Роадмап и обновление Phase 8 (`v1.1.0` → `v1.4.0`)

![Роадмап проекта: Phases 0–7 и v1.0.1 выполнены, бэклог опционален](assets/roadmap.png)

- **Done (`v0.2.0` → `v1.0.1-hygiene-core`):** Phases 0–7 полностью реализованы, покрыты тестами и опубликованы в `main` (KZ-комплаенс, Golden Set, FastAPI + PG16 + Alembic `0005`, Router, Windowing, RapidOCR GPU subprocess, Anti-Overfit Reconciler, Evidence + HITL, Blind S3/S4, `pgvector` Hybrid RAG, `v1.0.1` hygiene).
- **Done (`v1.1.0` → `v1.4.0`, Phase 8 — Live Web Demo & Hardening):**
  - Деплой **Vercel Services** ([`vercel.json`](../vercel.json)): фронтенд **Next.js 16** (`web/`) + бэкенд **FastAPI Python 3.12** (`api/index.py`) в одном проекте с **Neon Serverless Postgres (`pgvector`)** и **Gemini API** (`gemini-3.5-flash-lite` + fallback-цепочка + `gemini-embedding-001` для RAG; `PII_MASKING_ENABLED=true`).
  - Безопасные автомиграции Neon (`DATABASE_URL_UNPOOLED`, `to_regclass`-проверка, `AUTOCOMMIT`, `statement_cache_size=0` для pooler).
  - Полный отказ от Streamlit (`src/invoice_intelligence/ui/`) и переход на **Monochrome + KZ Sky-Cobalt** аудит-интерфейс (`web/`, Light/Dark тема, `AbortController`-защита от гонок запросов, индикаторы `Discrepancy`, `DELETE /documents/{id}` с 2-шаговым подтверждением).
  - **Межинстансный DB-backed Rate Limiter** (`Alembic 0006`, таблица `rate_limit_events`), заменивший in-memory ограничитель для serverless-среды.
  - **Актуализация ставок НДС РК 2026+** (Закон № 214-VIII ЗРК с 01.01.2026): стандартная `16%` (`standard_16` / `included_16`), льготные `10%` и `5%`, плюс обратная совместимость с исторической `12%`.
  - **Лёгкий frontend CI:** `Vitest` + `React Testing Library` (`web/src/test/workbench.test.tsx`) в GitHub Actions (`web-check`).
- **Optional Backlog:** живой прогон `pgvector/pgvector:pg16` в Docker, мультимодальный Vision-fallback для сканов на Vercel, multi-document PDF splitting, nullable `Invoice` для бланков и контролируемый A/B-тест двухпроходного извлечения длинных таблиц (`kz_03`).

---

## 13. Запуск и воспроизводимость

```bash
# 1. Python-окружение (DirectML GPU OCR опционально) и проверки
uv sync --dev --extra ocr-dml
uv run ruff check .
uv run pytest -q

# 2. Next.js 16 веб-интерфейс и Vitest-тесты
cd web
npm ci
npm run lint
npm test
npm run build
cd ..

# 3. Локальные модели Ollama (4 GiB VRAM)
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull bge-m3

# 4. API (PostgreSQL 16 + pgvector)
docker compose up --build

# 5. Бенчмарки
uv run python scripts/benchmark_models.py
uv run python scripts/eval_rag.py
```

Ключевые переменные (`.env.example`): `LLM_PROVIDER=local`, `OLLAMA_MODEL=qwen3:4b-instruct-2507-q4_K_M`, `OLLAMA_NUM_CTX=6144` (`LLAMA_ARG_FIT_TARGET=256`), `OLLAMA_EMBED_MODEL=bge-m3`, `RAG_ENABLED=true`, `OCR_DEVICE=auto`, `MATH_TOLERANCE=0.05`, `PII_MASKING_ENABLED=true`, `GUARDRAILS_ENABLED=true`.

Пересборка отчёта:

```bash
uv run python docs/report-src/build_assets.py
uv run python docs/report-src/render_assets.py
uv run python docs/report-src/render_report.py
```

---

## Приложение A. Глоссарий и артефакты

- **БИН / ИИН, KZ IBAN:** официальные алгоритмы mod-11 и ISO 13616 mod-97.
- **Hybrid RRF:** Reciprocal Rank Fusion, объединяющий BM25 и косинусный поиск `bge-m3`.
- **Refusal Gate:** детерминированный отказ от ответа без подтверждённого спана в чанках.
- **`doc_FAR`:** False Acceptance Rate среди документов со статусом `auto_accepted` (`0.0%` на Blind S4).
- **Coverage:** доля исполненных statements в `pytest-cov` (`71%` в CI без optional-модулей; ядро `90–100%`).

| Артефакт | Назначение |
| --- | --- |
| [`docs/PROJECT_REPORT_RU.pdf`](PROJECT_REPORT_RU.pdf) | PDF-отчёт, 16 стр. A4 landscape, с закладками |
| [`docs/PROJECT_REPORT_RU.md`](PROJECT_REPORT_RU.md) | Этот документ для GitHub и Confluence |
| [`docs/model_benchmark.md`](model_benchmark.md) | Бенчмарк 5 локальных LLM (4 GiB VRAM) |
| [`docs/rag_benchmark.md`](rag_benchmark.md) | Phase 7 Hybrid RAG (52 стр., RU+KK) |
| [`docs/assets/`](assets/) | 8 иллюстраций (SVG + PNG @2x) |
| `alembic/versions/0001–0006` | Схема БД PG16 + `pgvector` HNSW + `rate_limit_events` |
| `web/` | Next.js 16 Monochrome UI + Vitest тесты |
| `tests/` (14 файлов) | CI: `99 passed` · Local: `102 passed` |
| `reports/*.json` | Lockbox/eval JSON-отчёты (`.gitignore`) |

Все диаграммы и графики построены программно в `build_assets.py` из данных репозитория; обложка — векторная SVG-композиция.
