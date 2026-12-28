# Документация проекта

Презентационный технический обзор **Automated Invoice & Contract Intelligence Engine** (`v1.0.1-hygiene-core`, Phases 0–7) на русском языке: PDF, Markdown-версия для GitHub/Confluence и исходники вёрстки.

## Состав

| Путь | Что это |
| --- | --- |
| `PROJECT_REPORT_RU.pdf` | Основной отчёт: 16 страниц A4 landscape, обложка, оглавление, 13 разделов и приложение; футер, номера страниц, 14 PDF-закладок и метаданные |
| `PROJECT_REPORT_RU.md` | Та же фактура в Markdown для GitHub и импорта в Confluence; картинки подключены относительно `docs/` |
| `model_benchmark.md` / `.csv` | Бенчмарк 5 локальных LLM на 4 GiB VRAM (победитель: `qwen3:4b-instruct-2507-q4_K_M`, Apache 2.0) |
| `rag_benchmark.md` | Бенчмарк Phase 7 `pgvector` Hybrid RAG на 3 реальных двуязычных RU+KK договорах (52 стр., `12/12` Recall@5) |
| `assets/*.svg` | 8 векторных иллюстраций, сгенерированных кодом из данных репозитория |
| `assets/*.png` | Растеризованные версии @2x, используются в PDF и Markdown |
| `report-src/report.html` | HTML-исходник 16 страниц, использует классы из `report.css` |
| `report-src/report.css` | Стили A4 landscape: обложка, оглавление, паспорт, KPI, карточки, таблицы, код, слои комплаенса |
| `report-src/build_assets.py` | Генератор SVG-ассетов (архитектура, приватность, роадмап, 3 графика, дашборд качества, обложка) |
| `report-src/render_assets.py` | SVG → PNG @2x через headless Chrome |
| `report-src/render_report.py` | Сборка PDF: Chrome → определение страниц разделов → обновление оглавления → повторный рендер → футер/номера/закладки/метаданные (`pypdf` + `reportlab`) |

## Быстрый просмотр

- PDF: открыть `docs/PROJECT_REPORT_RU.pdf` в любом просмотрщике (закладки — в панели навигации).
- Markdown: открыть `docs/PROJECT_REPORT_RU.md` на GitHub или в редакторе с поддержкой относительных путей к `assets/`.

## Пересборка

### Требования

- Python-окружение проекта: `uv sync --dev` (в зависимостях уже есть `pypdf` и `reportlab`).
- Установленный Chrome или Edge (скрипты ищут его в стандартных путях Windows/Linux/macOS; при необходимости дополните `CHROME_CANDIDATES` в `render_assets.py` / `render_report.py`).
- Шрифт с кириллицей для футера PDF: Arial (Windows), DejaVu Sans или Liberation Sans (Linux). Список путей — в `FONT_CANDIDATES` в `render_report.py`.
- Для визуальной проверки страниц (опционально): `pymupdf` в `.venv` (`uv pip install pymupdf`). В `pyproject.toml` и `uv.lock` он намеренно не добавлялся — это QA-инструмент, а не зависимость проекта.

### Команды

```powershell
# 1. Пересобрать SVG-иллюстрации из данных
uv run python docs/report-src/build_assets.py

# 2. Растеризовать SVG → PNG @2x
uv run python docs/report-src/render_assets.py

# 3. Собрать итоговый PDF (двухпроходное оглавление + футер + закладки)
uv run python docs/report-src/render_report.py
```

