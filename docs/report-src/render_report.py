# ruff: noqa: E501
"""Build the final PDF report: Chrome -> TOC page numbers -> footer -> bookmarks/metadata.

Usage:
    uv run python docs/report-src/render_report.py

Requires headless Chrome (or Edge) and ``pypdf`` + ``reportlab``. The TOC page
numbers in ``report.html`` are refreshed on every run, so the source stays in
sync with the actual layout.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "docs" / "report-src"
HTML_PATH = SRC / "report.html"
OUTPUT_PDF = ROOT / "docs" / "PROJECT_REPORT_RU.pdf"

CHROME_CANDIDATES = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/chromium"),
    Path("/usr/bin/chromium-browser"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
)

FONT_CANDIDATES = {
    "regular": (
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/Library/Fonts/Arial.ttf"),
    ),
    "bold": (
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("/Library/Fonts/Arial Bold.ttf"),
    ),
}

# data-toc id -> (title for PDF bookmark, text to search on the page)
SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("s01", "01. Резюме для руководства", "резюме для руководства"),
    ("s02", "02. Контекст и цель", "контекст и цель"),
    ("s03", "03. Архитектура и поток данных", "архитектура и поток данных"),
    ("s04", "04. Реализованные модули и стек", "реализованные модули и стек"),
    ("s05", "05. Комплаенс и безопасность", "комплаенс и безопасность"),
    ("s06", "06. Приватность: local vs cloud", "приватность: local vs cloud"),
    ("s07", "07. Методика и дизайн evals", "методика и дизайн evals"),
    ("s08", "08. Golden Set и бенчмарк моделей", "golden set и бенчмарк моделей"),
    ("s09", "09. Реальные OOD и слепые тесты", "реальные ood и слепые тесты"),
    ("s10", "10. Hybrid RAG и качество инженерии", "hybrid rag и качество инженерии"),
    ("s11", "11. Ограничения и риски", "ограничения и риски"),
    ("s12", "12. Роадмап", "роадмап"),
    ("s13", "13. Запуск и воспроизводимость", "запуск и воспроизводимость"),
    ("sA", "A. Приложение. Глоссарий и артефакты", "глоссарий и артефакты"),
)


def find_browser() -> Path:
    for candidate in CHROME_CANDIDATES:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Chrome/Edge not found; install one or extend CHROME_CANDIDATES.")


def render_html(browser: Path, html_path: Path, pdf_path: Path) -> None:
    if pdf_path.exists():
        pdf_path.unlink()
    with tempfile.TemporaryDirectory(prefix="report-chrome-") as profile_dir:
        cmd = [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-pdf-header-footer",
            "--allow-file-access-from-files",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=4000",
            f"--user-data-dir={profile_dir}",
            f"--print-to-pdf={pdf_path}",
            html_path.resolve().as_uri(),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not pdf_path.exists():
        raise RuntimeError(
            "Chrome did not produce the PDF.\n"
            f"exit={result.returncode}\nstdout={result.stdout[-800:]}\nstderr={result.stderr[-1200:]}"
        )
    size = pdf_path.stat().st_size
    print(f"Chrome rendered {pdf_path.name} ({size:,} bytes)")


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def locate_sections(reader: PdfReader) -> dict[str, int]:
    """Return 1-based PDF page numbers for each section (skip cover and TOC)."""
    pages = [normalize(page.extract_text() or "") for page in reader.pages]
    found: dict[str, int] = {}
    for anchor, _title, needle in SECTIONS:
        needle_norm = normalize(needle)
        for page_no, text in enumerate(pages, start=1):
            if page_no <= 2:
                continue
            if needle_norm in text:
                found[anchor] = page_no
                break
        if anchor not in found:
            raise RuntimeError(f"Could not locate section '{needle}' in rendered PDF")
    return found


def update_toc(html_path: Path, page_numbers: dict[str, int]) -> bool:
    html = html_path.read_text(encoding="utf-8")
    changed = False
    for anchor, page_no in page_numbers.items():
        pattern = re.compile(
            rf'(<span class="p" data-toc="{re.escape(anchor)}">)(.*?)(</span>)', re.DOTALL
        )
        new_html, count = pattern.subn(rf"\g<1>{page_no}\g<3>", html)
        if count != 1:
            raise RuntimeError(f"Expected exactly one TOC placeholder for {anchor}, found {count}")
        if new_html != html:
            changed = True
        html = new_html
    if changed:
        html_path.write_text(html, encoding="utf-8")
    return changed


def register_fonts() -> tuple[str, str]:
    regular = next((p for p in FONT_CANDIDATES["regular"] if p.exists()), None)
    bold = next((p for p in FONT_CANDIDATES["bold"] if p.exists()), None)
    if regular is None:
        raise FileNotFoundError("No Cyrillic TTF font found for the PDF footer.")
    pdfmetrics.registerFont(TTFont("ReportSans", str(regular)))
    if bold is None:
        bold = regular
    pdfmetrics.registerFont(TTFont("ReportSansBold", str(bold)))
    return "ReportSans", "ReportSansBold"


def make_overlay(width: float, height: float, page_no: int, total: int, regular: str, bold: str):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    left = 39.7  # 14 mm
    right = width - 39.7
    line_y = 25.0
    text_y = 13.5
    c.setStrokeColorRGB(0.863, 0.898, 0.937)
    c.setLineWidth(0.5)
    c.line(left, line_y, right, line_y)
    c.setFillColorRGB(0.518, 0.576, 0.659)
    c.setFont(regular, 6.6)
    c.drawString(left, text_y, "Automated Invoice & Contract Intelligence Engine  ·  Технический обзор проекта")
    c.setFont(regular, 6.2)
    c.drawCentredString(
        width / 2, text_y, "v1.0.1-hygiene-core  ·  commit 69afc26  ·  28.12.2026"
    )
    c.setFont(bold, 6.9)
    c.drawRightString(right, text_y, f"стр. {page_no} из {total}")
    c.save()
    buf.seek(0)
    overlay_reader = PdfReader(buf)
    return overlay_reader.pages[0]


def build_pdf(raw_pdf: Path, output_pdf: Path, page_numbers: dict[str, int]) -> None:
    regular, bold = register_fonts()
    reader = PdfReader(raw_pdf)
    total = len(reader.pages)
    writer = PdfWriter()

    for idx, page in enumerate(reader.pages):
        writer.add_page(page)
        if idx > 0:
            attached = writer.pages[idx]
            width = float(attached.mediabox.width)
            height = float(attached.mediabox.height)
            attached.merge_page(make_overlay(width, height, idx + 1, total, regular, bold))

    for anchor, title, _needle in SECTIONS:
        page_no = page_numbers[anchor]
        writer.add_outline_item(title=title, page_number=page_no - 1)

    writer.add_metadata(
        {
            "/Title": "Automated Invoice & Contract Intelligence Engine — технический обзор проекта",
            "/Author": "Rauan Togyzbai",
            "/Subject": (
                "Архитектура, комплаенс, Blind S3/S4 evals, GPU OCR, pgvector Hybrid RAG и роадмап; "
                "срез v1.0.1-hygiene-core (Phases 0-7), коммит 69afc26"
            ),
            "/Keywords": (
                "invoice intelligence, Kazakhstan FinTech, LLM extraction, Qwen3-4B, bge-m3, "
                "pgvector Hybrid RAG, DirectML OCR, Pydantic, BIN/IIN, IBAN, VAT, evals, OOD"
            ),
            "/Creator": "docs/report-src/render_report.py (HTML/CSS + headless Chrome + pypdf)",
        }
    )
    try:
        writer.page_mode = "/UseOutlines"
    except Exception:
        pass

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with output_pdf.open("wb") as fh:
        writer.write(fh)
    print(f"Wrote {output_pdf.relative_to(ROOT)} ({output_pdf.stat().st_size:,} bytes, {total} pages)")


def main() -> None:
    browser = find_browser()
    with tempfile.TemporaryDirectory(prefix="report-build-") as tmp:
        raw_pdf = Path(tmp) / "report.raw.pdf"
        render_html(browser, HTML_PATH, raw_pdf)
        reader = PdfReader(raw_pdf)
        pages = locate_sections(reader)
        changed = update_toc(HTML_PATH, pages)
        print("Section pages: " + ", ".join(f"{k}={v}" for k, v in pages.items()))
        if changed:
            print("TOC updated; re-rendering with final page numbers")
            render_html(browser, HTML_PATH, raw_pdf)
            reader = PdfReader(raw_pdf)
            refreshed = locate_sections(reader)
            if refreshed != pages:
                # Page numbers moved after the TOC edit; update once more and re-render.
                print(f"WARNING: page layout shifted {pages} -> {refreshed}; rebuilding")
                update_toc(HTML_PATH, refreshed)
                render_html(browser, HTML_PATH, raw_pdf)
                reader = PdfReader(raw_pdf)
                pages = locate_sections(reader)
                update_toc(HTML_PATH, pages)
            else:
                pages = refreshed
        build_pdf(raw_pdf, OUTPUT_PDF, pages)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        OUTPUT_PDF = Path(sys.argv[1]).resolve()
    main()
