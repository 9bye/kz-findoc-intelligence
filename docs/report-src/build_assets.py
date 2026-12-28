# ruff: noqa: E501
"""Generate SVG (and, via Chrome, PNG) illustrations for the project report.

All numbers come from the repository's JSON eval reports and the pytest run
recorded in docs/report-src/metrics.json. Re-run this script after updating data.
"""

from __future__ import annotations

import html
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

FONT = "'Segoe UI', 'Arial', sans-serif"
MONO = "'Cascadia Mono', 'Consolas', 'Courier New', monospace"

INK = "#0B1220"
TEXT = "#1E293B"
MUTED = "#5B6B82"
FAINT = "#8A98AC"
LINE = "#DCE4EE"
PANEL = "#FFFFFF"
PAGE_BG = "#F5F8FC"

TEAL = "#0F9D8A"
TEAL_DARK = "#0A7B6D"
TEAL_SOFT = "#E6F7F4"
BLUE = "#2563EB"
BLUE_SOFT = "#EAF1FF"
AMBER = "#D97706"
AMBER_SOFT = "#FFF4E0"
RED = "#DC2626"
RED_SOFT = "#FEECEC"
VIOLET = "#7C3AED"
VIOLET_SOFT = "#F1EBFF"
INDIGO = "#4F46E5"
INDIGO_SOFT = "#ECEBFF"
SLATE = "#64748B"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def svg_doc(width: int, height: int, body: str, defs: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">'
        f"<defs>{defs}</defs>{body}</svg>"
    )


def text(
    x: float,
    y: float,
    content: str,
    size: float = 20,
    fill: str = TEXT,
    weight: int = 400,
    anchor: str = "start",
    family: str = FONT,
    opacity: float | None = None,
    letter_spacing: float | None = None,
) -> str:
    attrs = [
        f'x="{x}"',
        f'y="{y}"',
        f'font-size="{size}"',
        f'fill="{fill}"',
        f'font-weight="{weight}"',
        f'font-family="{family}"',
    ]
    if anchor != "start":
        attrs.append(f'text-anchor="{anchor}"')
    if opacity is not None:
        attrs.append(f'opacity="{opacity}"')
    if letter_spacing is not None:
        attrs.append(f'letter-spacing="{letter_spacing}"')
    return f"<text {' '.join(attrs)}>{esc(content)}</text>"


def rect(
    x: float,
    y: float,
    w: float,
    h: float,
    fill: str = PANEL,
    stroke: str | None = None,
    rx: float = 16,
    sw: float = 1.5,
    opacity: float | None = None,
    dash: str | None = None,
    extra: str = "",
) -> str:
    attrs = [f'x="{x}"', f'y="{y}"', f'width="{w}"', f'height="{h}"', f'rx="{rx}"', f'fill="{fill}"']
    if stroke:
        attrs += [f'stroke="{stroke}"', f'stroke-width="{sw}"']
    if opacity is not None:
        attrs.append(f'opacity="{opacity}"')
    if dash:
        attrs.append(f'stroke-dasharray="{dash}"')
    if extra:
        attrs.append(extra)
    return f"<rect {' '.join(attrs)}/>"


def line(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    stroke: str = LINE,
    sw: float = 1.5,
    dash: str | None = None,
    opacity: float | None = None,
) -> str:
    attrs = [f'x1="{x1}"', f'y1="{y1}"', f'x2="{x2}"', f'y2="{y2}"', f'stroke="{stroke}"', f'stroke-width="{sw}"']
    if dash:
        attrs.append(f'stroke-dasharray="{dash}"')
    if opacity is not None:
        attrs.append(f'opacity="{opacity}"')
    return f"<line {' '.join(attrs)}/>"


def arrow_head(x: float, y: float, direction: str = "right", color: str = FAINT, size: float = 9) -> str:
    if direction == "right":
        pts = f"{x},{y} {x-size*1.7},{y-size} {x-size*1.7},{y+size}"
    elif direction == "down":
        pts = f"{x},{y} {x-size},{y-size*1.7} {x+size},{y-size*1.7}"
    elif direction == "left":
        pts = f"{x},{y} {x+size*1.7},{y-size} {x+size*1.7},{y+size}"
    else:
        pts = f"{x},{y} {x-size},{y+size*1.7} {x+size},{y+size*1.7}"
    return f'<polygon points="{pts}" fill="{color}"/>'


def pill(
    x: float,
    y: float,
    w: float,
    label: str,
    fill: str,
    fg: str,
    size: float = 16,
    h: float = 34,
    weight: int = 600,
    stroke: str | None = None,
) -> str:
    return (
        rect(x, y, w, h, fill=fill, stroke=stroke, rx=h / 2, sw=1.2)
        + text(x + w / 2, y + h / 2 + size * 0.36, label, size=size, fill=fg, weight=weight, anchor="middle")
    )


def save(name: str, content: str) -> None:
    (ASSETS / name).write_text(content, encoding="utf-8")
    print(f"wrote {name} ({len(content):,} bytes)")


# ---------------------------------------------------------------------------
# 1. Architecture / pipeline
# ---------------------------------------------------------------------------


