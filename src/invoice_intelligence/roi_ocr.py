"""Minimal safe targeted ROI Re-OCR for noisy/handwritten document headers."""

import re
import time
from typing import Any

from invoice_intelligence.parser import OcrBlock, OcrPageOutput

_TITLE_ANCHOR_RE = re.compile(
    r"\bдоговор\b|\bкелісімшарт\b|\bконтракт\b|\bакт\b|\bсч[её]т\b|\bтөлем\s+шоты\b|\binvoice\b",
    re.I,
)
_FULL_DATE_RE = re.compile(
    r"(?:\b\d{1,2}[.\-/]\d{1,2}[.\-/]\d{2,4}\b)|"
    r"(?:[«\"']?\d{1,2}[»\"']?\s+(?:январ|феврал|март|апрел|ма[йя]|июн|июл|август|"
    r"сентябр|октябр|ноябр|декабр|қаңтар|ақпан|наурыз|сәуір|мамыр|маусым|"
    r"шілде|тамыз|қыркүйек|қазан|қараша|желтоқсан)\w*\s+\d{4})",
    re.I,
)
_NUMBER_RE = re.compile(r"(?:№|N|#)\s*([A-Za-zА-Яа-яЁё0-9\-/]{2,})", re.I)
_NOISE_RE = re.compile(r"«\s*»|\d\.\d+-\d|[{}\[\]|]")


def _header_quality(blocks: list[OcrBlock]) -> tuple[int, float]:
    """Score header blocks strictly by structural completeness + mean confidence."""
    text = " ".join(b.text for b in blocks)
    has_date = 1 if _FULL_DATE_RE.search(text) else 0
    has_num = 1 if _NUMBER_RE.search(text) else 0
    no_noise = 0 if _NOISE_RE.search(text) else 1
    avg_conf = (sum(b.confidence for b in blocks) / len(blocks)) if blocks else 0.0
    completeness = has_date * 2 + has_num * 2 + no_noise
    return (completeness, round(avg_conf, 4))


def find_header_roi_trigger(
    page_out: OcrPageOutput,
    conf_threshold: float = 0.88,
) -> tuple[float, float, float, float] | None:
    """Locate title-anchored normalized header ROI if date/number looks missing or noisy."""
    if not page_out.blocks or not page_out.height or not page_out.width:
        return None

    h = float(page_out.height)
    title_block: OcrBlock | None = None
    for blk in page_out.blocks[:15]:
        if _TITLE_ANCHOR_RE.search(blk.text):
            title_block = blk
            break
    if title_block is None:
        return None

    norm_y1 = max(0.0, (title_block.bbox[1] / h) - 0.04)
    norm_y2 = min(0.55, (title_block.bbox[3] / h) + 0.16)
    roi_y1_px = norm_y1 * h
    roi_y2_px = norm_y2 * h
    header_blocks = [
        b for b in page_out.blocks if b.bbox[1] >= roi_y1_px - 8 and b.bbox[3] <= roi_y2_px + 8
    ]
    if not header_blocks:
        return None

    joined = " ".join(b.text for b in header_blocks)
    has_date = bool(_FULL_DATE_RE.search(joined))
    has_num = bool(_NUMBER_RE.search(joined))
    low_conf = any(
        b.confidence < conf_threshold
        and (
            bool(_NUMBER_RE.search(b.text))
            or bool(re.search(r"\d{4}|«|»", b.text))
            or bool(_TITLE_ANCHOR_RE.search(b.text))
        )
        for b in header_blocks
    )
    has_noise = bool(_NOISE_RE.search(joined))

    if has_date and has_num and not low_conf and not has_noise:
        return None
    return (0.0, norm_y1, 1.0, norm_y2)


def preprocess_roi_image(arr_rgb: Any) -> Any:
    """Apply minimal safe preprocessing: gentle deskew (1–6°) and mild CLAHE contrast."""
    import cv2
    import numpy as np

    gray = cv2.cvtColor(arr_rgb, cv2.COLOR_RGB2GRAY)

    # Gentle deskew only for small tilts (avoids rotating tables or vertical graphics).
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) >= 100:
        angle = float(cv2.minAreaRect(coords)[-1])
        if angle < -45.0:
            angle = -(90.0 + angle)
        elif angle > 45.0:
            angle = 90.0 - angle
        else:
            angle = -angle
        if 1.0 <= abs(angle) <= 6.0:
            h, w = gray.shape[:2]
            mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
            gray = cv2.warpAffine(
                gray,
                mat,
                (w, h),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_REPLICATE,
            )

    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    return cv2.cvtColor(enhanced, cv2.COLOR_GRAY2RGB)


