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
            "InvoicePipeline.process_pdf()  ·  parse → guardrail → PII → extract → validate",
            size=18,
            fill=MUTED,
        )
    )
    body.append(pill(1242, 34, 308, "Phase 2 · реализовано", TEAL_SOFT, TEAL_DARK, size=17, h=38, stroke="#BFE8E1"))

    steps = [
        (
            "01",
            "Парсинг PDF",
            "pypdf · SHA-256",
            BLUE,
            BLUE_SOFT,
            [
                "Текст по страницам",
                "SHA-256 и page_count",
                "Эвристика скана:",
                "< 30 символов на страницу",
            ],
            "ParsedDocument",
        ),
        (
            "02",
            "Guardrail",
            "EN/RU prompt-injection",
            AMBER,
            AMBER_SOFT,
            [
                "10 EN/RU regex-паттернов",
                "Очистка zero-width Unicode",
                "Небезопасно → quarantined",
                "LLM не вызывается",
            ],
            "GuardrailResult",
        ),
        (
            "03",
            "PII-маскирование",
            "только cloud-провайдер",
            VIOLET,
            VIOLET_SOFT,
            [
                "KZ IBAN, BIN/IIN, тел., e-mail",
                "Один токен на значение",
                "Обратимая замена",
                "Восстановление после LLM",
            ],
            "masked_text + redactions",
        ),
        (
            "04",
            "LLM-экстракция",
            "Ollama / OpenAI-compatible",
            TEAL,
            TEAL_SOFT,
            [
                "Строгая JSON Schema, t = 0",
                "До 3 попыток (retry)",
                "Pydantic Invoice + unmask",
                "Токены и латентность",
            ],
            "ExtractionResult",
        ),
        (
            "05",
            "Валидация",
            "детерминированные правила",
            INDIGO,
            INDIGO_SOFT,
            [
                "Decimal-арифметика и итоги",
                "НДС: 12%, included 12/16%",
                "BIN mod-11, IBAN mod-97",
                "Даты, дубли, допуск 1.00",
            ],
            "DiscrepancyReport",
        ),
    ]

    x0, card_w, gap, top, card_h = 50, 276, 30, 138, 292
    for i, (num, title, sub, color, soft, bullets, artifact) in enumerate(steps):
        x = x0 + i * (card_w + gap)
        body.append(rect(x, top + 5, card_w, card_h, fill="#DCE6F2", rx=20, opacity=0.55))
        body.append(rect(x, top, card_w, card_h, fill=PANEL, stroke=LINE, rx=20, sw=1.5))
        body.append(f'<circle cx="{x + 39}" cy="{top + 42}" r="22" fill="{soft}"/>')
        body.append(text(x + 39, top + 49, num, size=20, fill=color, weight=700, anchor="middle"))
        body.append(text(x + 70, top + 50, title, size=22, fill=INK, weight=700))
        body.append(text(x + 18, top + 83, sub, size=15.5, fill=MUTED))
        body.append(line(x + 18, top + 99, x + card_w - 18, top + 99, stroke="#E8EDF4", sw=1.2))
        for j, item in enumerate(bullets):
            yy = top + 128 + j * 26
            body.append(f'<circle cx="{x + 24}" cy="{yy - 5}" r="3.2" fill="{color}"/>')
            body.append(text(x + 36, yy, item, size=16.5, fill=TEXT))
        body.append(rect(x + 14, top + 247, card_w - 28, 30, fill=soft, rx=9))
        body.append(text(x + card_w / 2, top + 267, artifact, size=15, fill=color, weight=700, anchor="middle", family=MONO))

        if i < len(steps) - 1:
            ax = x + card_w + 3
            ay = top + card_h / 2
            body.append(line(ax, ay, ax + gap - 9, ay, stroke="#94A3B8", sw=2.4))
            body.append(arrow_head(ax + gap - 2, ay, color="#94A3B8", size=7))

    # Outcome cards
    outcomes = [
        (
            "processed",
            "Извлечение и валидация завершены. Флаг validation.is_valid показывает, есть ли расхождения.",
            "47 из 50 на Golden Set",
            TEAL,
            TEAL_SOFT,
            "#B9E5DD",
        ),
        (
            "quarantined",
            "Guardrail обнаружил инъекцию или zero-width символы. Текст не передаётся в LLM.",
            "3 из 50 на Golden Set",
            AMBER,
            AMBER_SOFT,
            "#F5D7A6",
        ),
        (
            "failed",
            "Исключение после retry: таймаут, ошибка API или невалидный JSON / схема.",
            "0 из 50 на Golden Set",
            RED,
            RED_SOFT,
            "#F3BDBD",
        ),
    ]
    oy, ow, oh, ogap = 458, 476, 104, 36
    for i, (name, _desc, stat, color, _soft, border) in enumerate(outcomes):
        ox = 50 + i * (ow + ogap)
        body.append(rect(ox, oy, ow, oh, fill="#FFFFFF", stroke=border, rx=16, sw=1.4))
        body.append(rect(ox, oy, 7, oh, fill=color, rx=3.5))
        body.append(text(ox + 24, oy + 31, name, size=19, fill=color, weight=700, family=MONO))
        body.append(text(ox + ow - 20, oy + 31, stat, size=15.5, fill=color, weight=600, anchor="end"))
        # wrap description manually at two lines
        if i == 0:
            l1, l2 = "Извлечение и валидация завершены.", "validation.is_valid показывает наличие расхождений."
        elif i == 1:
            l1, l2 = "Guardrail обнаружил инъекцию или zero-width.", "Текст не передаётся в LLM."
        else:
            l1, l2 = "Исключение после retry: таймаут, ошибка API", "или невалидный JSON / схема."
        body.append(text(ox + 24, oy + 60, l1, size=16, fill=TEXT))
        body.append(text(ox + 24, oy + 83, l2, size=16, fill=TEXT))

    # Engineering loop panel
    py, ph = 600, 278
    body.append(rect(50, py, 1500, ph, fill=PANEL, stroke=LINE, rx=20, sw=1.5))
    body.append(text(80, py + 43, "Инженерный контур", size=26, fill=INK, weight=700))
    body.append(text(380, py + 42, "воспроизводимость, измерение качества и CI", size=17, fill=MUTED))
    body.append(pill(1282, py + 18, 238, "единый источник правды", BLUE_SOFT, BLUE, size=15, h=34, stroke="#C9D9FB"))

    support = [
        (
            "Данные",
            ["Golden Set: 50 PDF, seed = 42", "OOD: 14 реальных PDF (KZ + intl)", "PDF + JSON ground truth"],
            BLUE,
            BLUE_SOFT,
        ),
        (
            "Оценка",
            ["evals.py: 17 полей, p50 / p95", "eval_ood.py: 3 группы документов", "JSON-отчёты и Markdown-сводка"],
            TEAL,
            TEAL_SOFT,
        ),
        (
            "Качество кода",
            ["pytest: 27 passed", "coverage: 91% (958 statements)", "Ruff + GitHub Actions CI"],
            INDIGO,
            INDIGO_SOFT,
        ),
        (
            "Конфигурация",
            ["pydantic-settings, переменные .env", "provider: local / openai", "VAT rate, tolerance, feature flags"],
            VIOLET,
            VIOLET_SOFT,
        ),
    ]
    sx0, sy, sw, sg, sh = 80, py + 76, 342, 24, 152
    for i, (title, lines_, color, _soft) in enumerate(support):
        sx = sx0 + i * (sw + sg)
        body.append(rect(sx, sy, sw, sh, fill="#F9FBFD", stroke="#E4EBF3", rx=16, sw=1.2))
        body.append(f'<circle cx="{sx + 30}" cy="{sy + 32}" r="10" fill="{color}"/>')
        body.append(text(sx + 50, sy + 39, title, size=20, fill=INK, weight=700))
        for j, item in enumerate(lines_):
            yy = sy + 75 + j * 27
            body.append(text(sx + 22, yy, item, size=16, fill=TEXT))

    body.append(
        text(
            50,
            920,
            "Источник: src/invoice_intelligence/pipeline.py, extractor.py, validator.py  ·  срез: коммит b8e8d44, ветка phase2-extraction-evals",
            size=14.5,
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
            "Маскирование PII включается только для облачного провайдера; локальный контур оставляет сырой текст на машине",
            size=18,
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
            "subtitle": "Ollama  ·  qwen2.5:3b  ·  GTX 1650 Ti 4 GB",
            "steps": [
                ("PDF-счёт", "исходный файл; SHA-256 считается до обработки"),
                ("pypdf + Guardrail", "небезопасный документ → quarantined, LLM не вызывается"),
                ("Ollama /api/chat", "сырой текст не маскируется и не покидает машину"),
                ("LLM → Pydantic Invoice", "строгая JSON Schema, temperature = 0, до 3 попыток"),
                ("InvoiceValidator", "арифметика, НДС, BIN/IBAN, даты, дубли"),
            ],
            "footer_title": "Данные не покидают машину  ·  $0 за документ",
            "footer_text": "100% локальное исполнение: 2.2 GB VRAM, без передачи текста во внешние API",
        },
        {
            "x": 812,
            "accent": BLUE,
            "soft": BLUE_SOFT,
            "border": "#C9D9FB",
            "kicker": "ОБЛАЧНЫЙ КОНТУР",
            "title": "PII не уходит в облако",
            "chip": "llm_provider = openai",
            "subtitle": "OpenAI-compatible API  ·  gpt-4o-mini по умолчанию",
            "steps": [
                ("PDF-счёт", "исходный файл; SHA-256 считается до обработки"),
                ("pypdf + Guardrail", "небезопасный документ → quarantined, LLM не вызывается"),
                ("PII Mask", "KZ IBAN, BIN/IIN, телефон, e-mail → [KZ_BIN_IIN_1] и др."),
                ("OpenAI-compatible API", "в облако уходят только плейсхолдеры; модель обязана их вернуть"),
                ("unmask → Invoice → Validator", "исходные реквизиты восстанавливаются локально до проверки"),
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
        text(50, 86, "Phase 0–2 реализованы и измерены; Phase 3 — следующий инженерный рубеж", size=18, fill=MUTED)
    )

    phases = [
        {
            "phase": "Phase 0",
            "status": "Done",
            "title": "Фундамент",
            "color": TEAL,
            "soft": TEAL_SOFT,
            "border": "#B9E5DD",
            "dash": None,
            "bullets": [
                "uv + Python 3.12",
                "Ruff: линт и формат",
                "Структура пакета src/",
                "Settings на pydantic-settings",
                "GitHub Actions CI",
            ],
        },
        {
            "phase": "Phase 1",
            "status": "Done",
            "title": "Ядро и комплаенс",
            "color": TEAL,
            "soft": TEAL_SOFT,
            "border": "#B9E5DD",
            "dash": None,
            "bullets": [
                "Invoice / Party / LineItem",
                "pypdf: текст, SHA-256, сканы",
                "PII-маскирование и unmask",
                "Guardrails EN/RU",
                "BIN mod-11, IBAN mod-97",
                "Golden Set: 50 PDF, seed 42",
            ],
        },
        {
            "phase": "Phase 2",
            "status": "Done · current",
            "title": "LLM-экстракция и evals",
            "color": TEAL_DARK,
            "soft": "#DDF4F0",
            "border": TEAL,
            "dash": None,
            "bullets": [
                "Dual-provider LLM extractor",
                "InvoicePipeline end-to-end",
                "50-PDF бенчмарк: 99.2% полей",
                "OOD 14 PDF: 25% → 83.3%",
                "27 тестов, coverage 91%",
                "Отчёты в reports/*.json",
            ],
        },
        {
            "phase": "Phase 3",
            "status": "Next",
            "title": "Сервис и хранение",
            "color": BLUE,
            "soft": BLUE_SOFT,
            "border": BLUE,
            "dash": "8 7",
            "bullets": [
                "FastAPI: POST /documents",
                "GET /documents/{id}",
                "GET /documents/{id}/report",
                "PostgreSQL async + Alembic",
                "Идемпотентность по SHA-256",
                "Docker Compose",
            ],
        },
        {
            "phase": "Phase 3+",
            "status": "Planned",
            "title": "Production hardening",
            "color": SLATE,
            "soft": "#EEF2F7",
            "border": "#C7D2E0",
            "dash": "6 7",
            "bullets": [
                "OCR fallback для сканов",
                "Chunked / two-pass извлечение",
                "Оценка line-item полей",
                "Контрактные тесты API",
                "Живой бенчмарк cloud-провайдера",
            ],
        },
    ]

    col_w, col_gap, x_start = 288, 18, 50
    centers = [x_start + i * (col_w + col_gap) + col_w / 2 for i in range(len(phases))]
    line_y = 136
    body.append(line(x_start + 30, line_y, centers[-1], line_y, stroke="#C8D4E3", sw=4))
    # progress overlay up to Phase 2
    body.append(line(x_start + 30, line_y, centers[2], line_y, stroke=TEAL, sw=4))

    for i, p in enumerate(phases):
        cx = centers[i]
        body.append(text(cx, 114, p["phase"], size=17, fill=p["color"] if i < 4 else MUTED, weight=700, anchor="middle"))
        if i <= 2:
            body.append(f'<circle cx="{cx}" cy="{line_y}" r="15" fill="{TEAL_SOFT}" stroke="{TEAL}" stroke-width="4"/>')
            body.append(
                f'<path d="M {cx-6} {line_y} l 4.5 4.5 l 8 -9" fill="none" stroke="{TEAL_DARK}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>'
            )
        elif i == 3:
            body.append(f'<circle cx="{cx}" cy="{line_y}" r="15" fill="#FFFFFF" stroke="{BLUE}" stroke-width="4"/>')
            body.append(f'<circle cx="{cx}" cy="{line_y}" r="6" fill="{BLUE}"/>')
        else:
            body.append(f'<circle cx="{cx}" cy="{line_y}" r="15" fill="#FFFFFF" stroke="#9FB0C5" stroke-width="4"/>')

        x = x_start + i * (col_w + col_gap)
        y, h = 166, 372
        body.append(rect(x, y + 5, col_w, h, fill="#DCE6F2", rx=18, opacity=0.45))
        body.append(
            rect(x, y, col_w, h, fill=PANEL, stroke=p["border"], rx=18, sw=2 if i == 3 else 1.4, dash=p["dash"])
        )
        body.append(rect(x, y, col_w, 8, fill=p["color"], rx=4, opacity=0.95))
        body.append(pill(x + 20, y + 24, 124, p["status"], p["soft"], p["color"], size=14.5, h=30))
        body.append(text(x + 20, y + 94, p["title"], size=22.5, fill=INK, weight=700))
        body.append(line(x + 20, y + 112, x + col_w - 20, y + 112, stroke="#E6ECF3", sw=1.2))
        for j, item in enumerate(p["bullets"]):
            yy = y + 145 + j * 35
            body.append(f'<circle cx="{x + 27}" cy="{yy - 5.5}" r="3.5" fill="{p["color"]}"/>')
            body.append(text(x + 40, yy, item, size=16.2, fill=TEXT if i < 4 else "#42526A"))

    body.append(
        text(
            50,
            588,
            "Done — реализовано и подтверждено тестами / отчётами; Next и Planned — план, не входит в текущий срез документации.",
            size=14.5,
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
    W, H = 1200, 860
    body: list[str] = [rect(0, 0, W, H, fill="#F8FAFD", stroke=LINE, rx=24, sw=1.4)]
    body.append(text(48, 54, "Точность по 17 полям · 50 PDF", size=30, fill=INK, weight=700))
    body.append(
        text(48, 84, "qwen2.5:3b  ·  47 обработанных документов  ·  16 из 17 полей — 100.0%", size=17, fill=MUTED)
    )

    fields = [
        ("invoice_number", 1.0),
        ("invoice_date", 1.0),
        ("delivery_date", 1.0),
        ("due_date", 1.0),
        ("currency", 1.0),
        ("supplier.name", 1.0),
        ("supplier.bin_iin", 1.0),
        ("supplier.iban", 1.0),
        ("buyer.name", 1.0),
        ("buyer.bin_iin", 1.0),
        ("buyer.iban", 1.0),
        ("subtotal", 1.0),
        ("vat_amount", 1.0),
        ("total_amount", 1.0),
        ("line_items_count", 1.0),
        ("line_items_totals", 1.0),
        ("vat_mode", 0.8723404255319149),
    ]
    label_x, bar_x, bar_w, value_x = 48, 352, 690, 1058
    top_y, row_h, bar_h = 148, 37, 19
    body.append(text(bar_x, 124, "0%", size=13.5, fill=FAINT))
    body.append(text(bar_x + bar_w * 0.5, 124, "50%", size=13.5, fill=FAINT, anchor="middle"))
    body.append(text(bar_x + bar_w, 124, "100%", size=13.5, fill=FAINT, anchor="end"))
    for frac in (0.5, 0.75, 1.0):
        xx = bar_x + bar_w * frac
        body.append(line(xx, 132, xx, top_y + 16 * row_h + bar_h + 2, stroke="#E8EEF5", sw=1.1, dash="3 5"))

    for i, (name, value) in enumerate(fields):
        yy = top_y + i * row_h
        color = AMBER if name == "vat_mode" else TEAL
        bar_fill = "#F59E0B" if name == "vat_mode" else TEAL
        body.append(text(label_x, yy + 14.5, name, size=16.5, fill=TEXT if name != "vat_mode" else "#92400E", family=MONO))
        body.append(rect(bar_x, yy, bar_w, bar_h, fill="#E9EEF5", rx=bar_h / 2))
        body.append(rect(bar_x, yy, bar_w * value, bar_h, fill=bar_fill, rx=bar_h / 2, opacity=0.95))
        body.append(
            text(value_x, yy + 15, f"{value * 100:.1f}%", size=17, fill=color, weight=700)
        )

    # callout for vat_mode
    cy = top_y + 16 * row_h + 2
    body.append(rect(730, cy + 28, 422, 34, fill=AMBER_SOFT, stroke="#F5D7A6", rx=10, sw=1))
    body.append(
        text(
            941,
            cy + 50,
            "Все 6 ошибок: zero_0 («НДС 0%») → exempt («Без НДС»)",
            size=14.8,
            fill="#92400E",
            weight=600,
            anchor="middle",
        )
    )
    body.append(
        text(
            48,
            846,
            "Деньги сравниваются с допуском 0.01; итоговый overall field accuracy — 99.2% (793 из 799 проверок).",
            size=14.5,
            fill=FAINT,
        )
    )
    save("chart_field_accuracy.svg", svg_doc(W, H, "".join(body)))


# ---------------------------------------------------------------------------
# 6. OOD comparison
# ---------------------------------------------------------------------------


def build_ood_chart() -> None:
    W, H = 1320, 750
    body: list[str] = [rect(0, 0, W, H, fill="#F8FAFD", stroke=LINE, rx=24, sw=1.4)]
    body.append(text(48, 54, "OOD-стресс-тест: 14 реальных PDF", size=30, fill=INK, weight=700))
    body.append(
        text(
            48,
            84,
            "qwen2.5:3b  ·  доля текстовых PDF, доведённых до статуса processed  ·  v3 baseline → v4",
            size=16.5,
            fill=MUTED,
        )
    )

    # legend
    body.append(rect(930, 30, 14, 14, fill="#94A3B8", rx=4))
    body.append(text(952, 43, "v3 baseline", size=15.5, fill=TEXT, weight=600))
    body.append(rect(1078, 30, 14, 14, fill=TEAL, rx=4))
    body.append(text(1100, 43, "v4", size=15.5, fill=TEXT, weight=600))

    x_left, x_right, y_top, y_bottom = 86, 910, 140, 548
    for tick in (0, 25, 50, 75, 100):
        y = y_bottom - (tick / 100) * (y_bottom - y_top)
        body.append(line(x_left, y, x_right, y, stroke="#E3EAF2", sw=1.3))
        body.append(text(x_left - 14, y + 6, f"{tick}%", size=15.5, fill=FAINT, anchor="end"))

    groups = [
        ("KZ text", "6 PDF", 50.0, "3/6", 83.3, "5/6"),
        ("International", "6 PDF", 0.0, "0/6", 83.3, "5/6"),
        ("Все текстовые", "12 PDF", 25.0, "3/12", 83.3, "10/12"),
    ]
    centers = [218, 506, 796]
    bar_w = 84
    for (name, sub, v3, n3, v4, n4), cx in zip(groups, centers, strict=True):
        for offset, value, count, color, dark in (
            (-bar_w - 9, v3, n3, "#94A3B8", "#475569"),
            (9, v4, n4, TEAL, TEAL_DARK),
        ):
            bx = cx + offset
            h = (value / 100) * (y_bottom - y_top)
            if h > 0:
                yt = y_bottom - h
                body.append(rect(bx, yt, bar_w, h, fill=color, rx=10, opacity=0.95))
                body.append(text(bx + bar_w / 2, yt - 24, f"{value:.1f}%", size=22, fill=dark, weight=700, anchor="middle"))
                body.append(text(bx + bar_w / 2, yt - 6, count, size=14.5, fill=MUTED, anchor="middle"))
            else:
                body.append(rect(bx, y_bottom - 4, bar_w, 4, fill=color, rx=2))
                body.append(text(bx + bar_w / 2, y_bottom - 14, "0.0%", size=21, fill=dark, weight=700, anchor="middle"))
                body.append(text(bx + bar_w / 2, y_bottom - 36, count, size=14.5, fill=MUTED, anchor="middle"))
        body.append(text(cx, y_bottom + 38, name, size=20.5, fill=INK, weight=700, anchor="middle"))
        body.append(text(cx, y_bottom + 62, sub, size=15.5, fill=MUTED, anchor="middle"))

    # right KPI panel
    px, pw = 952, 328
    body.append(rect(px, 126, pw, 124, fill=TEAL_SOFT, stroke="#B9E5DD", rx=18, sw=1.3))
    body.append(text(px + 24, 166, "+58.3 п.п.", size=37, fill=TEAL_DARK, weight=700))
    body.append(text(px + 24, 194, "текстовых PDF обработано", size=16, fill=TEXT, weight=600))
    body.append(text(px + 24, 222, "3/12 → 10/12  ·  25.0% → 83.3%", size=17, fill=TEAL_DARK, weight=700))

    stats = [
        ("KZ text · точность полей", "90.5% → 91.4%", "19/21 → 32/35"),
        ("International · точность полей", "— → 82.8%", "24/29"),
        ("Детекция сканов", "100% → 100%", "14/14 в обеих версиях"),
        ("Synthetic smoke (5 PDF)", "98.8% → 97.6%", "регрессия: 83/85 полей"),
    ]
    for i, (label, value, note) in enumerate(stats):
        sy = 262 + i * 84
        body.append(rect(px, sy, pw, 74, fill="#FFFFFF", stroke="#E1E8F1", rx=14, sw=1.2))
        body.append(text(px + 18, sy + 24, label, size=14.2, fill=MUTED))
        body.append(text(px + 18, sy + 47, value, size=18.5, fill=INK, weight=700))
        body.append(text(px + pw - 18, sy + 47, note, size=13.2, fill=FAINT, anchor="end"))

    body.append(
        text(
            48,
            716,
            "Итог: 10 PDF processed, 2 скана определены (scanned_needs_ocr), 2 ошибки — таймаут kz_03 и Decimal-парсинг int_09. Полный 50-PDF прогон после v4 не перезапускался.",
            size=14.2,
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
    body.append(text(48, 54, "Качество кода и тестов", size=30, fill=INK, weight=700))
    body.append(
        text(
            48,
            84,
            "pytest: 27 passed  ·  Ruff: all checks passed  ·  GitHub Actions CI: Ubuntu, Python 3.12, uv",
            size=16.2,
            fill=MUTED,
        )
    )

    # left coverage panel
    lx, ly, lw, lh = 48, 116, 330, 624
    body.append(rect(lx, ly, lw, lh, fill="#FFFFFF", stroke="#E1E8F1", rx=20, sw=1.2))
    cx, cy, r, sw_ = lx + lw / 2, ly + 174, 92, 22
    circumference = 2 * math.pi * r
    coverage = 0.9123
    body.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#E8EEF5" stroke-width="{sw_}"/>')
    body.append(
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{TEAL}" stroke-width="{sw_}" '
        f'stroke-linecap="round" stroke-dasharray="{circumference * coverage:.1f} {circumference:.1f}" '
        f'transform="rotate(-90 {cx} {cy})"/>'
    )
    body.append(text(cx, cy + 9, "91%", size=48, fill=INK, weight=700, anchor="middle"))
    body.append(text(cx, cy + 34, "покрытие", size=16, fill=MUTED, anchor="middle"))
    body.append(text(cx, cy + 128, "874 из 958 statements", size=16, fill=TEXT, weight=600, anchor="middle"))
    body.append(text(cx, cy + 152, "84 строки не покрыты", size=14.5, fill=FAINT, anchor="middle"))

    tiles = [
        ("27", "тестов"),
        ("0", "падений"),
        ("12", "модулей"),
        ("84", "miss"),
    ]
    tx0, ty0, tw, th, tg = lx + 20, ly + 376, 140, 86, 10
    for i, (num, label) in enumerate(tiles):
        tx = tx0 + (i % 2) * (tw + tg)
        ty = ty0 + (i // 2) * (th + tg)
        body.append(rect(tx, ty, tw, th, fill="#F6F9FC", stroke="#E5ECF4", rx=14, sw=1))
        body.append(text(tx + tw / 2, ty + 42, num, size=29, fill=INK, weight=700, anchor="middle"))
        body.append(text(tx + tw / 2, ty + 67, label, size=14.5, fill=MUTED, anchor="middle"))
    body.append(text(lx + lw / 2, ly + 596, "coverage.py · pytest --cov", size=13.5, fill=FAINT, anchor="middle", family=MONO))

    # right module panel
    rx0, ry0, rw, rh = 400, 116, 872, 624
    body.append(rect(rx0, ry0, rw, rh, fill="#FFFFFF", stroke="#E1E8F1", rx=20, sw=1.2))
    modules = [
        ("config.py", 100),
        ("guardrails.py", 100),
        ("kz_rules.py", 100),
        ("parser.py", 100),
        ("pii.py", 100),
        ("schemas.py", 100),
        ("validator.py", 99),
        ("pipeline.py", 98),
        ("extractor.py", 96),
        ("dataset.py", 91),
        ("eval_ood.py", 82),
        ("evals.py", 79),
    ]
    label_x, bar_x, bar_w, val_x = rx0 + 28, rx0 + 198, 590, rx0 + rw - 26
    top_y, row_h, bar_h = 166, 40, 18
    for i, (name, value) in enumerate(modules):
        yy = top_y + i * row_h
        if value == 100:
            color = TEAL
        elif value >= 90:
            color = "#2E86DE"
        else:
            color = "#E39A1A"
        body.append(text(label_x, yy + 14, name, size=16, fill=TEXT, family=MONO))
        body.append(rect(bar_x, yy, bar_w, bar_h, fill="#E9EEF5", rx=bar_h / 2))
        body.append(rect(bar_x, yy, bar_w * value / 100, bar_h, fill=color, rx=bar_h / 2))
        body.append(text(val_x, yy + 15, f"{value}%", size=16.5, fill=color, weight=700, anchor="end"))

    body.append(line(rx0 + 28, ry0 + rh - 86, rx0 + rw - 28, ry0 + rh - 86, stroke="#E8EEF5", sw=1.2))
    body.append(
        text(
            rx0 + 28,
            ry0 + rh - 54,
            "100% — config, guardrails, kz_rules, parser, pii, schemas  ·  90–99% — validator, pipeline, extractor, dataset",
            size=13.5,
            fill=MUTED,
        )
    )
    body.append(
        text(
            rx0 + 28,
            ry0 + rh - 30,
            "Ниже 90% — CLI-раннеры evals.py (79%) и eval_ood.py (82%); это не влияет на точность, но снижает общее покрытие.",
            size=13.5,
            fill=MUTED,
        )
    )
    body.append(
        text(
            48,
            766,
            "Замер: 22.12.2026, коммит b8e8d44. Покрытие — инструментальная метрика, а не оценка качества извлечения.",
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
