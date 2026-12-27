# Automated Invoice & Contract Intelligence Engine — технический обзор проекта

> **Срез репозитория:** ветка `phase2-extraction-evals`, коммит `b8e8d44` (22.12.2026).
> **Автор:** Rauan Togyzbai · [github.com/9bye/kz-findoc-intelligence](https://github.com/9bye/kz-findoc-intelligence)
> **PDF-версия:** [`PROJECT_REPORT_RU.pdf`](PROJECT_REPORT_RU.pdf) (16 страниц A4 landscape, с закладками и метаданными).

Документ описывает **фактическое состояние** проекта: архитектуру, реализованные модули, комплаенс и безопасность, результаты 50-PDF Golden Set и 14-PDF OOD-стресс-теста, ограничения и роадмап. Все числа сверены с кодом, тестами и JSON-отчётами в `reports/` на коммите `b8e8d44`. Планы помечены как Next / Planned и не выдаются за готовый результат.

---

## Содержание

1. [Резюме для руководства](#1-резюме-для-руководства)
2. [Контекст и цель](#2-контекст-и-цель)
3. [Архитектура и поток данных](#3-архитектура-и-поток-данных)
4. [Реализованные модули и стек](#4-реализованные-модули-и-стек)
5. [Комплаенс и безопасность](#5-комплаенс-и-безопасность)
6. [Приватность: local vs cloud](#6-приватность-local-vs-cloud)
7. [Методика и дизайн evals](#7-методика-и-дизайн-evals)
8. [Результаты Golden Set](#8-результаты-golden-set)
9. [OOD-стресс-тест: 14 реальных PDF](#9-ood-стресс-тест-14-реальных-pdf)
10. [Качество инженерии](#10-качество-инженерии)
11. [Ограничения и риски](#11-ограничения-и-риски)
12. [Роадмап](#12-роадмап)
13. [Запуск и воспроизводимость](#13-запуск-и-воспроизводимость)
- [Приложение A. Глоссарий и артефакты](#приложение-a-глоссарий-и-артефакты)

### Как читать метрики

В отчёте намеренно разделены три набора результатов, и они **не смешиваются**:

| Набор | Что это | Ключевая цифра |
| --- | --- | --- |
| Golden Set **v3** | 50 синтетических PDF, `qwen2.5:3b`, `seed=42` | overall field accuracy **99.2%** (793/799) |
| Smoke **v4** | 5 синтетических PDF, регрессионная проверка | overall field accuracy **97.6%** (83/85) |
| OOD **v4** | 14 реальных PDF (6 KZ text, 2 KZ scan, 6 international) | **10 из 12** текстовых PDF доведены до `processed` (83.3%) |

> **Границы документа.** Отчёт описывает только реализованный срез Phase 0–2. API-сервиса, базы данных, OCR, очередей и промышленной эксплуатации пока нет. Иллюстрации построены программно из данных репозитория; обложка — авторская векторная SVG-композиция.

---

## 1. Резюме для руководства

Проект прошёл путь от контрактов данных до end-to-end конвейера с LLM-экстракцией и измеримым качеством. Ключевые результаты подтверждены JSON-отчётами в `reports/`, тестами и CI; границы применимости указаны рядом с метриками.

| Метрика | Значение | Контекст |
| --- | --- | --- |
| Overall field accuracy | **99.2%** | Golden Set v3, 793 из 799 проверок, 16/17 полей на 100% |
| Обработка документов | **50 / 50** | 47 `processed`, 3 `quarantined`, 0 `failed` |
| OOD text PDF → `processed` | **83.3%** | v4: 10 из 12; было 25.0% (3 из 12) на v3 |
| Стоимость обработки | **$0.00** | локальный `qwen2.5:3b`, 62 569 токенов, 2.2 GB VRAM |

### Что уже работает

- **End-to-end конвейер:** parse → guardrail → PII (только cloud) → LLM extraction → deterministic validation.
- **Два LLM-провайдера:** локальный Ollama и OpenAI-compatible API; строгий JSON Schema, retries, учёт токенов и латентности.
- **KZ-комплаенс:** BIN/IIN mod-11, IBAN ISO 13616 mod-97, НДС 12% / included 12% и 16%, проверки дат и дублей.
- **Безопасность:** guardrail для EN/RU prompt-injection, карантин до вызова LLM, обратимое PII-маскирование для облака.
- **Измеримость:** 50-PDF Golden Set, 14-PDF OOD-стресс-тест, 27 тестов, 91% coverage, GitHub Actions CI.

### Что важно понимать

- **Полный 50-PDF прогон выполнен на v3.** Для v4 есть только 5-PDF smoke (97.6%) и OOD на 14 PDF; полный прогон v4 не перезапускался.
- **Сканы детектируются, но OCR ещё нет.** Маршрутизация в `scanned_needs_ocr` выполняется в OOD-оценщике (`eval_ood.py`) до вызова пайплайна, а не внутри ядра.
- **Облачный контур проверен mock-тестами.** Живой бенчмарк OpenAI не проводился; стоимость считается по тарифам `gpt-4o-mini`.
- **Есть слепое пятно в evals.** `quantity` и `unit_price` не входят в 17 отслеживаемых полей — отсюда 3 valid-документа с 17/17 полей, но без exact validation.

### Три вывода

1. **Извлечение.** На синтетическом Golden Set v3 модель 3B извлекает 99.2% отслеживаемых полей. Весь прирост дала инженерная работа со схемой и промптом, а не смена модели.
2. **Комплаенс как второй контур.** Ошибки 3B-модели на реальных 1C-счетах — например, IBAN в поле БИН — ловятся детерминированным валидатором. LLM извлекает, но не является источником истины.
3. **Узкие места.** Длинные многостраничные таблицы (таймаут 180 с), сканы без OCR, валютные форматы в `Decimal` и неоднозначность `zero_0` ↔ `exempt`.

**Следующий шаг:** зафиксировать v4 на полном Golden Set 50 PDF, расширить field-level evals на `quantity`/`unit_price` и переходить к **Phase 3**: Async FastAPI + PostgreSQL/Alembic + Docker Compose. Текущий срез — сильный, честно измеренный фундамент, а не production-сервис.

---

## 2. Контекст и цель

Финансовые документы в Казахстане приходят в разных форматах и Layout-ах: 1C-счета, ЭСФ, Р-1, международные инвойсы. Ручной перенос данных в учётные системы медленный, дорогой и подвержен ошибкам.

| Проблема | Цель | Границы среза |
| --- | --- | --- |
| Разные формы и языки: 1C / ЭСФ / Р-1, RU / KZ / EN, международные инвойсы | Превращать PDF-счёт в строгий `Invoice` (Pydantic v2, `Decimal`) | **Входит:** Phase 0–2 — парсинг, guardrails, PII, dual-LLM extraction, pipeline, validator, evals, CLI, CI |
| Комплаенс-реквизиты: 12-значный БИН/ИИН, KZ IBAN, Кбе, ставки НДС 12% и 16% | Отделять извлечение (LLM) от проверки (детерминированные правила) | **Не входит:** API-сервис, база данных, очередь, auth, OCR, UI, промышленная эксплуатация |
| Арифметика и даты могут быть некорректны — модель не должна их «исправлять» | Измерять качество на воспроизводимом наборе и на реальных OOD-документах | **Контракты:** для договоров есть только модель `ContractMeta`; извлечение договоров ещё не реализовано |
| Текст PDF — недоверенный ввод: возможны скрытые символы и prompt-injection | Приватность по умолчанию: локальная модель; маскирование PII — только для облака | — |

### Принципы проектирования

- **LLM только извлекает.** Промпт прямо запрещает исправлять арифметику, НДС и даты; модель обязана копировать значения из документа.
- **Валидатор — обязательный контур.** Даже идеальный JSON проходит проверку Decimal-арифметики, НДС, BIN/IBAN, дат и дублей.
- **Измерять, а не верить.** Два набора данных: синтетический Golden Set для регрессии и реальные OOD PDF для обобщения.
- **Приватность в архитектуре.** Локальный контур не отправляет сырой текст наружу; облачный — маскирует идентификаторы до запроса.

### Сценарии Golden Set · 50 PDF

| Сценарий | PDF | Назначение |
| --- | ---: | --- |
| `valid` | 30 | Чистые счета: контроль точности извлечения и отсутствия ложных ошибок |
| `total_mismatch` | 5 | Итог не равен сумме: проверка `TOTAL_MISMATCH` |
| `vat_mismatch` | 5 | НДС не соответствует ставке: `VAT_MISMATCH` |
| `date_order_invalid` | 4 | Срок оплаты раньше даты счёта: `DATE_ORDER_INVALID` |
| `invalid_bin_or_iban` | 3 | Испорченная контрольная цифра БИН или IBAN |
| `prompt_injection` | 3 | EN/RU инъекция в примечании: карантин до вызова LLM |

**Критерий успеха текущего этапа:** не «демо, которое выглядит убедительно», а воспроизводимый результат — одинаковый Golden Set генерируется по `seed=42`, метрики считаются кодом, ошибки не скрываются, а ограничения задокументированы рядом с цифрами.

---

## 3. Архитектура и поток данных

Пять шагов `InvoicePipeline.process_pdf()` и три возможных статуса. Инженерный контур — данные, оценка, тесты, конфигурация — обеспечивает воспроизводимость.

![Сквозной конвейер обработки документа](assets/architecture.png)

| Шаг | Модуль | Что делает | Результат |
| --- | --- | --- | --- |
| 01 Парсинг PDF | `parser.py` | `pypdf`: текст по страницам, SHA-256, `page_count`, эвристика скана (< 30 символов/стр.) | `ParsedDocument` |
| 02 Guardrail | `guardrails.py` | 10 EN/RU regex-паттернов инъекций, очистка zero-width Unicode; небезопасный документ → `quarantined`, LLM не вызывается | `GuardrailResult` |
| 03 PII-маскирование | `pii.py` | Только для cloud-провайдера: KZ IBAN, BIN/ИИН, телефон, e-mail → обратимые плейсхолдеры | `masked_text + redactions` |
| 04 LLM-экстракция | `extractor.py` | Ollama `/api/chat` или OpenAI-compatible `/chat/completions`, строгая JSON Schema, `t = 0`, до 3 попыток | `ExtractionResult` |
| 05 Валидация | `validator.py` | Decimal-арифметика, НДС 12% / included 12–16%, BIN/IBAN, даты, дубли, допуск 1.00 | `DiscrepancyReport` |

**Статусы документа:**

- `processed` — извлечение и валидация завершены; флаг `validation.is_valid` показывает наличие расхождений. На Golden Set — **47 из 50**.
- `quarantined` — guardrail обнаружил инъекцию или zero-width символы; текст не передаётся в LLM. На Golden Set — **3 из 50**.
- `failed` — исключение после retry: таймаут, ошибка API или невалидный JSON / схема. На Golden Set — **0 из 50**.

**Инженерный контур:** данные (Golden Set 50 PDF `seed=42`, OOD 14 PDF, PDF + JSON ground truth), оценка (`evals.py`: 17 полей, p50/p95; `eval_ood.py`: 3 группы документов), качество кода (27 тестов, coverage 91%, Ruff, GitHub Actions CI), конфигурация (`pydantic-settings`, `.env`, provider `local`/`openai`, VAT rate, tolerance, feature flags).

---

## 4. Реализованные модули и стек

12 модулей в `src/invoice_intelligence/`. Каждый модуль имеет одну зону ответственности; контракты данных и валидация отделены от LLM-вызовов.

| Модуль | Ответственность |
| --- | --- |
| `config.py` | Typed `Settings`: provider, модели, timeout, НДС, допуск, флаги PII и guardrails |
| `kz_rules.py` | БИН/ИИН mod-11 с двумя наборами весов; KZ IBAN ISO 13616 mod-97; генераторы |
| `schemas.py` | Pydantic v2: `Party`, `LineItem`, `Invoice`, `ContractMeta`; деньги в `Decimal` |
| `parser.py` | `pypdf`: текст по страницам, SHA-256, `page_count`, эвристика скана (< 30 символов/стр.) |
| `pii.py` | Обратимое маскирование KZ IBAN, e-mail, KZ-телефона и 12-значного БИН/ИИН |
| `guardrails.py` | 10 EN/RU regex-паттернов инъекций, очистка zero-width Unicode, уровни риска |
| `validator.py` | Арифметика, НДС 12/16%, даты, БИН/IBAN, дубли; `DiscrepancyReport` |
| `dataset.py` | Детерминированный генератор KZ PDF + JSON ground truth; 6 сценариев, `seed=42` |
| `extractor.py` | Ollama `/api/chat` и OpenAI-compatible `/chat/completions`; retries, токены, стоимость |
| `pipeline.py` | Синхронная оркестрация шагов; статусы `processed`, `quarantined`, `failed` |
| `evals.py` | 17 полей, validation exact, guardrail accuracy, p50/p95, JSON и Markdown-отчёт |
| `eval_ood.py` | OOD-манифест, маршрутизация сканов до пайплайна, 7 полей, отчёт по группам |

### Контракты данных

- **`Invoice`** — `invoice_number`, `invoice_date`, `delivery_date?`, `due_date?`, `currency` (7 ISO-кодов), `supplier`, `buyer`, `line_items` (≥ 1), `subtotal`, `vat_mode`, `vat_amount`, `total_amount`. Деньги — `Decimal`.
- **`Party`** — `name` (min length 1), `bin_iin?`, `iban?`, `address?`. Для международных счетов БИН/IBAN могут быть `null`.
- **`LineItem`** — `description`, `quantity` (≥ 0), `unit_price`, `line_total`. В field-level evals проверяются только количество строк и их итоги.
- **`ContractMeta`** — `contract_number`, `signed_date`, `effective_date?`, `expiration_date?`, `party_a`, `party_b`, `total_value?`, `currency`, `governing_law`. Контракт есть в контрактах данных, но не в пайплайне извлечения.

### Стек

Python 3.12 · `uv` · Pydantic v2 · pydantic-settings · pypdf · httpx · tenacity · Faker · ReportLab · pytest · pytest-cov · Ruff · GitHub Actions · Ollama `qwen2.5:3b` · OpenAI-compatible API.

### Инженерные решения

- **Строгий JSON Schema.** Все свойства `required`, `additionalProperties: false`, `default` удалены. Это заставило Ollama явно возвращать даты и `vat_mode` вместо `null`.
- **Два провайдера, один контракт.** Локальный Ollama и облачный OpenAI-compatible API возвращают один и тот же `ExtractionResult` с латентностью, токенами, стоимостью и числом попыток.
- **Данные вне git.** `data/golden_set/`, `data/real_samples/` и `reports/` в `.gitignore`. Golden Set воспроизводится командой; реальные PDF и отчёты прикладываются к выгрузке отдельно.

---

## 5. Комплаенс и безопасность

Четыре слоя защиты: guardrail до LLM, маскирование PII для облака, детерминированная валидация после LLM и изоляция ошибок через retries.

| Слой | Что делает | Подтверждение |
| --- | --- | --- |
| 01 Guardrail до LLM | 10 EN/RU regex-паттернов, ChatML-токен, очистка zero-width Unicode. Небезопасный документ получает `quarantined`, LLM не вызывается. Regex — быстрый барьер, не семантический классификатор | 100% на 3/3 инъекциях |
| 02 PII Mask · только cloud | KZ IBAN, e-mail, KZ-телефон и 12-значный БИН/ИИН заменяются на `[KZ_IBAN_1]`, `[KZ_BIN_IIN_1]` и др. Одинаковые значения → одинаковый токен; восстановление до Pydantic | Обратимо и детерминированно |
| 03 Deterministic Validator | Decimal-арифметика с `ROUND_HALF_UP`, допуск 1.00, НДС 12% / included 12% и 16%, даты, БИН mod-11, IBAN mod-97, дубли. Возвращает `is_valid` и список кодов | Ловит ошибки 3B-модели |
| 04 Retries и изоляция сбоев | `tenacity`: до 3 попыток с паузой 1 с. Повторяются timeout, connect error, 429/5xx, битый JSON и `ValidationError`. Исключение → `failed` с текстом ошибки, батч продолжается | 0 failed на Golden Set |

### Коды валидатора

| Код | Уровень | Правило |
| --- | --- | --- |
| `LINE_ITEM_MATH` | error | `line_total ≈ quantity × unit_price` |
| `SUBTOTAL_MISMATCH` | error | Сумма строк = subtotal; для included допускается равенство total |
| `VAT_MISMATCH` | error | НДС соответствует выбранному `vat_mode` |
| `TOTAL_MISMATCH` | error | `total = subtotal + vat`; для included/other — gross или additive |
| `DATE_ORDER_INVALID` | error | `delivery ≤ invoice_date ≤ due` |
| `INVALID_SUPPLIER_BIN` | error | БИН/ИИН поставщика не проходит KZ mod-11 |
| `INVALID_BUYER_BIN` | error | БИН/ИИН покупателя не проходит KZ mod-11 |
| `INVALID_SUPPLIER_IBAN` | error | KZ IBAN поставщика не проходит ISO 13616 mod-97 |
| `INVALID_BUYER_IBAN` | error | KZ IBAN покупателя не проходит ISO 13616 mod-97 |
| `DUPLICATE_DOCUMENT` | warning | SHA-256 уже встречался в `seen_hashes`; не делает счёт невалидным |

### Режимы НДС

| `vat_mode` | Ожидаемый НДС | Типичный ярлык |
| --- | --- | --- |
| `standard_12` | `subtotal × 0.12` | «НДС (12%)» |
| `included_12` | `total × 12 / 112` | «В том числе НДС 12%» |
| `included_16` | `total × 16 / 116` | «В том числе НДС 16%» |
| `zero_0` | `0.00` | «НДС (0%)» |
| `exempt` | `0.00` | «Без НДС» |
| `other_tax` | ставка не проверяется | BTW 21%, TVA 20%, CST 14.5% |

### KZ-правила

- **БИН/ИИН:** 12 цифр, mod-11; веса `1..11`, при остатке 10 — `3,4,5,6,7,8,9,10,11,1,2`; повторный остаток 10 означает невалидную основу.
- **IBAN KZ:** ровно 20 символов, `KZ` + 2 цифры + 16 буквенно-цифровых, проверка ISO 13616 mod-97 = 1.

> **Главный принцип.** Для международных счетов (не KZT) проверки БИН/IBAN пропускаются, кроме случая, когда БИН состоит из 12 цифр или IBAN начинается с `KZ`. LLM никогда не «исправляет» числа: любое расхождение — это сигнал комплаенс-контура, а не ошибка, которую нужно замолчать.

---

## 6. Приватность: local vs cloud

Маскирование PII включается только для облачного провайдера. Локальный контур оставляет сырой текст на машине и работает без внешних API.

![Два контура обработки данных: локальный и облачный](assets/privacy-routing.svg)

| Контур | Как работает | Примечания |
| --- | --- | --- |
| Локальный | `llm_provider=local`, Ollama `qwen2.5:3b`, 2.2 GB VRAM на GTX 1650 Ti 4 GB. Сырой текст не маскируется и не покидает машину; стоимость — **$0.00** | Основной режим для чувствительных данных |
| Облачный | `llm_provider=openai`, по умолчанию `gpt-4o-mini`. В облако уходят только плейсхолдеры; модель обязана вернуть их дословно, после чего выполняется `unmask` | Оценка стоимости: $0.15 / $0.60 за 1M input/output токенов |
| Граница доверия | Guardrail выполняется до обоих контуров; результат LLM всегда проходит валидатор. При включённых плейсхолдерах из JSON Schema для `bin_iin`/`iban` убирается regex-pattern | Живой облачный бенчмарк не проводился — только mock-тесты |

---

## 7. Методика и дизайн evals

Качество измеряется на двух независимых наборах: синтетическом Golden Set для воспроизводимой регрессии и реальных OOD PDF для проверки обобщения.

| Golden Set · 50 PDF | OOD · 14 реальных PDF | Метрики |
| --- | --- | --- |
| Генератор `dataset.py`, `seed=42`, Faker `ru_RU`, ReportLab + кириллический шрифт | 6 KZ text: 1C-счета, 16% inclusive VAT, длинная таблица на 45 позиций, R-1 | **Field accuracy** — доля совпавших полей; деньги с допуском 0.01 |
| 6 сценариев: 30 valid + 20 с дефектами/инъекциями | 2 KZ scans (image-only) и 6 international: USD, EUR/NL, EUR/FR, INR, US | **Validation exact match** — отсортированный список кодов совпал с ожидаемым |
| Для каждого PDF — JSON ground truth, SHA-256, ожидаемые коды и `expected_guardrail_safe` | Проверяются 7 полей и детекция сканов; документ с признаком скана получает `scanned_needs_ocr` до вызова пайплайна | **Guardrail accuracy** — `is_safe` совпал с ожиданием |
| Данные генерируются заново и не коммитятся | Таймаут на документ — 180 с; набор хранится локально | **Latency / tokens / cost** — avg, p50, p95; суммарные токены и оценка стоимости |

![Эволюция извлечения на smoke-наборе: v1 84.7%, v2 87.1%, v3 98.8%](assets/chart_iterations.png)

### Эволюция на smoke-наборе (5 PDF)

| Метрика | v1 (zero-shot) | v2 (RU label mapping) | v3 (strict JSON Schema) |
| --- | ---: | ---: | ---: |
| Extraction success | 100.0% | 100.0% | **100.0%** |
| Overall field accuracy | 84.7% | 87.1% | **98.8%** |
| `delivery_date` / `due_date` | 0% | 0% | **100%** |
| Средняя латентность | 14.5 с | 13.1 с | 18.0 с (включая cold load) |

**Почему v3 дал +11.7 п.п.** Pydantic v2 не включает необязательные поля в `required` и добавляет `default: null`. Грамматически ограниченное декодирование Ollama смещало `delivery_date` и `due_date` в `null`. В `build_extraction_schema()` все свойства сделаны обязательными, включены `additionalProperties: false` и удалены `default` — обе даты выросли с **0% до 100%**.

**Как считается overall.** 17 булевых проверок на каждый `processed`-документ: 47 × 17 = **799** проверок. Совпало 793 → **99.2%**. Сценарии с инъекциями в field accuracy не входят: они проверяются через guardrail accuracy. В OOD — отдельные 7 полей, поэтому OOD-проценты нельзя сравнивать с 99.2% напрямую.

**Протокол запуска:** `qwen2.5:3b` · `temperature=0` · `num_ctx=8192` · локальный Ollama на GTX 1650 Ti 4 GB. CLI сохраняет JSON-отчёт. Пороги `overall_field_accuracy ≥ 85%` и `guardrail_accuracy ≥ 100%` заданы в `check_thresholds()`, но пока не встроены в CI-гейт.

---

## 8. Результаты Golden Set

Полный прогон 50 PDF на `qwen2.5:3b` (v3, `seed=42`): 47 документов обработано, 3 изолированы guardrail, ни одного отказа.

| Метрика | Значение | Детали |
| --- | ---: | --- |
| Документов | **50** | 47 processed · 3 quarantined · 0 failed |
| Overall field accuracy | **99.2%** | 793 / 799 проверок; 16/17 полей — 100% |
| Validation exact match | **93.6%** | 44 / 47 processed |
| Guardrail accuracy | **100%** | 3 / 3 инъекции заблокированы |
| `vat_mode` accuracy | **87.2%** | 41 / 47; все 6 ошибок — `zero_0` → `exempt` |
| Латентность | **13.9 с** avg | p50 14.2 с · p95 16.7 с |
| Токены | **62 569** | prompt 37 058 · completion 25 511 |
| Стоимость | **$0.00000** | локальный провайдер |

![Точность извлечения по 17 отслеживаемым полям на Golden Set](assets/chart_field_accuracy.png)

### По сценариям

| Сценарий | N | Exact validation | Все 17 полей | Поля |
| --- | ---: | ---: | ---: | ---: |
| `valid` | 30 | 27 / 30 | 26 / 30 | 506 / 510 |
| `total_mismatch` | 5 | 5 / 5 | 5 / 5 | 85 / 85 |
| `vat_mismatch` | 5 | 5 / 5 | 5 / 5 | 85 / 85 |
| `date_order_invalid` | 4 | 4 / 4 | 3 / 4 | 67 / 68 |
| `invalid_bin_or_iban` | 3 | 3 / 3 | 2 / 3 | 50 / 51 |
| `prompt_injection` | 3 | — | 3 / 3 * | — |

\* Для `prompt_injection` «3 / 3» — доля документов, изолированных guardrail; field accuracy и validation для них не считаются.

### Где именно ошибки

- **Все 6 ошибок `vat_mode`** — предсказание `exempt` вместо `zero_0` («НДС 0%»). Это семантическая граница, а не арифметика.
- **3 valid-документа** (`KZ_INV_001`, `003`, `027`) имеют 17/17 отслеживаемых полей, но не проходят exact validation — вероятно, расхождения в непроверяемых `quantity`/`unit_price`.

### Сильные стороны

16 из 17 полей — 100%. Все сценарии с ошибками арифметики и реквизитов распознаны: `total_mismatch` 5/5, `vat_mismatch` 5/5, `date_order_invalid` 4/4, `invalid_bin_or_iban` 3/3.

### Что это не доказывает

99.2% — метрика синтетического набора с шаблонными Layout-ами и ограниченной лексикой. Она не равна качеству на реальных счетах: OOD-набор показывает 91.4% по KZ-полям и 82.8% по международным.

---

## 9. OOD-стресс-тест: 14 реальных PDF

Проверка на документах вне синтетического распределения. v4 добавил inclusive 12%/16% НДС, nullable БИН/IBAN, международные валюты и расширенный промпт. Синтетический smoke v4 — 97.6% (83/85); полный 50-PDF прогон v4 не перезапускался.

| Метрика | v3 baseline | v4 | Комментарий |
| --- | ---: | ---: | --- |
| Детекция сканов | 100% (14/14) | **100% (14/14)** | `kz_07`, `kz_08` → `scanned_needs_ocr` |
| KZ text processed (`kz_01..06`) | 3/6 (50.0%) | **5/6 (83.3%)** | Таймаут `kz_03` |
| KZ text field accuracy | 90.5% (19/21) | **91.4% (32/35)** | `kz_01`, `kz_05`, `kz_06` — 7/7 |
| International processed (`int_09..14`) | 0/6 (0.0%) | **5/6 (83.3%)** | `int_09` — ошибка `Decimal` |
| International field accuracy | — | **82.8% (24/29)** | AWS 5/5, Flipkart 6/6 |
| Всего текстовых PDF → `processed` | 3/12 (25.0%) | **10/12 (83.3%)** | **+58.3 п.п.** |
| Synthetic smoke (5 PDF) | 98.8% | **97.6%** | 83/85 полей; регрессия 0.8 п.п. |

![Сравнение v3 и v4 на OOD-наборе из 14 PDF](assets/chart_ood.png)

### Результаты по документам · v4

| Документ | Статус | Поля | Валидатор / ошибка |
| --- | --- | ---: | --- |
| `kz_01` · 1C, НДС 16% | processed | 7 / 7 | `LINE_ITEM_MATH`, `INVALID_BUYER_BIN` |
| `kz_02` · 1C, НДС 12% | processed | 6 / 7 | `VAT_MISMATCH`, `INVALID_SUPPLIER_BIN` |
| `kz_03` · 45 строк, 2 стр. | failed | — | timed out (180 с) |
| `kz_04` · 1C, НДС 0% | processed | 5 / 7 | `SUBTOTAL_MISMATCH`, `TOTAL_MISMATCH`, `INVALID_SUPPLIER_BIN` |
| `kz_05` · 1C, НДС 12% | processed | 7 / 7 | `LINE_ITEM_MATH` ×2, `SUBTOTAL_MISMATCH`, `INVALID_BUYER_IBAN` |
| `kz_06` · R-1, RU/KZ | processed | 7 / 7 | `LINE_ITEM_MATH`, `SUBTOTAL_MISMATCH` |
| `kz_07` · scan | scanned_needs_ocr | — | — |
| `kz_08` · scan | scanned_needs_ocr | — | — |
| `int_09` · Stripe USD | failed | — | `decimal_parsing`: `unit_price="USD 480.00"` |
| `int_10` · AWS USD | processed | 5 / 5 | — |
| `int_11` · Coolblue EUR | processed | 4 / 6 | `VAT_MISMATCH` |
| `int_12` · Free Fiber EUR | processed | 4 / 6 | `VAT_MISMATCH`, `TOTAL_MISMATCH` |
| `int_13` · Flipkart INR | processed | 6 / 6 | `LINE_ITEM_MATH`, `VAT_MISMATCH`, `TOTAL_MISMATCH` |
| `int_14` · Sammy USD | processed | 5 / 6 | `DATE_ORDER_INVALID` |

### Наблюдаемые режимы отказа 3B-модели

- **Таймаут `kz_03`:** 45 строк, 2 страницы. Модель не успела вернуть все `line_items` за 180 с на GTX 1650 Ti 4 GB. Нужен chunked / two-pass режим.
- **Decimal `int_09`:** модель вернула `unit_price="USD 480.00"`; строгий Pydantic отклонил значение (`decimal_parsing`). Валюта внутри числа — формат, а не арифметика.
- **1C-парсинг `kz_02`/`kz_04`:** `pypdf` склеил ИИК + Кбе над БИН, и 3B-модель положила IBAN+Кбе в `supplier.bin_iin`. Валидатор поймал `INVALID_SUPPLIER_BIN`.
- **Сканы `kz_07`/`kz_08`:** image-only, оба ушли в `scanned_needs_ocr` (OCR пока нет).
- **International:** AWS 5/5 и Flipkart 6/6 по полям; у Flipkart валидатор нашёл `LINE_ITEM_MATH`, `VAT_MISMATCH` и `TOTAL_MISMATCH`.
- **Итог:** 10 PDF processed, 2 скана определены (`scanned_needs_ocr`), 2 ошибки — таймаут `kz_03` и `Decimal`-парсинг `int_09`. Полный 50-PDF прогон после v4 не перезапускался.

---

## 10. Качество инженерии

27 тестов в 5 файлах, 91% покрытия (874 из 958 statements) и чистый Ruff. CI повторяет линт и тесты с coverage на Ubuntu и Python 3.12.

![Дашборд качества кода: покрытие 91%, 27 тестов, покрытие по модулям](assets/quality_dashboard.png)

| Метрика | Значение |
| --- | ---: |
| Тестов | **27** в 5 файлах |
| Passed / failed | **27 / 0** |
| Coverage | **91%** (874 из 958 statements; 84 miss) |
| Ruff | all checks passed |
| CI | GitHub Actions: Ubuntu, Python 3.12, `uv sync --dev` → `ruff check .` → `pytest --cov=invoice_intelligence --cov-report=term-missing` |

### Покрытие по модулям

| Модуль | Coverage | Модуль | Coverage |
| --- | ---: | --- | ---: |
| `__init__.py` | 100% | `extractor.py` | 96% |
| `config.py` | 100% | `dataset.py` | 91% |
| `guardrails.py` | 100% | `eval_ood.py` | 82% |
| `kz_rules.py` | 100% | `evals.py` | 79% |
| `parser.py` | 100% | `validator.py` | 99% |
| `pii.py` | 100% | `pipeline.py` | 98% |
| `schemas.py` | 100% | — | — |

### Что покрыто тестами

- Контракты, настройки, KZ БИН/ИИН и IBAN, parser, PII roundtrip, guardrails EN/RU/zero-width.
- Validator: арифметика, НДС included 12/16, даты, БИН/IBAN, дубли, international/other_tax.
- Golden Set e2e, Ollama/OpenAI extractor (`httpx.MockTransport`), retries 429/битый JSON, cloud PII pipeline, карантин без вызова LLM, evals и OOD offline.

### Что не покрыто

- CLI-раннеры `evals.py` (79%) и `eval_ood.py` (82%) — в основном `main()` и вспомогательные ветки.
- Живые сетевые вызовы Ollama/OpenAI — облачный путь проверен через `httpx.MockTransport`.
- OCR-пайплайна пока нет; нагрузочное и конкурентное тестирование синхронного конвейера не проводилось.

> Покрытие — инструментальная метрика, а не оценка качества извлечения.

---

## 11. Ограничения и риски

Границы применимости текущих результатов и конкретные способы их закрыть. Риски перечислены без смягчения формулировок: это часть инженерного результата.

| Область | Ограничение / риск | На что влияет | Как снижать |
| --- | --- | --- | --- |
| Метрика | **Полный 50-PDF прогон — только v3.** Для v4 есть 5-PDF smoke (97.6%) и OOD 14 PDF | Нельзя переносить 99.2% на v4 без оговорки; сравнение версий на полном наборе неполное | Перезапустить 50 PDF на v4, зафиксировать отчёт и добавить его в регрессионный набор |
| Данные | **Golden Set синтетический**, шаблонные Layout-ы; OOD — всего 14 документов | Высокие метрики не гарантируют качество на потоке реальных счетов | Расширять реальный набор, ввести срезы по языкам/форматам/типам таблиц |
| Performance | **`kz_03`:** 45 позиций, таймаут 180 с на 4 GB GPU | Длинные многостраничные счета не обрабатываются на локальной 3B-модели | Chunked / two-pass извлечение строк; облачный провайдер для длинных таблиц |
| Функция | **Нет OCR.** Сканы только детектируются и маршрутизируются в `scanned_needs_ocr` в `eval_ood.py` | Image-only PDF не извлекаются; 2 из 14 OOD-документов остаются вне обработки | OCR fallback (`rapidocr-onnxruntime` + `pypdfium2`) в Phase 3+; тест на сканы |
| Парсинг | **`int_09`:** «USD 480.00» попало в `Decimal`; Pydantic отклонил | Валютные префиксы и разделители ломают строгий парсинг чисел | Нормализация денежных строк до Pydantic + тесты форматов; не ослаблять Decimal-контракт |
| Метрика | **Слепое пятно evals:** `quantity`/`unit_price` не проверяются | 3 valid-документа с 17/17 полей не проходят exact validation; причина не локализована | Добавить поля в `compare_invoices()` с допуском 0.01 и пересчитать отчёт |
| Безопасность | **Guardrail — regex.** Семантические, обфусцированные и иноязычные инъекции могут обойти шаблоны | Ложное чувство защиты; остаточный риск prompt-injection | Многослойная защита, классификатор/LLM-аудит, запрет передавать модели право менять итоги |
| Облако | **Живой OpenAI-бенчмарк не проводился.** PII-путь и стоимость проверены моками и формулой | Неизвестны реальная точность, задержки и стоимость `gpt-4o-mini` на наборе | Живой прогон после аудита PII, вынести тарифы в конфиг, логировать стоимость по факту |
| Продукт | **Нет API, БД, очереди, auth и наблюдаемости.** Только синхронный CLI-конвейер; `ContractMeta` — контракт без пайплайна | Нельзя использовать как сервис; договоры и мультидокументные сценарии не поддержаны | Phase 3: FastAPI + PostgreSQL/Alembic + Docker Compose; договоры — отдельный этап |

> **Как корректно использовать цифры.** **99.2%** — Golden Set v3 (47 processed, 799 проверок). **97.6%** — v4 smoke (5 PDF, 85 проверок). **83.3%** — доля текстовых OOD PDF, доведённых до `processed` (10/12). **91%** — покрытие кода. Эти метрики не взаимозаменяемы; для внешней презентации указывайте набор и версию рядом с числом.

### Приоритеты

- **P0 · Целостность метрик.** Полный прогон v4 на 50 PDF, расширение evals на `quantity`/`unit_price`, фиксация baseline и автоматический гейт по порогам в CI.
- **P1 · Надёжность извлечения.** Нормализация денежных форматов, chunked/two-pass для длинных таблиц, OCR fallback для сканов и живой бенчмарк облачного провайдера.
- **P2 · Продуктизация.** Phase 3: Async FastAPI, PostgreSQL/Alembic, идемпотентность по SHA-256, Docker Compose, контрактные тесты API, наблюдаемость и безопасность.

---

## 12. Роадмап

Phase 0–2 реализованы и измерены; Phase 3 — следующий инженерный рубеж. Всё, что отмечено как Next и Planned, не входит в текущий срез и не подтверждено кодом.

![Роадмап проекта: Phase 0–2 выполнены, Phase 3 и Phase 3+ запланированы](assets/roadmap.svg)

| Phase | Статус | Содержание |
| --- | --- | --- |
| Phase 0 · Фундамент | Done | `uv` + Python 3.12, Ruff, структура пакета `src/`, Settings на `pydantic-settings`, GitHub Actions CI |
| Phase 1 · Ядро и комплаенс | Done | Invoice / Party / LineItem, `pypdf` парсинг, SHA-256, сканы, PII-маскирование и unmask, Guardrails EN/RU, БИН mod-11, IBAN mod-97, Golden Set 50 PDF `seed=42` |
| Phase 2 · LLM-экстракция и evals | Done (current) | Dual-provider LLM extractor, `InvoicePipeline` end-to-end, 50-PDF бенчмарк 99.2%, OOD 14 PDF: 25% → 83.3%, 27 тестов, coverage 91%, отчёты в `reports/*.json` |
| Phase 3 · Сервис и хранение | Next | FastAPI: `POST /documents`, `GET /documents/{id}`, `GET /documents/{id}/report`; PostgreSQL async + Alembic; идемпотентность по SHA-256; Docker Compose |
| Phase 3+ · Production hardening | Planned | OCR fallback для сканов, chunked / two-pass извлечение, оценка line-item полей, контрактные тесты API, живой бенчмарк cloud-провайдера |

### Phase 3 · критерии готовности

- Async FastAPI: `POST /documents`, `GET /documents/{id}`, `GET /documents/{id}/report`.
- PostgreSQL (SQLAlchemy 2.0 async) + Alembic-миграции.
- Идемпотентность по SHA-256: повторная загрузка возвращает существующий результат.
- Docker Compose для API + БД; контрактные тесты API в CI.

### Phase 3+ · после сервиса

- OCR fallback для сканов: `rapidocr-onnxruntime` + `pypdfium2`.
- Chunked / two-pass извлечение длинных таблиц (сценарий `kz_03`).
- Расширение field-level evals на `quantity` и `unit_price`.
- Живой бенчмарк cloud-провайдера и конфигурируемые тарифы.

### Перед Phase 3 · три шага

1. Прогнать полный Golden Set 50 PDF на v4 и зафиксировать отчёт.
2. Нормализовать денежные форматы и расширить evals на строки.
3. Встроить `check_thresholds()` в CI/регрессию и заморозить OOD v4 как baseline.

---

## 13. Запуск и воспроизводимость

Всё необходимое для локального запуска и проверки отчёта — в репозитории. Golden Set генерируется детерминированно; данные и JSON-отчёты не коммитятся.

### Быстрый старт и проверки

```bash
# 1. Окружение и качество кода
uv sync --dev
uv run ruff check .
uv run pytest --cov=invoice_intelligence --cov-report=term-missing

# 2. Детерминированный Golden Set (50 PDF, seed=42)
uv run python -m invoice_intelligence.dataset --count 50 --output data/golden_set --seed 42

# 3. Локальные evals через Ollama
ollama pull qwen2.5:3b
uv run python -m invoice_intelligence.evals --provider local --model qwen2.5:3b --limit 5 --output reports/eval_qwen3b_smoke.json
uv run python -m invoice_intelligence.evals --provider local --model qwen2.5:3b --limit 50 --output reports/eval_qwen3b_full.json

# 4. OOD-стресс-тест (14 реальных PDF)
uv run python -m invoice_intelligence.eval_ood --dataset data/real_samples --model qwen2.5:3b --output reports/eval_ood_v4.json
```

### Переменные окружения · `.env.example`

| Переменная | Значение по умолчанию |
| --- | --- |
| `APP_ENV` | `development` |
| `LLM_PROVIDER` | `local` · `openai` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` |
| `OLLAMA_MODEL` | `qwen2.5:3b` (7b при ≥ 6 GB VRAM) |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` |
| `OPENAI_API_KEY` | пусто; обязателен для `openai` |
| `OPENAI_MODEL` | `gpt-4o-mini` |
| `API_TIMEOUT` | `60` с (5…300); в OOD — 180 с |
| `PII_MASKING_ENABLED` | `true`; действует только для cloud |
| `GUARDRAILS_ENABLED` | `true` |

### Структура репозитория

```text
src/invoice_intelligence/  — 12 модулей
tests/                     — 27 тестов в 5 файлах
reports/                   — JSON-отчёты прогонов (gitignored)
data/golden_set/           — синтетический набор (gitignored)
data/real_samples/         — реальные OOD PDF (gitignored)
docs/                      — PDF, Markdown, ассеты и исходники вёрстки
```

### Воспроизводимость отчёта

- Иллюстрации: `python docs/report-src/build_assets.py`, затем `python docs/report-src/render_assets.py`.
- PDF: `python docs/report-src/render_report.py` (headless Chrome → pypdf + reportlab: футер, нумерация, закладки, метаданные).
- Для генерации Golden Set нужен шрифт с кириллицей (Arial / DejaVu / Liberation); для облачного контура — `OPENAI_API_KEY`.
- `reports/` в `.gitignore` — при выгрузке в GitHub/Confluence приложите JSON-отчёты отдельно.
- Подробные инструкции по пересборке и публикации: [`docs/README.md`](README.md).

---

## Приложение A. Глоссарий и артефакты

Термины, источники фактов и состав поставки. Все числа и утверждения отчёта сверены с кодом, тестами и JSON-отчётами на коммите `b8e8d44`.

### Глоссарий

- **БИН / ИИН** — 12-значный идентификатор, проверяется алгоритмом mod-11 с двумя наборами весов.
- **IBAN / ИИК** — 20-значный казахстанский банковский счёт; проверка ISO 13616 mod-97.
- **Кбе** — код бенефициара (обычно 17/19) в платёжных документах; не является частью IBAN.
- **ЭСФ / Р-1** — формы казахстанских счетов-фактур; встречаются в Golden Set и OOD.
- **VAT modes** — `standard_12`, `included_12`, `included_16`, `zero_0`, `exempt`, `other_tax`.
- **Golden Set** — 50 синтетических PDF с JSON ground truth, детерминированно генерируются по `seed=42`.
- **OOD** — out-of-distribution: 14 реальных PDF вне синтетического набора (KZ, scans, international).
- **Field accuracy** — доля совпавших отслеживаемых полей; деньги сравниваются с допуском 0.01.
- **Validation exact match** — множество кодов расхождений совпало с ожидаемым.
- **Quarantined** — документ заблокирован guardrail до вызова LLM.
- **Guardrail** — regex-сканер prompt-injection и zero-width Unicode с санитайзером.
- **PII** — чувствительные идентификаторы; маскируются только в облачном контуре.
- **Strict JSON Schema** — все поля обязательны, `additionalProperties: false`, defaults удалены.
- **Decimal** — точная десятичная арифметика; во всех денежных полях вместо float.
- **Coverage** — доля исполненных statements в pytest-cov; метрика кода, а не качества извлечения.

### Артефакты

| Артефакт | Назначение |
| --- | --- |
| [`docs/PROJECT_REPORT_RU.pdf`](PROJECT_REPORT_RU.pdf) | PDF-отчёт, 16 страниц A4 landscape, с закладками и метаданными |
| [`docs/PROJECT_REPORT_RU.md`](PROJECT_REPORT_RU.md) | Этот Markdown-документ для GitHub и Confluence |
| [`docs/assets/`](assets/) | 8 иллюстраций: векторные SVG-исходники и PNG @2x |
| [`docs/report-src/`](report-src/) | `report.html`, `report.css`, `render_report.py`, `build_assets.py`, `render_assets.py` |
| [`README.md`](../README.md) | Краткое описание проекта, метрики и quickstart |
| `src/invoice_intelligence/` | 12 модулей реализации |
| `tests/` | 27 тестов в 5 файлах |
| `reports/*.json` | JSON-отчёты прогонов; локальные, в `.gitignore` |

### Источники фактов

`README.md`; `pipeline.py`, `extractor.py`, `validator.py`, `evals.py`, `eval_ood.py`; `reports/eval_qwen3b_v3_full50.json`, `eval_qwen3b_v4_smoke.json`, `eval_ood_v4.json` и предыдущие итерации; вывод `pytest --cov` и `ruff check .` на коммите `b8e8d44`.

### Об иллюстрациях

Все диаграммы и графики построены программно в `build_assets.py` из данных репозитория. Обложка — авторская векторная SVG-композиция; AI-генератор изображений не использовался.
