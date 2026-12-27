"""Pure-Python PDF page rasterizer and FieldEvidence bounding-box overlay helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage

STATUS_COLORS: dict[str, str] = {
    "auto_accepted": "#16A34A",
    "approved": "#15803D",
    "needs_review": "#D97706",
    "ambiguous": "#EA580C",
    "rejected": "#DC2626",
    "missing": "#64748B",
}


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return (100, 116, 139)
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def render_pdf_page(pdf_bytes: bytes, page_number: int, *, dpi: int = 200) -> PILImage:
    """Render a 1-indexed PDF page to an RGB Pillow image using pypdfium2."""
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError(
            "pypdfium2 is required for PDF page preview. Install with `uv sync --extra ocr` "
            "or `uv sync --extra ocr-dml`."
        ) from exc
    try:
        from PIL import Image  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "pillow is required for PDF page preview. Install with `uv sync --extra ui`."
        ) from exc

    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        page_count = len(doc)
        if page_number < 1 or page_number > page_count:
            raise ValueError(f"page_number must be between 1 and {page_count}, got {page_number}.")
        page = doc[page_number - 1]
        try:
            scale = max(1.0, float(dpi) / 72.0)
            bitmap = page.render(scale=scale)
            return bitmap.to_pil().convert("RGB")
        finally:
            page.close()
    finally:
        doc.close()


def _parse_valid_bbox(
    raw_bbox: Any,
    width: int,
    height: int,
) -> tuple[int, int, int, int] | None:
    if not isinstance(raw_bbox, (list, tuple)) or len(raw_bbox) != 4:
        return None
    coords: list[float] = []
    for item in raw_bbox:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            return None
        coords.append(float(item))
    x1, y1, x2, y2 = coords
    x_min = max(0, min(width, int(round(min(x1, x2)))))
    y_min = max(0, min(height, int(round(min(y1, y2)))))
    x_max = max(0, min(width, int(round(max(x1, x2)))))
    y_max = max(0, min(height, int(round(max(y1, y2)))))
    if x_max <= x_min or y_max <= y_min:
        return None
    return (x_min, y_min, x_max, y_max)


def draw_evidence_bboxes(
    image: PILImage,
    evidence: dict[str, Any],
    *,
    page_number: int,
    selected_fields: set[str] | None = None,
) -> tuple[PILImage, list[str]]:
    """Overlay color-coded FieldEvidence bounding boxes and labels onto a page image."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise RuntimeError(
            "pillow is required for drawing evidence overlays. Install with `uv sync --extra ui`."
        ) from exc

    base = image.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = ImageFont.load_default()
    width, height = base.size

    drawn_fields: list[str] = []
    for field_name, entry in evidence.items():
        if not isinstance(entry, dict):
            continue
        if selected_fields is not None and field_name not in selected_fields:
            continue
        if entry.get("source_page") != page_number:
            continue
        bbox = _parse_valid_bbox(entry.get("source_bbox"), width, height)
        if bbox is None:
            continue

        status = str(entry.get("review_status") or "missing")
        hex_color = STATUS_COLORS.get(status, STATUS_COLORS["missing"])
        r, g, b = _hex_to_rgb(hex_color)
        x1, y1, x2, y2 = bbox

        draw.rectangle((x1, y1, x2, y2), fill=(r, g, b, 45), outline=(r, g, b, 255), width=3)

        label = str(entry.get("field_name") or field_name)
        text_bbox = draw.textbbox((0, 0), label, font=font)
        tw = text_bbox[2] - text_bbox[0]
        th = text_bbox[3] - text_bbox[1]
        pad = 4
        tag_h = th + pad * 2
        tag_w = tw + pad * 2
        tag_y1 = y1 - tag_h if y1 >= tag_h else y1
        tag_x1 = min(x1, max(0, width - tag_w))
        tag_y2 = min(height, tag_y1 + tag_h)
        tag_x2 = min(width, tag_x1 + tag_w)

        draw.rectangle((tag_x1, tag_y1, tag_x2, tag_y2), fill=(r, g, b, 235))
        draw.text((tag_x1 + pad, tag_y1 + pad), label, fill=(255, 255, 255, 255), font=font)
        drawn_fields.append(field_name)

    combined = Image.alpha_composite(base, overlay).convert("RGB")
    return combined, drawn_fields
