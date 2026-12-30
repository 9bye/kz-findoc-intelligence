# Облачный бенчмарк Gemini 3.5 Flash-Lite (`v1.10.0`, Vercel + Neon `pgvector`)

Измерение выполнено **30.12.2026** на живом продакшен-окружении [`kz-findoc-intelligence.vercel.app`](https://kz-findoc-intelligence.vercel.app) сразу после выкладки релиза **`v1.10.0`** (`148b635`, деплой `dpl_3rCQK8X4kHiSThodvoMgkY7JFyML`).

> **Важно про честность выборки:** все 5 новых документов сгенерированы локально (`generate_dataset(count=20, seed=2026)`, 2026 Налоговый кодекс РК — `16%` / `0%` / `Без НДС`, текстовый слой PDF, без реальных персональных данных). Размер выборки мал (`n=5` новых + `KZ_INV_050.pdf` из более раннего прогона), поэтому эти цифры характеризуют **работоспособность облачного продакшен-пайплайна**, а не статистическую точность на реальных сканах.

---

## 1. Окружение

- **Платформа:** Vercel Services (`Fluid Compute`, Next.js 16 + FastAPI Python 3.12).
- **БД:** Neon PostgreSQL 16 (`eu-central-1`), `pgvector` + GIN FTS (`to_tsquery('simple', :q_or)`), ревизия Alembic `0006_rate_limit_events`.
- **LLM:** `gemini-3.5-flash-lite` (OpenAI-compatible endpoint, `PII_MASKING_ENABLED=true`, `API_TIMEOUT=25`).
- **Эмбеддинги:** `gemini-embedding-001` (`1024`-dim).
- **OCR:** выключен в облаке (`OCR_ENABLED=false`).

---

## 2. Подокументные результаты (`v1.10.0`, `compare_invoices` против ground truth)

| Документ | Режим НДС | Ожидаемый код | Фактический код | `review_status` | Поля (17) | Попытки | LLM latency (ms) | Токены (in / out) | PII замаскировано |
| --- | --- | --- | --- | --- | :---: | :---: | :---: | :---: | --- |
| `KZ_INV_001` | `zero_0` | `[]` | `[]` | `auto_accepted` | **17/17** | 2 | `2806.47` | `2454 / 398` | `KZ_IBAN: 2, KZ_BIN_IIN: 2` |
| `KZ_INV_002` | `standard_16` | `[]` | `[]` | `auto_accepted` | **17/17** | 1 | `1564.44` | `2563 / 607` | `KZ_IBAN: 2, KZ_BIN_IIN: 2` |
| `KZ_INV_005` | `standard_16` | `TOTAL_MISMATCH` | `TOTAL_MISMATCH` | `rejected` | **17/17** | 1 | `3753.59` | `2524 / 533` | `KZ_IBAN: 2, KZ_BIN_IIN: 2` |
| `KZ_INV_009` | `exempt` | `INVALID_SUPPLIER_IBAN` | `INVALID_SUPPLIER_IBAN` | `rejected` | **17/17** | 1 | `5220.71` | `2573 / 660` | `KZ_IBAN: 2, KZ_BIN_IIN: 2` |
| `KZ_INV_014` | `standard_16` | `VAT_MISMATCH` | `VAT_MISMATCH` | `rejected` | **17/17** | 1 | `1662.46` | `2554 / 600` | `KZ_IBAN: 2, KZ_BIN_IIN: 2` |

Ранее загруженный в Neon счёт `KZ_INV_050.pdf` (`pipeline_version=0.8.1`, `gemini-3.5-flash-lite`): `DATE_ORDER_INVALID`, `rejected`, `1578.84 ms`.

### Сводные метрики (5 новых 2026 счетов)

- **Точность по полям (`compare_invoices`, 17 полей):** **`85/85 (100.0%)`**
- **Полное совпадение документов:** **`5/5 (100.0%)`**
- **Точное совпадение обнаруженных расхождений:** **`5/5 (100.0%)`**
- **Gate `review_status`:** `2/2` валидных → `auto_accepted` (включая `zero_0`, что подтверждает фикс `v1.10.0`), `3/3` с ошибками → `rejected` (**0** ложнопринятых ошибок на этой выборке).
- **Латентность LLM (5 новых):** среднее **`3.0 с`** (`3001.5 ms`), p50 **`2.8 с`** (`2806.5 ms`), мин/макс `1564.4 – 5220.7 ms`.
- **Средняя латентность LLM по всем 6 обработанным счетам в Neon (`/api/metrics/summary`):** **`2.8 с`** (`2764.42 ms`).
- **Оценочная стоимость (по тарифной таблице `gpt-4o-mini` в `extractor.py`):** `$0.004249` суммарно за 7 записей (фактически Gemini Free Tier — `$0`).

---

## 3. Живой тест Hybrid RAG Q&A (`hybrid_pgvector` + FTS `OR`)

Проверка выполнена на `cloud26_KZ_INV_002.pdf` (`cbd974b1-89bd-4eba-92e4-e179134201e6`):

| Тип вопроса | Вопрос | `retrieval_mode` | `vector_score` | `lexical_score` | `answered` | `grounding_verified` | Latency (ms) |
| --- | --- | --- | :---: | :---: | :---: | :---: | :---: |
| Ответ есть | «Какая итоговая сумма к оплате и ставка НДС?» | `hybrid_pgvector` | `0.705806` | **`0.3`** | `true` | `true` | `1223.58` |
| Ответа нет | «Какой размер неустойки за просрочку поставки указан в этом счёте?» | `hybrid_pgvector` | — | — | `false` | `true` | `512.48` |

`lexical_score = 0.3` подтверждает, что исправление `P1-7` (`plainto_tsquery` → stopword-отфильтрованный OR-запрос `to_tsquery('simple', :q_or)`) работает вживую на PostgreSQL 16 + `pgvector` в Neon.

---

## 4. Состояние живой витрины Neon (`7` документов)

Старые записи `failed` и `demo_02` с битой кодировкой `■■■` удалены через `DELETE /api/documents/{id}` (`HTTP 204`). На витрине осталось **7 показательных документов**:

- **2 `auto_accepted`:** `cloud26_KZ_INV_001.pdf` (`zero_0`), `cloud26_KZ_INV_002.pdf` (`standard_16`)
- **4 `rejected`:** `cloud26_KZ_INV_005.pdf` (`TOTAL_MISMATCH`), `cloud26_KZ_INV_009.pdf` (`INVALID_SUPPLIER_IBAN`), `cloud26_KZ_INV_014.pdf` (`VAT_MISMATCH`), `KZ_INV_050.pdf` (`DATE_ORDER_INVALID`)
- **1 `quarantined`:** `demo_03_prompt_injection_guard.pdf` (prompt injection)

---

## 5. Ограничения

1. **Малый синтетический набор (`n=5` + `KZ_INV_050`):** на реальных многостраничных договорах и сканах РК точность и латентность будут отличаться. Реалистичный ориентир по сканам зафиксирован в `Blind Sample 4` (см. `README.md`).
2. **Нет OCR в облачном деплое Vercel:** сканированные PDF получают `scanned_needs_ocr`.
3. **Задержка HTTP выше задержки LLM** (`9.7–14.5 с` wall time против `1.6–5.2 с` LLM): оставшееся время занимают генерация эмбеддингов `gemini-embedding-001`, сетевые вызовы и транзакции Neon Postgres.