В PowerShell для корректного вывода кириллицы перед запуском можно задать:

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
```

### Как устроена сборка PDF

1. `render_report.py` рендерит `report.html` в headless Chrome (`--headless=new --no-pdf-header-footer`).
2. По извлечённому тексту PDF находит страницы 14 разделов (начиная с 3-й, чтобы не ловить оглавление) и подставляет номера в `data-toc="s01"…"s13"`, `sA`.
3. Если номера изменились, страница перерисовывается; при сдвиге вёрстки выполняется ещё один контрольный проход.
4. `pypdf` + `reportlab` накладывают футер и нумерацию «стр. N из 16» на все страницы кроме обложки, добавляют 14 закладок и метаданные (`Title`, `Author`, `Subject`, `Keywords`).

Скрипт печатает карту разделов, например:

```text
Section pages: s01=3, s02=4, s03=5, ..., sA=16
Wrote docs\PROJECT_REPORT_RU.pdf (..., 16 pages)
```

### Визуальная проверка (QA)

После сборки стоит отрендерить страницы в PNG и просмотреть все 16:

```powershell
uv run python -c "import pymupdf, pathlib; out=pathlib.Path(r'C:\TEMP\opencode\report-qa'); out.mkdir(parents=True, exist_ok=True); doc=pymupdf.open('docs/PROJECT_REPORT_RU.pdf'); [p.get_pixmap(dpi=120).save(out / f'page-{i+1:02d}.png') for i,p in enumerate(doc)]; print(doc.page_count, len(doc.get_toc()))"
```

Чек-лист:

- 16 страниц, все A4 landscape;
- номера в оглавлении совпадают с фактическими страницами разделов;
- нет обрезанных заголовков, подписей на графиках и выходящих за карточку строк;
- шрифты и кириллица читаемы, таблицы не разорваны между страницами;
- 14 закладок в PDF и заполненные метаданные.

## Где менять цифры

Отчёт охватывает срез **`v1.0.1-hygiene-core`** (`69afc26`, Phases 0–7) и намеренно разделяет наборы метрик: Golden Set v3 (50 PDF), 5-модельный бенчмарк локальных LLM (4 GiB VRAM), реальные OOD S1/S2, слепые lockbox-выборки Blind S3 / Blind S4 и Phase 7 Hybrid RAG (52 стр., RU+KK). При обновлении данных синхронизируйте:

- `report-src/build_assets.py` — числа внутри SVG (архитектура, приватность, роадмап, графики, дашборд);
- `report-src/report.html` — текст страниц, таблицы, KPI;
- `report-src/render_report.py` — названия разделов, футер и метаданные PDF;
- `PROJECT_REPORT_RU.md` — Markdown-версию;
- корневой `README.md` — краткие метрики и ссылки.

Источники фактов: `reports/*.json`, `docs/model_benchmark.md`, `docs/rag_benchmark.md`, вывод `pytest --cov` и `ruff check .`. Каталоги `reports/` и `data/` в `.gitignore`, поэтому отчёты и наборы нужно прикладывать к публикации отдельно.

## Публикация в GitHub

`docs/` не игнорируется git — папку можно коммитить целиком (PDF ~6.2 МБ, ассеты и исходники). Коммит и push выполняются только по вашему явному решению.

1. Проверить, что не попадают лишние файлы:

   ```powershell
   git status --short
   ```

   Ожидаемо: `README.md` (изменён) и `docs/` (новые файлы). `reports/` и `data/` в список не попадают.

2. Добавить документацию и закоммитить:

   ```powershell
   git add README.md docs
   git commit -m "docs: add Russian project report (PDF + Markdown), diagrams and build sources"
   git push
   ```

3. Ссылки в корневом `README.md` уже ведут на `docs/PROJECT_REPORT_RU.pdf` и `docs/PROJECT_REPORT_RU.md`.

4. Если нужны доказательства метрик (JSON-отчёты) в репозитории: `reports/` игнорируется, поэтому скопируйте нужные JSON в отдельную папку (например, `docs/evidence/`) или приложите их к GitHub Release. Не удаляйте `reports/` из `.gitignore` без необходимости — там могут быть локальные прогоны.

## Публикация в Confluence

### Вариант 1. Прикрепить PDF (рекомендуется для презентации)

1. В нужной странице Confluence: **Attach files** → `docs/PROJECT_REPORT_RU.pdf`.
2. Вставьте макрос **PDF** (или ссылку на вложение) — документ откроется с закладками и метаданными.

### Вариант 2. Импортировать Markdown как страницу с редактируемым содержимым

Confluence не импортирует `.md` напрямую без плагина, поэтому надёжный путь — конвертация в `.docx` и импорт Word:

```powershell
# нужен установленный pandoc: winget install JohnMacFarlane.Pandoc
pandoc docs/PROJECT_REPORT_RU.md -o C:\TEMP\opencode\PROJECT_REPORT_RU.docx --resource-path=docs
```

Затем в Confluence: **… → Import → Word** (или создать страницу из Word-файла). Картинки и таблицы переносятся; якорные ссылки оглавления и подсветка кода могут потребовать ручной правки.

Альтернативы:

- приложения **Markdown** / **Markdown Importer** в Confluence Marketplace — вставить содержимое `PROJECT_REPORT_RU.md` и приложить `docs/assets/*.png`;
- вставить Markdown в редактор страницы (панель вставки поддерживает Markdown) и вручную загрузить изображения;
- прикрепить PDF и вставить его как основной артефакт, а Markdown использовать как источник текста.

### Замечания по переносу

- В Markdown изображения указаны как `assets/<имя>.png` / `.svg` — при ручной загрузке в Confluence приложите файлы из `docs/assets/` и замените ссылки на вложения.
- Формулы/код в тройных обратных кавычках переносятся как код-блоки; при импорте Word проверьте переносы длинных строк в таблицах.
- Обложка в PDF — авторская векторная SVG-композиция (`assets/cover-visual.svg`), AI-генератор изображений не использовался.