def maybe_enhance_header_roi(
    page_out: OcrPageOutput,
    pdf_bytes: bytes,
    engine: Any,
    roi_dpi: int = 300,
    box_thresh: float = 0.35,
) -> OcrPageOutput:
    """Re-OCR ONLY the triggered title-anchored header ROI at higher DPI with safe merge."""
    roi_norm = find_header_roi_trigger(page_out)
    if roi_norm is None or not page_out.width or not page_out.height:
        return page_out

    try:
        import numpy as np
        import pypdfium2 as pdfium
    except ImportError:
        return page_out

    t0 = time.perf_counter()
    scale = roi_dpi / 72.0
    pdf_doc = pdfium.PdfDocument(pdf_bytes)
    try:
        if len(pdf_doc) < 1:
            return page_out
        page = pdf_doc[0]
        try:
            bitmap = page.render(scale=scale)
            try:
                pil_img = bitmap.to_pil()
                full_arr = np.asarray(pil_img.convert("RGB"))
            finally:
                if hasattr(bitmap, "close"):
                    bitmap.close()
        finally:
            page.close()
    finally:
        pdf_doc.close()

    fh, fw = full_arr.shape[:2]
    y1 = max(0, int(roi_norm[1] * fh))
    y2 = min(fh, int(roi_norm[3] * fh))
    if y2 - y1 < 40:
        return page_out

    crop = preprocess_roi_image(full_arr[y1:y2, 0:fw])

    # Preserve RapidOCR's default det parameters across calls (update_params mutates state).
    prev_box_thresh = getattr(getattr(engine, "text_det", None), "box_thresh", None)
    try:
        res = engine(crop, box_thresh=box_thresh)
    except TypeError:
        res = engine(crop)
    finally:
        if prev_box_thresh is not None and hasattr(engine, "update_params"):
            try:
                engine.update_params(box_thresh=prev_box_thresh)
            except Exception:
                pass

    txts = list(getattr(res, "txts", None) or ())
    scores = list(getattr(res, "scores", None) or ())
    boxes = getattr(res, "boxes", None)
    if not txts:
        return page_out

    x_scale = float(page_out.width) / float(fw)
    y_scale = float(page_out.height) / float(fh)
    roi_blocks: list[OcrBlock] = []
    for i, raw_t in enumerate(txts):
        t = str(raw_t).strip()
        if not t:
            continue
        conf = max(0.0, min(1.0, float(scores[i]) if i < len(scores) else 0.0))
        if boxes is not None and i < len(boxes):
            pts = [(float(p[0]) * x_scale, (float(p[1]) + y1) * y_scale) for p in boxes[i]]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            bbox = (min(xs), min(ys), max(xs), max(ys))
            poly = [(round(p[0], 1), round(p[1], 1)) for p in pts]
        else:
            y_top = float(y1 * y_scale + i * 18)
            bbox = (0.0, y_top, float(page_out.width), y_top + 16)
            poly = None
        roi_blocks.append(
            OcrBlock(
                text=t,
                bbox=bbox,
                polygon=poly,
                confidence=round(conf, 4),
                page_number=page_out.page_number,
                line_number=i + 1,
                reading_order=i,
            )
        )

    roi_y1_orig = roi_norm[1] * page_out.height
    roi_y2_orig = roi_norm[3] * page_out.height
    orig_header = [
        b for b in page_out.blocks if b.bbox[1] >= roi_y1_orig - 8 and b.bbox[3] <= roi_y2_orig + 8
    ]
    outside_blocks = [
        b
        for b in page_out.blocks
        if not (b.bbox[1] >= roi_y1_orig - 8 and b.bbox[3] <= roi_y2_orig + 8)
    ]

    extra_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    total_ms = round((page_out.latency_ms or 0.0) + extra_ms, 2)

    # Strict non-regression gate: accept ROI ONLY if structurally more complete or higher conf.
    if _header_quality(roi_blocks) <= _header_quality(orig_header):
        return page_out.model_copy(update={"latency_ms": total_ms})

    merged = sorted(roi_blocks + outside_blocks, key=lambda b: (b.bbox[1], b.bbox[0]))
    reindexed = [
        b.model_copy(update={"reading_order": idx, "line_number": idx + 1})
        for idx, b in enumerate(merged)
    ]
    avg_conf = (
        round(sum(b.confidence for b in reindexed) / len(reindexed), 4) if reindexed else None
    )
    return page_out.model_copy(
        update={
            "blocks": reindexed,
            "text": "\n".join(b.text for b in reindexed),
            "avg_confidence": avg_conf,
            "latency_ms": total_ms,
        }
    )