def build_architecture() -> None:
    W, H = 1600, 950
    body: list[str] = []
    body.append(rect(0, 0, W, H, fill=PAGE_BG, rx=0))

    body.append(text(50, 56, "Сквозной конвейер обработки документа", size=36, fill=INK, weight=700))
    body.append(
        text(
            50,
            88,
            "10-этапная архитектура v1.0.1: parse/OCR → route → window → guard → PII → LLM → reconcile → validate → DB → Hybrid RAG",
            size=17.5,
            fill=MUTED,
        )
    )
    body.append(pill(1224, 34, 326, "v1.0.1 · Phases 0–7", TEAL_SOFT, TEAL_DARK, size=17, h=38, stroke="#BFE8E1"))

    row1 = [
        ("01", "Парсинг и OCR", "pypdf + DirectML GPU OCR", BLUE, BLUE_SOFT,
         ["Текст по страницам + SHA-256", "Детектор битого OCR-слоя", "90°/270° поворот + 2 колонки", "Page-1 ROI Re-OCR (300 DPI)"], "ParsedDocument"),
        ("02", "Router", "title-first классификатор", INDIGO, INDIGO_SOFT,
         ["invoice | contract | act", "Заголовки стр. 1–2 (RU/KK/EN)", "Blind S4: 52.4% → 81.0%", "Выбор целевой схемы"], "document_type"),
        ("03", "Windowing", "динамический бюджет", BLUE, BLUE_SOFT,
         ["Отбор сигнальных страниц", "Связано с num_ctx = 6144", "0.62 tok/char (кириллица)", "0 переполнений ptok=4098"], "page_window"),
        ("04", "Guardrail", "EN/RU/KK prompt-injection", AMBER, AMBER_SOFT,
         ["Regex + ChatML-токены", "Очистка zero-width Unicode", "Угроза → quarantined", "0 вызовов LLM при атаке"], "GuardrailResult"),
        ("05", "PII Mask", "cloud и RAG-индекс", VIOLET, VIOLET_SOFT,
         ["KZ IBAN, BIN/IIN, тел., e-mail", "Обратимая подстановка", "Маскируется перед облаком", "Маскируется перед bge-m3"], "masked_text"),
    ]
    row2 = [
        ("06", "LLM Extract", "Qwen3-4B / OpenAI-compat", TEAL, TEAL_SOFT,
         ["Apache 2.0, 100% GPU (4 GB)", "Invoice | nullable Contract", "Нормализация пустых бланков", "Retry + учёт токенов"], "ExtractionResult"),
        ("07", "Reconciler", "детерминированная сверка", INDIGO, INDIGO_SOFT,
         ["Unit-price vs total (no halluc.)", "НДС RU/KZ/EN + BIN/IBAN", "Исключение дат доверенностей", "Кросс-страничные приложения"], "reconciled"),
        ("08", "Validate & Gate", "комплаенс и Evidence", TEAL_DARK, TEAL_SOFT,
         ["Decimal-арифметика (0.05)", "БИН mod-11, IBAN mod-97", "PII-safe FieldEvidence", "auto_accepted (0% doc_FAR)"], "review_status"),
        ("09", "Persist & HITL", "PostgreSQL 16 + Alembic 0005", BLUE, BLUE_SOFT,
         ["ON CONFLICT SHA-256", "Неизменяемые extraction_runs", "PATCH /review + аудит-лог", "Streamlit UI + bbox viewer"], "DocumentRecord"),
        ("10", "Hybrid RAG Q&A", "pgvector + bge-m3 + RRF", VIOLET, VIOLET_SOFT,
         ["Чанки 1000/180 с маской PII", "bge-m3 (keep_alive=0, 0 утечки)", "BM25 + Cosine RRF (12/12)", "Refusal Gate (4/4 отказ)"], "POST /qa"),
    ]

    x0, card_w, gap, card_h = 50, 276, 30, 240
    for row_idx, (steps, top) in enumerate(((row1, 128), (row2, 412))):
        for i, (num, title, sub, color, soft, bullets, artifact) in enumerate(steps):
            x = x0 + i * (card_w + gap)
            body.append(rect(x, top + 4, card_w, card_h, fill="#DCE6F2", rx=18, opacity=0.5))
            body.append(rect(x, top, card_w, card_h, fill=PANEL, stroke=LINE, rx=18, sw=1.4))
            body.append(f'<circle cx="{x + 34}" cy="{top + 36}" r="19" fill="{soft}"/>')
            body.append(text(x + 34, top + 42, num, size=17, fill=color, weight=700, anchor="middle"))
            body.append(text(x + 62, top + 42, title, size=20.5, fill=INK, weight=700))
            body.append(text(x + 16, top + 71, sub, size=14.2, fill=MUTED))
            body.append(line(x + 16, top + 85, x + card_w - 16, top + 85, stroke="#E8EDF4", sw=1.1))
            for j, item in enumerate(bullets):
                yy = top + 111 + j * 23
                body.append(f'<circle cx="{x + 22}" cy="{yy - 4.5}" r="2.8" fill="{color}"/>')
                body.append(text(x + 33, yy, item, size=14.8, fill=TEXT))
            body.append(rect(x + 14, top + 198, card_w - 28, 28, fill=soft, rx=8))
            body.append(text(x + card_w / 2, top + 217, artifact, size=13.5, fill=color, weight=700, anchor="middle", family=MONO))
            if i < len(steps) - 1:
                ax = x + card_w + 3
                ay = top + card_h / 2
                body.append(line(ax, ay, ax + gap - 9, ay, stroke="#94A3B8", sw=2.2))
                body.append(arrow_head(ax + gap - 2, ay, color="#94A3B8", size=7))
        if row_idx == 0:
            # connector from step 05 down to step 06
            sx = x0 + 4 * (card_w + gap) + card_w / 2
            ex = x0 + card_w / 2
            midy = 390
            body.append(f'<path d="M {sx} 368 L {sx} {midy} L {ex} {midy} L {ex} 404" fill="none" stroke="#94A3B8" stroke-width="2.2"/>')
            body.append(arrow_head(ex, 412, direction="down", color="#94A3B8", size=7))

    # Outcome strip
    outcomes = [
        ("processed", "Извлечено и провалидировано", "auto_accepted | needs_review | rejected", TEAL, "#B9E5DD"),
        ("quarantined", "Изолировано до LLM", "prompt-injection / zero-width", AMBER, "#F5D7A6"),
        ("scanned_needs_ocr", "Скан при выкл. OCR", "0 вызовов LLM, безопасный retry", BLUE, "#C9D9FB"),
        ("failed", "Сбой после retry", "атомарный откат, санитизация", RED, "#F3BDBD"),
    ]
    oy, ow, oh, ogap = 682, 357, 88, 24
    for i, (name, l1, l2, color, border) in enumerate(outcomes):
        ox = 50 + i * (ow + ogap)
        body.append(rect(ox, oy, ow, oh, fill="#FFFFFF", stroke=border, rx=14, sw=1.3))
        body.append(rect(ox, oy, 6, oh, fill=color, rx=3))
        body.append(text(ox + 20, oy + 29, name, size=17, fill=color, weight=700, family=MONO))
        body.append(text(ox + 20, oy + 53, l1, size=15, fill=TEXT, weight=600))
        body.append(text(ox + 20, oy + 74, l2, size=13.5, fill=MUTED))

    # Bottom summary bar
    body.append(rect(50, 796, 1500, 96, fill=PANEL, stroke=LINE, rx=18, sw=1.4))
    strip = [
        ("API & Storage", "FastAPI v1.0.0 · pgvector HNSW · Alembic 0005"),
        ("Local 4 GB GPU", "qwen3:4b (6144) · bge-m3 · DirectML OCR"),
        ("Evals & Lockbox", "Golden 50 · 5 LLM · S1–S4 · RAG 52p"),
        ("CI & Quality", "GitHub Actions · Py 3.12 · uv · Ruff clean"),
    ]
    sw, sg = 344, 28
    for i, (title, desc) in enumerate(strip):
        sx = 76 + i * (sw + sg)
        body.append(text(sx, 834, title, size=17, fill=INK, weight=700))
        body.append(text(sx, 862, desc, size=13, fill=MUTED))

    body.append(
        text(
            50,
            924,
            "Источник: src/invoice_intelligence/ (pipeline.py, ocr.py, router.py, windowing.py, reconciler.py, rag/, api/, db/, ui/)  ·  v1.0.1-hygiene-core (69afc26)",
            size=14,
            fill=FAINT,
        )
    )
    save("architecture.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 2. Privacy routing: local vs cloud
# ---------------------------------------------------------------------------


def build_privacy_routing() -> None:
    W, H = 1600, 770
    body: list[str] = [rect(0, 0, W, H, fill=PAGE_BG, rx=0)]
    body.append(text(50, 54, "Два контура обработки данных", size=36, fill=INK, weight=700))
    body.append(
        text(
            50,
            86,
            "Маскирование PII включается для cloud-провайдера и перед индексацией RAG-чанков; локальный контур работает на 4 GB VRAM",
            size=17.5,
            fill=MUTED,
        )
    )

    panels = [
        {
            "x": 40,
            "accent": TEAL,
            "soft": TEAL_SOFT,
            "border": "#B9E5DD",
            "kicker": "ЛОКАЛЬНЫЙ КОНТУР",
            "title": "Приватность по умолчанию",
            "chip": "llm_provider = local",
            "subtitle": "Qwen3-4B (Apache 2.0)  ·  bge-m3  ·  DirectML GPU OCR",
            "steps": [
                ("PDF / скан / битый OCR", "SHA-256 до OCR; subprocess DirectML OCR (0 MiB утечки)"),
                ("Router + Window + Guardrail", "RU/KK/EN классификация; инъекции → quarantined до LLM"),
                ("Qwen3-4B @ num_ctx=6144", "100% GPU (~3.1 GB VRAM), данные не покидают машину"),
                ("Reconciler + Validator + Gate", "БИН/IBAN/НДС (0.05), PII-safe Evidence и review_status"),
                ("pgvector Hybrid RAG (bge-m3)", "PII маскируется до эмбеддингов; keep_alive=0 (0 MiB утечки)"),
            ],
            "footer_title": "Данные не покидают периметр  ·  $0 за документ",
            "footer_text": "100% локальное исполнение на GTX 1650 Ti (4 GB VRAM): без внешних API",
        },
        {
            "x": 812,
            "accent": BLUE,
            "soft": BLUE_SOFT,
            "border": "#C9D9FB",
            "kicker": "ОБЛАЧНЫЙ КОНТУР",
            "title": "PII не уходит в облако",
            "chip": "llm_provider = openai",
            "subtitle": "OpenAI-compatible API  ·  gpt-4o-mini / cloud embeddings",
            "steps": [
                ("PDF / скан / битый OCR", "исходный файл; SHA-256 считается до дорогого OCR"),
                ("Router + Window + Guardrail", "небезопасный документ → quarantined, LLM не вызывается"),
                ("PII Mask", "KZ IBAN, BIN/IIN, тел., e-mail → [KZ_BIN_IIN_1] и др."),
                ("OpenAI-compatible API", "в облако уходят только плейсхолдеры; модель возвращает их"),
                ("unmask → Validate → RAG", "реквизиты восстанавливаются локально; чанки остаются в маске"),
            ],
            "footer_title": "Чувствительные идентификаторы не уходят в облако",
            "footer_text": "Оценка стоимости по токенам (gpt-4o-mini: $0.15 / $0.60 за 1M input / output)",
        },
    ]

    for panel in panels:
        px, pw, py, ph = panel["x"], 748, 120, 592
        body.append(rect(px, py + 5, pw, ph, fill="#DCE6F2", rx=22, opacity=0.5))
        body.append(rect(px, py, pw, ph, fill=PANEL, stroke=LINE, rx=22, sw=1.5))
        body.append(rect(px, py, pw, 10, fill=panel["accent"], rx=5))
        body.append(
            text(px + 30, py + 42, panel["kicker"], size=14.5, fill=panel["accent"], weight=700, letter_spacing=1.4)
        )
        body.append(text(px + 30, py + 78, panel["title"], size=27, fill=INK, weight=700))
        body.append(pill(px + pw - 264, py + 44, 234, panel["chip"], panel["soft"], panel["accent"], size=15, h=34))
        body.append(text(px + 30, py + 104, panel["subtitle"], size=16.5, fill=MUTED))
        body.append(line(px + 30, py + 120, px + pw - 30, py + 120, stroke="#E5EBF3", sw=1.2))

        sx, sw, sh = px + 30, pw - 60, 62
        for idx, (title, desc) in enumerate(panel["steps"]):
            sy = py + 136 + idx * (sh + 12)
            body.append(rect(sx, sy, sw, sh, fill="#F8FAFD", stroke="#E3EAF3", rx=13, sw=1.1))
            body.append(rect(sx, sy, 6, sh, fill=panel["accent"], rx=3))
            body.append(
                f'<circle cx="{sx + 33}" cy="{sy + 31}" r="15" fill="{panel["soft"]}"/>'
            )
            body.append(
                text(sx + 33, sy + 36, str(idx + 1), size=15, fill=panel["accent"], weight=700, anchor="middle")
            )
            body.append(text(sx + 60, sy + 26, title, size=18.5, fill=INK, weight=700))
            body.append(text(sx + 60, sy + 48, desc, size=15.3, fill=MUTED))
            if idx < len(panel["steps"]) - 1:
                body.append(
                    text(sx + 33, sy + sh + 11.5, "↓", size=15, fill=panel["accent"], weight=700, anchor="middle")
                )

        fy = py + ph - 88
        body.append(rect(px + 30, fy, pw - 60, 64, fill=panel["soft"], stroke=panel["border"], rx=14, sw=1.2))
        body.append(text(px + 50, fy + 26, panel["footer_title"], size=17, fill=panel["accent"], weight=700))
        body.append(text(px + 50, fy + 49, panel["footer_text"], size=14.8, fill=TEXT))

    body.append(
        text(
            50,
            742,
            "Источник: pipeline.py (маскирование при llm_provider == 'openai'), pii.py, extractor.py  ·  облачный контур проверен mock-тестами; живой бенчмарк не проводился",
            size=14.5,
            fill=FAINT,
        )
    )
    save("privacy-routing.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 3. Roadmap
# ---------------------------------------------------------------------------


def build_roadmap() -> None:
    W, H = 1600, 610
    body: list[str] = [rect(0, 0, W, H, fill=PAGE_BG, rx=0)]
    body.append(text(50, 54, "Роадмап проекта", size=36, fill=INK, weight=700))
    body.append(
        text(50, 86, "Phases 0–7 и v1.0.1 реализованы, измерены и опубликованы; опциональный бэклог — для масштабирования", size=17.5, fill=MUTED)
    )

    phases = [
        {"phase": "Phases 0–2", "status": "Done · v0.3", "title": "Ядро и Golden Set", "color": TEAL, "soft": TEAL_SOFT, "border": "#B9E5DD", "dash": None,
         "bullets": ["BIN/IBAN, НДС 12/16%, Pydantic", "PII + Guardrails EN/RU", "Dual-provider LLM extractor", "50-PDF Golden Set: 99.2%", "OOD S1 (14 PDF): 25%→83%"]},
        {"phase": "Phases 3–4", "status": "Done · v0.6", "title": "API, БД и OCR", "color": TEAL, "soft": TEAL_SOFT, "border": "#B9E5DD", "dash": None,
         "bullets": ["FastAPI + PG16 + Alembic", "ON CONFLICT + retry safety", "Docker Compose + CI", "Router + Windowing (0 overflow)", "RapidOCR PP-OCRv5 cyrillic"]},
        {"phase": "Phases 5–5.1", "status": "Done · v0.8", "title": "Anti-Overfit и GPU", "color": TEAL, "soft": TEAL_SOFT, "border": "#B9E5DD", "dash": None,
         "bullets": ["Чистка утечек + Reconciler", "Evidence + review_status", "Blind S3 lockbox (22 PDF)", "5 моделей → Qwen3-4B (Ap. 2)", "DirectML GPU OCR (2.25×)"]},
        {"phase": "Phase 6–7", "status": "Done · v1.0.1", "title": "HITL, RAG и Hygiene", "color": TEAL_DARK, "soft": "#DDF4F0", "border": TEAL, "dash": None,
         "bullets": ["Alembic 0004 + HITL UI", "Blind S4 lockbox (21 PDF)", "pgvector + bge-m3 RRF RAG", "Q&A: 12/12, 100% refusal", "v1.0.1: OCR/POA/null/0.05"]},
        {"phase": "Backlog", "status": "Optional", "title": "Масштабирование", "color": SLATE, "soft": "#EEF2F7", "border": "#C7D2E0", "dash": "6 7",
         "bullets": ["Live Docker PG16 HNSW тест", "Multi-doc PDF splitting", "Nullable Invoice (бланки)", "ARQ/Celery + Redis очередь", "Полировка Streamlit UI"]},
    ]

    col_w, col_gap, x_start = 288, 18, 50
    centers = [x_start + i * (col_w + col_gap) + col_w / 2 for i in range(len(phases))]
    line_y = 136
    body.append(line(x_start + 30, line_y, centers[-1], line_y, stroke="#C8D4E3", sw=4))
    body.append(line(x_start + 30, line_y, centers[3], line_y, stroke=TEAL, sw=4))

    for i, p in enumerate(phases):
        cx = centers[i]
        body.append(text(cx, 114, p["phase"], size=16.5, fill=p["color"] if i < 4 else MUTED, weight=700, anchor="middle"))
        if i <= 3:
            body.append(f'<circle cx="{cx}" cy="{line_y}" r="15" fill="{TEAL_SOFT}" stroke="{TEAL}" stroke-width="4"/>')
            body.append(f'<path d="M {cx-6} {line_y} l 4.5 4.5 l 8 -9" fill="none" stroke="{TEAL_DARK}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>')
        else:
            body.append(f'<circle cx="{cx}" cy="{line_y}" r="15" fill="#FFFFFF" stroke="#9FB0C5" stroke-width="4"/>')

        x = x_start + i * (col_w + col_gap)
        y, h = 166, 372
        body.append(rect(x, y + 5, col_w, h, fill="#DCE6F2", rx=18, opacity=0.45))
        body.append(rect(x, y, col_w, h, fill=PANEL, stroke=p["border"], rx=18, sw=2 if i == 3 else 1.4, dash=p["dash"]))
        body.append(rect(x, y, col_w, 8, fill=p["color"], rx=4, opacity=0.95))
        body.append(pill(x + 20, y + 24, 146, p["status"], p["soft"], p["color"], size=14.5, h=30))
        body.append(text(x + 20, y + 94, p["title"], size=22, fill=INK, weight=700))
        body.append(line(x + 20, y + 112, x + col_w - 20, y + 112, stroke="#E6ECF3", sw=1.2))
        for j, item in enumerate(p["bullets"]):
            yy = y + 148 + j * 38
            body.append(f'<circle cx="{x + 27}" cy="{yy - 5.5}" r="3.5" fill="{p["color"]}"/>')
            body.append(text(x + 40, yy, item, size=15.8, fill=TEXT if i < 4 else "#42526A"))

    body.append(
        text(
            50,
            588,
            "Done — реализовано, затегировано (v0.2.0 → v1.0.1-hygiene-core) и подтверждено тестами / отчётами; Optional — идеи развития после релиза.",
            size=14.2,
            fill=FAINT,
        )
    )
    save("roadmap.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 4. Smoke iterations chart
# ---------------------------------------------------------------------------


def bar_path(x: float, y_top: float, w: float, y_bottom: float, r: float = 10) -> str:
    """A bar with rounded top corners and square bottom corners."""
    r = min(r, w / 2, max(y_bottom - y_top, 0))
    return (
        f"M {x} {y_bottom} L {x} {y_top + r} Q {x} {y_top} {x + r} {y_top} "
        f"L {x + w - r} {y_top} Q {x + w} {y_top} {x + w} {y_top + r} L {x + w} {y_bottom} Z"
    )


def build_iterations_chart() -> None:
    W, H = 1200, 640
    body: list[str] = [rect(0, 0, W, H, fill="#F8FAFD", stroke=LINE, rx=24, sw=1.4)]
    body.append(text(48, 54, "Эволюция извлечения на smoke-наборе", size=30, fill=INK, weight=700))
    body.append(text(48, 84, "qwen2.5:3b  ·  5 PDF  ·  точность по 17 отслеживаемым полям", size=17, fill=MUTED))

    x_left, x_right, y_top, y_bottom = 92, 1140, 140, 482
    for tick in (0, 25, 50, 75, 100):
        y = y_bottom - (tick / 100) * (y_bottom - y_top)
        body.append(line(x_left, y, x_right, y, stroke="#E3EAF2", sw=1.3))
        body.append(text(x_left - 14, y + 6, f"{tick}%", size=15.5, fill=FAINT, anchor="end"))

    versions = [
        ("v1", "zero-shot", 84.7, "#94A3B8", "#64748B", "14.5 с"),
        ("v2", "RU label mapping", 87.1, "#3B82F6", "#2563EB", "13.1 с"),
        ("v3", "strict JSON Schema", 98.8, TEAL, TEAL_DARK, "18.0 с*"),
    ]
    centers = [268, 622, 976]
    bar_w = 178
    for (name, sub, value, color, dark, latency), cx in zip(versions, centers, strict=True):
        h = (value / 100) * (y_bottom - y_top)
        yt = y_bottom - h
        body.append(rect(cx - bar_w / 2, yt, bar_w, h, fill=color, rx=14, opacity=0.92 if name != "v3" else 1.0))
        body.append(text(cx, yt - 16, f"{value:.1f}%", size=28, fill=dark, weight=700, anchor="middle"))
        body.append(text(cx, y_bottom + 38, name, size=23, fill=INK, weight=700, anchor="middle"))
        body.append(text(cx, y_bottom + 62, sub, size=16.5, fill=MUTED, anchor="middle"))
        body.append(text(cx, y_bottom + 86, f"средняя латентность: {latency}", size=14.5, fill=FAINT, anchor="middle"))

    # +11.7 pp callout between v2 and v3
    ax1, ax2, ay = 722, 872, 178
    body.append(line(ax1, ay, ax2 - 10, ay, stroke=TEAL_DARK, sw=2.4))
    body.append(arrow_head(ax2, ay, color=TEAL_DARK, size=8))
    body.append(text((ax1 + ax2) / 2, ay - 14, "+11.7 п.п.", size=21, fill=TEAL_DARK, weight=700, anchor="middle"))

    body.append(
        text(
            48,
            614,
            "* v3 — 18.0 с включает холодную загрузку модели. Прирост дал строгий JSON Schema: все поля required, additionalProperties=false, без default.",
            size=14.5,
            fill=FAINT,
        )
    )
    save("chart_iterations.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 5. Golden set field accuracy
# ---------------------------------------------------------------------------


def build_field_accuracy_chart() -> None:
    W, H = 1200, 640
    body: list[str] = [rect(0, 0, W, H, fill="#F8FAFD", stroke=LINE, rx=24, sw=1.4)]
    body.append(text(48, 54, "Бенчмарк 5 локальных LLM (4 GiB VRAM)", size=30, fill=INK, weight=700))
    body.append(
        text(48, 84, "GTX 1650 Ti · 5 RU/KZ счетов (35 полей) · temperature=0 · 100% GPU · 0 <think> тегов", size=16.5, fill=MUTED)
    )

    models = [
        ("qwen3:4b (Q4_K_M) ★", "Apache 2.0 · 2.9 GB · ctx 4096", 94.3, "33/35", "20.0 s", TEAL),
        ("qwen2.5:3b (baseline)", "Non-Commercial · 2.1 GB · ctx 4096", 85.7, "30/35", "13.9 s", "#3B82F6"),
        ("qwen3:4b (Q5_K_M)*", "Apache 2.0 · 3.1 GB · ctx 2048", 74.3, "26/35", "14.8 s", "#6366F1"),
        ("gemma3:4b", "Gemma Terms · 2.8 GB · ctx 4096", 74.3, "26/35", "16.9 s", "#94A3B8"),
        ("phi4-mini", "MIT · 2.8 GB · ctx 4096", 68.6, "24/35", "13.8 s", "#CBD5E1"),
    ]
    bar_x, bar_w = 390, 640
    top_y, row_h, bar_h = 152, 82, 34
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        xx = bar_x + bar_w * frac
        body.append(line(xx, 130, xx, top_y + 4 * row_h + bar_h + 16, stroke="#E5ECF4", sw=1.2))
        body.append(text(xx, 122, f"{int(frac * 100)}%", size=14, fill=FAINT, anchor="middle"))

    for i, (name, meta, pct, score, lat, color) in enumerate(models):
        yy = top_y + i * row_h
        body.append(text(48, yy + 18, name, size=18.5, fill=INK if i == 0 else TEXT, weight=700 if i == 0 else 600))
        body.append(text(48, yy + 40, meta, size=13.5, fill=MUTED))
        body.append(rect(bar_x, yy + 4, bar_w, bar_h, fill="#E9EEF5", rx=9))
        body.append(rect(bar_x, yy + 4, bar_w * pct / 100, bar_h, fill=color, rx=9))
        body.append(text(bar_x + bar_w + 18, yy + 22, f"{pct:.1f}% ({score})", size=17.5, fill=TEAL_DARK if i == 0 else TEXT, weight=700))
        body.append(text(bar_x + bar_w + 18, yy + 42, f"avg {lat}", size=13.5, fill=MUTED))

    body.append(rect(48, 566, 1104, 48, fill=TEAL_SOFT, stroke="#B9E5DD", rx=12, sw=1.1))
    body.append(
        text(
            600,
            596,
            "* Q5_K_M: HTTP 400 на kz_06 (2484 tok > 2048). С LLAMA_ARG_FIT_TARGET=256 Q4_K_M держит 100% GPU до num_ctx=6144 (~3.1 GB).",
            size=14.8,
            fill=TEAL_DARK,
            weight=600,
            anchor="middle",
        )
    )
    save("chart_field_accuracy.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 6. OOD comparison
# ---------------------------------------------------------------------------


def build_ood_chart() -> None:
    W, H = 1320, 750
    body: list[str] = [rect(0, 0, W, H, fill="#F8FAFD", stroke=LINE, rx=24, sw=1.4)]
    body.append(text(48, 54, "Реальные данные: OOD S1/S2 и Blind S3/S4", size=30, fill=INK, weight=700))
    body.append(
        text(
            48,
            84,
            "Честная прогрессия от v3 (qwen2.5:3b, CPU OCR) до v0.9.0 (qwen3:4b, DirectML GPU OCR)",
            size=16.5,
            fill=MUTED,
        )
    )

    body.append(rect(930, 30, 14, 14, fill="#94A3B8", rx=4))
    body.append(text(952, 43, "Baseline", size=15.5, fill=TEXT, weight=600))
    body.append(rect(1058, 30, 14, 14, fill=TEAL, rx=4))
    body.append(text(1080, 43, "Upgrade", size=15.5, fill=TEXT, weight=600))

    x_left, x_right, y_top, y_bottom = 86, 916, 140, 548
    for tick in (0, 25, 50, 75, 100):
        y = y_bottom - (tick / 100) * (y_bottom - y_top)
        body.append(line(x_left, y, x_right, y, stroke="#E3EAF2", sw=1.3))
        body.append(text(x_left - 14, y + 6, f"{tick}%", size=15.5, fill=FAINT, anchor="end"))

    groups = [
        ("OOD S1", "processed (12)", 25.0, "3/12", 83.3, "10/12"),
        ("Dev S2", "DEM (20 scans)", 30.0, "6/20", 40.0, "8/20"),
        ("Blind S3", "DEM (22 PDF)", 22.7, "5/22", 31.8, "7/22"),
        ("Blind S4", "Router (21 PDF)", 52.4, "11/21", 81.0, "17/21"),
    ]
    centers = [194, 402, 610, 818]
    bar_w = 68
    for (name, sub, v0, n0, v1, n1), cx in zip(groups, centers, strict=True):
        for offset, value, count, color, dark in (
            (-bar_w - 6, v0, n0, "#94A3B8", "#475569"),
            (6, v1, n1, TEAL, TEAL_DARK),
        ):
            bx = cx + offset
            h = (value / 100) * (y_bottom - y_top)
            yt = y_bottom - h
            body.append(rect(bx, yt, bar_w, h, fill=color, rx=9, opacity=0.95))
            body.append(text(bx + bar_w / 2, yt - 24, f"{value:.1f}%", size=18.5, fill=dark, weight=700, anchor="middle"))
            body.append(text(bx + bar_w / 2, yt - 6, count, size=13, fill=MUTED, anchor="middle"))
        body.append(text(cx, y_bottom + 36, name, size=19, fill=INK, weight=700, anchor="middle"))
        body.append(text(cx, y_bottom + 59, sub, size=13.5, fill=MUTED, anchor="middle"))

    px, pw = 952, 328
    body.append(rect(px, 126, pw, 124, fill=TEAL_SOFT, stroke="#B9E5DD", rx=18, sw=1.3))
    body.append(text(px + 24, 166, "2.23× быстрее", size=32, fill=TEAL_DARK, weight=700))
    body.append(text(px + 24, 194, "DirectML GPU OCR на Blind S4", size=15.5, fill=TEXT, weight=600))
    body.append(text(px + 24, 222, "430.1 s → 193.0 s · p95 2.93×", size=16, fill=TEAL_DARK, weight=700))

    stats = [
        ("Blind S4 · single-doc (N=17)", "73.5% → 75.0%", "DEM 47.1% (8/17)"),
        ("Blind S4 · Auto-accepted", "doc_FAR = 0.0%", "3/21 (0 ошибок)"),
        ("Blind S4 · hallucination_rate", "16.7% → 14.1%", "−2.6 п.п."),
        ("Blind S4 · E2E p95 / VRAM", "167.7 s → 76.9 s", "0 утечек, 0 таймаутов"),
    ]
    for i, (label, value, note) in enumerate(stats):
        sy = 262 + i * 84
        body.append(rect(px, sy, pw, 74, fill="#FFFFFF", stroke="#E1E8F1", rx=14, sw=1.2))
        body.append(text(px + 18, sy + 24, label, size=13.8, fill=MUTED))
        body.append(text(px + 18, sy + 49, value, size=17.5, fill=INK, weight=700))
        body.append(text(px + pw - 18, sy + 49, note, size=12.6, fill=FAINT, anchor="end"))

    body.append(
        text(
            48,
            716,
            "S1/S2 — dev-наборы; Blind S3 (N=22) и Blind S4 (N=21, 0 пересечений SHA-256) выполнены в изолированных git worktree под lockbox-протоколом.",
            size=13.8,
            fill=FAINT,
        )
    )
    save("chart_ood.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 7. Engineering quality dashboard
# ---------------------------------------------------------------------------


def build_quality_dashboard() -> None:
    W, H = 1320, 780
    body: list[str] = [rect(0, 0, W, H, fill="#F8FAFD", stroke=LINE, rx=24, sw=1.4)]
    body.append(text(48, 54, "Phase 7 Hybrid RAG и качество инженерии", size=30, fill=INK, weight=700))
    body.append(
        text(
            48,
            84,
            "v1.0.1-hygiene-core  ·  CI: 99 passed, 4 skipped (71% total / core 90–100%)  ·  Local: 102 passed, 1 skipped",
            size=15.8,
            fill=MUTED,
        )
    )

    # left RAG panel
    lx, ly, lw, lh = 48, 116, 420, 616
    body.append(rect(lx, ly, lw, lh, fill="#FFFFFF", stroke="#E1E8F1", rx=20, sw=1.2))
    body.append(text(lx + 26, ly + 42, "Phase 7 · Hybrid RAG (RU + KK)", size=20, fill=INK, weight=700))
    body.append(text(lx + 26, ly + 66, "3 реальных договора · 52 стр. · 234 чанка", size=13.8, fill=MUTED))

    rag_metrics = [
        ("BM25 Lexical Recall@5", 91.7, "11/12", "#3B82F6"),
        ("Vector bge-m3 Recall@5", 100.0, "12/12", TEAL),
        ("Hybrid RRF Recall@5", 100.0, "12/12", TEAL_DARK),
        ("Citation Grounding", 100.0, "12/12", TEAL),
        ("Answer Fact Hit (RU+KK)", 100.0, "12/12", TEAL),
        ("Unanswerable Refusal", 100.0, "4/4", VIOLET),
    ]
    for i, (label, pct, ratio, color) in enumerate(rag_metrics):
        yy = ly + 104 + i * 56
        body.append(text(lx + 26, yy, label, size=14.5, fill=TEXT, weight=600))
        body.append(text(lx + lw - 26, yy, f"{pct:.0f}% ({ratio})", size=14.5, fill=color, weight=700, anchor="end"))
        body.append(rect(lx + 26, yy + 10, lw - 52, 16, fill="#E9EEF5", rx=8))
        body.append(rect(lx + 26, yy + 10, (lw - 52) * pct / 100, 16, fill=color, rx=8))

    body.append(rect(lx + 24, ly + 458, lw - 48, 66, fill=TEAL_SOFT, stroke="#B9E5DD", rx=13, sw=1.1))
    body.append(text(lx + 42, ly + 485, "0 MiB утечка VRAM (keep_alive=0)", size=15.5, fill=TEAL_DARK, weight=700))
    body.append(text(lx + 42, ly + 508, "3849 MiB старт → 3849 после bge-m3 → 852 end", size=13, fill=TEXT))

    body.append(rect(lx + 24, ly + 536, lw - 48, 56, fill="#F6F9FC", stroke="#E5ECF4", rx=12, sw=1))
    body.append(text(lx + 42, ly + 561, "Latency avg 19.01 s · p95 26.18 s", size=14.5, fill=INK, weight=700))
    body.append(text(lx + 42, ly + 581, "PII маскируется до эмбеддингов · dim=1024", size=12.6, fill=MUTED))

    # right engineering panel
    rx0, ry0, rw, rh = 492, 116, 780, 616
    body.append(rect(rx0, ry0, rw, rh, fill="#FFFFFF", stroke="#E1E8F1", rx=20, sw=1.2))
    body.append(text(rx0 + 28, ry0 + 42, "Покрытие ключевых модулей (CI --isolated)", size=20, fill=INK, weight=700))
    body.append(text(rx0 + 28, ry0 + 66, "4 603 statements всего · 5 миграций Alembic · 14 тестовых файлов · Ruff clean", size=13.5, fill=MUTED))

    modules = [
        ("guardrails / kz_rules / pii", 100),
        ("extractor.py", 98),
        ("schemas.py", 97),
        ("validator.py", 94),
        ("parser.py", 92),
        ("windowing.py", 91),
        ("pipeline.py", 90),
        ("evidence.py", 89),
        ("reconciler.py", 87),
        ("rag/retriever.py", 86),
        ("router.py", 85),
    ]
    label_x, bar_x, bar_w, val_x = rx0 + 28, rx0 + 282, 404, rx0 + rw - 28
    top_y, row_h, bar_h = ry0 + 96, 38, 18
    for i, (name, value) in enumerate(modules):
        yy = top_y + i * row_h
        color = TEAL if value >= 95 else ("#2E86DE" if value >= 90 else "#E39A1A")
        body.append(text(label_x, yy + 14, name, size=14.8, fill=TEXT, family=MONO))
        body.append(rect(bar_x, yy, bar_w, bar_h, fill="#E9EEF5", rx=bar_h / 2))
        body.append(rect(bar_x, yy, bar_w * value / 100, bar_h, fill=color, rx=bar_h / 2))
        body.append(text(val_x, yy + 14, f"{value}%", size=15.5, fill=color, weight=700, anchor="end"))

    tiles = [
        ("99 / 102", "tests passed"),
        ("5", "Alembic migr."),
        ("39", "git commits"),
        ("71%", "total cov.*"),
    ]
    tx0, ty0, tw, th, tg = rx0 + 28, ry0 + 528, 172, 66, 12
    for i, (num, label) in enumerate(tiles):
        tx = tx0 + i * (tw + tg)
        body.append(rect(tx, ty0, tw, th, fill="#F6F9FC", stroke="#E5ECF4", rx=12, sw=1))
        body.append(text(tx + tw / 2, ty0 + 32, num, size=22, fill=INK, weight=700, anchor="middle"))
        body.append(text(tx + tw / 2, ty0 + 53, label, size=12.8, fill=MUTED, anchor="middle"))

    body.append(
        text(
            48,
            760,
            "* Общее покрытие 71% в CI-режиме без optional-зависимостей (ui/app.py 0%, roi_ocr.py 0%, live PG16 repository). Ядро: 90–100%.",
            size=13.5,
            fill=FAINT,
        )
    )
    save("quality_dashboard.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 8. Cover artwork (abstract dark fintech / document intelligence scene)
# ---------------------------------------------------------------------------


def build_cover_visual() -> None:
    W, H = 1600, 900
    defs = """
    <radialGradient id="bg" cx="76%" cy="42%" r="78%">
      <stop offset="0%" stop-color="#123A5A"/>
      <stop offset="48%" stop-color="#0B1B30"/>
      <stop offset="100%" stop-color="#070C16"/>
    </radialGradient>
    <linearGradient id="leftShade" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#060A13" stop-opacity="0.92"/>
      <stop offset="48%" stop-color="#070C16" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="#070C16" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="coreGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#5EEAD4" stop-opacity="0.55"/>
      <stop offset="45%" stop-color="#0F9D8A" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#0F9D8A" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="cardEdge" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#6ED6FF" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="#1D4E74" stop-opacity="0.35"/>
    </linearGradient>
    <linearGradient id="cardFill" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#12304B" stop-opacity="0.96"/>
      <stop offset="100%" stop-color="#0A1A2C" stop-opacity="0.96"/>
    </linearGradient>
    <linearGradient id="flow" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.15"/>
      <stop offset="55%" stop-color="#2DD4BF" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#99F6E4" stop-opacity="0.95"/>
    </linearGradient>
    <linearGradient id="flowOut" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#5EEAD4" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="#60A5FA" stop-opacity="0.25"/>
    </linearGradient>
    <pattern id="grid" width="48" height="48" patternUnits="userSpaceOnUse">
      <path d="M 48 0 L 0 0 0 48" fill="none" stroke="#7DD3FC" stroke-width="1" opacity="0.09"/>
    </pattern>
    <filter id="softGlow" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="16" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <filter id="cardShadow" x="-30%" y="-30%" width="160%" height="160%">
      <feDropShadow dx="0" dy="18" stdDeviation="18" flood-color="#02060C" flood-opacity="0.55"/>
    </filter>
    """
    body: list[str] = []
    body.append(rect(0, 0, W, H, fill="url(#bg)", rx=0))
    body.append(rect(0, 0, W, H, fill="url(#grid)", rx=0))
    body.append(rect(0, 0, 860, H, fill="url(#leftShade)", rx=0))

    # ambient circles
    body.append('<circle cx="1235" cy="430" r="300" fill="url(#coreGlow)"/>')
    body.append('<circle cx="1450" cy="680" r="220" fill="#2563EB" opacity="0.10" filter="url(#softGlow)"/>')
    body.append('<circle cx="820" cy="230" r="170" fill="#0EA5E9" opacity="0.10" filter="url(#softGlow)"/>')

    # decorative orbit arcs
    body.append(
        '<circle cx="1235" cy="430" r="176" fill="none" stroke="#5EEAD4" stroke-width="1.2" stroke-dasharray="4 10" opacity="0.36"/>'
    )
    body.append(
        '<circle cx="1235" cy="430" r="218" fill="none" stroke="#60A5FA" stroke-width="1" opacity="0.16"/>'
    )

    # flow paths from documents to core
    flows = [
        ("M 1050 324 C 1110 324, 1138 398, 1198 416", 4.0, 0.9),
        ("M 1062 396 C 1118 396, 1146 420, 1196 430", 4.5, 0.95),
        ("M 1058 470 C 1114 470, 1142 448, 1196 444", 4.0, 0.85),
        ("M 1042 552 C 1108 552, 1138 486, 1198 460", 3.2, 0.65),
    ]
    for d, sw_, op in flows:
        body.append(
            f'<path d="{d}" fill="none" stroke="url(#flow)" stroke-width="{sw_}" stroke-linecap="round" opacity="{op}"/>'
        )
    # moving particles along streams
    for cx, cy, r_, col in [
        (1088, 342, 5, "#99F6E4"),
        (1116, 410, 4, "#5EEAD4"),
        (1132, 462, 4.5, "#99F6E4"),
        (1094, 522, 3.5, "#7DD3FC"),
        (1150, 392, 3, "#BAE6FD"),
    ]:
        body.append(f'<circle cx="{cx}" cy="{cy}" r="{r_}" fill="{col}" filter="url(#softGlow)"/>')

    # stacked document cards
    body.append('<g transform="rotate(-7 930 450)">')
    body.append(
        rect(742, 206, 252, 332, fill="#0C2238", stroke="#2B5A7E", rx=18, sw=1.2, opacity=0.55)
    )
    body.append(
        rect(770, 232, 256, 336, fill="#0D243C", stroke="#356B93", rx=18, sw=1.3, opacity=0.75)
    )
    body.append(
        rect(798, 258, 264, 348, fill="url(#cardFill)", stroke="url(#cardEdge)", rx=20, sw=1.8, extra='filter="url(#cardShadow)"')
    )
    # document header bars
    body.append(rect(824, 288, 112, 12, fill="#7DD3FC", rx=6, opacity=0.85))
    body.append(rect(824, 310, 64, 8, fill="#7DD3FC", rx=4, opacity=0.35))
    body.append(rect(992, 286, 44, 30, fill="#0F9D8A", rx=9, opacity=0.85))
    body.append('<path d="M 1005 301 l 6 6 l 12 -13" fill="none" stroke="#D1FAE5" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
    # two-column party rows
    for col_x in (824, 930):
        body.append(rect(col_x, 342, 44, 7, fill="#93C5FD", rx=3.5, opacity=0.4))
        body.append(rect(col_x, 357, 82, 8, fill="#CBD5E1", rx=4, opacity=0.36))
        body.append(rect(col_x, 372, 64, 8, fill="#CBD5E1", rx=4, opacity=0.24))
    body.append(line(824, 398, 1036, 398, stroke="#60A5FA", sw=1, opacity=0.25))
    # line items table
    for row in range(4):
        ry = 414 + row * 30
        body.append(rect(824, ry, 132, 8, fill="#CBD5E1", rx=4, opacity=0.34))
        body.append(rect(976, ry, 24, 8, fill="#7DD3FC", rx=4, opacity=0.42))
        body.append(rect(1010, ry, 26, 8, fill="#CBD5E1", rx=4, opacity=0.26))
        body.append(line(824, ry + 18, 1036, ry + 18, stroke="#64748B", sw=0.7, opacity=0.22))
    # total bar
    body.append(rect(824, 548, 70, 9, fill="#94A3B8", rx=4.5, opacity=0.3))
    body.append(rect(946, 546, 90, 13, fill="#5EEAD4", rx=6.5, opacity=0.85))
    body.append("</g>")

    # central processing core
    cx, cy = 1235, 430
    body.append(f'<circle cx="{cx}" cy="{cy}" r="122" fill="#0C2C3C" opacity="0.55"/>')
    body.append(f'<circle cx="{cx}" cy="{cy}" r="122" fill="none" stroke="#2DD4BF" stroke-width="1.6" opacity="0.45"/>')
    body.append(f'<circle cx="{cx}" cy="{cy}" r="94" fill="none" stroke="#5EEAD4" stroke-width="1.3" opacity="0.38" stroke-dasharray="10 8"/>')
    # orbit nodes
    for angle, rad, size_, col in [(-90, 176, 7, "#99F6E4"), (-30, 176, 5, "#7DD3FC"), (30, 176, 6, "#5EEAD4"), (150, 176, 5, "#60A5FA"), (210, 176, 4, "#93C5FD")]:
        nx = cx + rad * math.cos(math.radians(angle))
        ny = cy + rad * math.sin(math.radians(angle))
        body.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="{size_}" fill="{col}" filter="url(#softGlow)"/>')
    # chip body
    body.append(f'<rect x="{cx-56}" y="{cy-56}" width="112" height="112" rx="24" fill="#0A2936" stroke="#5EEAD4" stroke-width="2.2" filter="url(#softGlow)"/>')
    body.append(f'<rect x="{cx-40}" y="{cy-40}" width="80" height="80" rx="16" fill="#0F3B45" stroke="#2DD4BF" stroke-width="1.2" opacity="0.9"/>')
    # chip pins
    for i in range(-2, 3):
        off = i * 18
        body.append(line(cx - 62, cy + off, cx - 74, cy + off, stroke="#5EEAD4", sw=2.4, opacity=0.75))
        body.append(line(cx + 62, cy + off, cx + 74, cy + off, stroke="#5EEAD4", sw=2.4, opacity=0.75))
        body.append(line(cx + off, cy - 62, cx + off, cy - 74, stroke="#5EEAD4", sw=2.4, opacity=0.65))
        body.append(line(cx + off, cy + 62, cx + off, cy + 74, stroke="#5EEAD4", sw=2.4, opacity=0.65))
    # neural nodes inside chip
    nodes = [(-18, -16), (0, -22), (18, -10), (-20, 8), (0, 2), (20, 14), (-8, 22), (10, 24)]
    for i, (dx, dy) in enumerate(nodes):
        for j, (dx2, dy2) in enumerate(nodes):
            if j > i and abs(dx - dx2) + abs(dy - dy2) <= 26:
                body.append(line(cx + dx, cy + dy, cx + dx2, cy + dy2, stroke="#5EEAD4", sw=1.1, opacity=0.42))
    for i, (dx, dy) in enumerate(nodes):
        col = "#CCFBF1" if i in (1, 4, 6) else "#5EEAD4"
        body.append(f'<circle cx="{cx + dx}" cy="{cy + dy}" r="{4.2 if i in (1, 4) else 3.2}" fill="{col}"/>')

    # output flow + data tiles
    out_y = [198, 320, 442, 564]
    for i, ty in enumerate(out_y):
        midy = ty + 39
        d = f"M 1318 {cy + (i - 1.5) * 16:.0f} C 1360 {cy + (i - 1.5) * 16:.0f}, 1352 {midy}, 1396 {midy}"
        body.append(f'<path d="{d}" fill="none" stroke="url(#flowOut)" stroke-width="2.4" stroke-linecap="round" opacity="0.8"/>')
        body.append(f'<circle cx="1396" cy="{midy}" r="3.5" fill="#99F6E4" opacity="0.9"/>')

    for i, ty in enumerate(out_y):
        tx, tw, th = 1404, 142, 78
        body.append(rect(tx, ty, tw, th, fill="#0E2438", stroke="#2F6D8F", rx=17, sw=1.5, extra='filter="url(#cardShadow)"'))
        body.append(f'<circle cx="{tx + 30}" cy="{ty + 39}" r="15" fill="#0F9D8A" opacity="0.9"/>')
        body.append(
            f'<path d="M {tx + 23} {ty + 39} l 5 5 l 10 -11" fill="none" stroke="#D1FAE5" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        body.append(rect(tx + 56, ty + 25, 62 - i * 4, 8, fill="#93C5FD", rx=4, opacity=0.7))
        body.append(rect(tx + 56, ty + 42, 44 + i * 3, 7, fill="#94A3B8", rx=3.5, opacity=0.45))
        body.append(rect(tx + 56, ty + 55, 28, 5, fill="#5EEAD4", rx=2.5, opacity=0.6))

    # shield badge
    sx, sy = 1058, 688
    body.append(f'<circle cx="{sx}" cy="{sy}" r="34" fill="#0B2638" stroke="#2DD4BF" stroke-width="1.5" opacity="0.95"/>')
    body.append(
        f'<path d="M {sx} {sy-18} l 15 6 v 11 c 0 10 -7 16 -15 20 c -8 -4 -15 -10 -15 -20 v -11 z" fill="#0F9D8A" opacity="0.85" stroke="#99F6E4" stroke-width="1.4"/>'
    )
    body.append(
        f'<path d="M {sx-6} {sy+1} l 4.5 4.5 l 9 -10" fill="none" stroke="#ECFEFF" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
    )

    # floating particles
    for px, py, r_, col, op in [
        (712, 176, 3, "#7DD3FC", 0.55),
        (1100, 150, 2.5, "#99F6E4", 0.6),
        (1520, 120, 3, "#93C5FD", 0.5),
        (1548, 760, 4, "#5EEAD4", 0.45),
        (1330, 806, 2.5, "#7DD3FC", 0.55),
        (910, 690, 3, "#5EEAD4", 0.35),
        (1160, 760, 2.5, "#93C5FD", 0.4),
        (1450, 420, 2.5, "#BAE6FD", 0.5),
    ]:
        body.append(f'<circle cx="{px}" cy="{py}" r="{r_}" fill="{col}" opacity="{op}"/>')

    save("cover-visual.svg", svg_doc(W, H, "".join(body), defs=defs))


def main() -> None:
    build_architecture()
    build_privacy_routing()
    build_roadmap()
    build_iterations_chart()
    build_field_accuracy_chart()
    build_ood_chart()
    build_quality_dashboard()
    build_cover_visual()


if __name__ == "__main__":
    main()
