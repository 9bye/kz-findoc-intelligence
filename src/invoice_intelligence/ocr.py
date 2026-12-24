"""Optional pluggable local CPU ONNX OCR fallback (RapidOCR + pypdfium2)."""

import statistics
from typing import Literal, Protocol

from invoice_intelligence.parser import OcrBlock, OcrPageOutput

OcrLang = Literal["cyrillic", "eslav"]


class OcrEngine(Protocol):
    """Protocol for page-level PDF OCR engines returning 1-based page_number -> text."""

    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
        """Run OCR strictly on the requested 1-based PDF pages."""
        ...


def _poly_to_bbox(poly: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [pt[0] for pt in poly]
    ys = [pt[1] for pt in poly]
    return (min(xs), min(ys), max(xs), max(ys))


def _box_aspect_ratios(boxes_raw: object) -> list[float]:
    if boxes_raw is None:
        return []
    ratios: list[float] = []
    for box in boxes_raw:  # type: ignore[attr-defined]
        pts = [(float(p[0]), float(p[1])) for p in box]
        x1, y1, x2, y2 = _poly_to_bbox(pts)
        w = max(x2 - x1, 1.0)
        h = max(y2 - y1, 1.0)
        if max(w, h) >= 20.0:
            ratios.append(h / w)
    return ratios


def needs_quarter_turn(
    boxes_raw: object,
    min_boxes: int = 6,
    ratio_threshold: float = 1.35,
) -> bool:
    """Detect 90°/270°-rotated text pages via median bounding-box aspect ratio (h / w)."""
    ratios = _box_aspect_ratios(boxes_raw)
    if len(ratios) < min_boxes:
        return False
    return statistics.median(ratios) > ratio_threshold


def _split_band_into_columns(
    band_blocks: list[OcrBlock],
    page_width: float,
) -> list[OcrBlock] | None:
    """Split a multi-line band into left/right columns if a clean vertical gutter exists."""
    if len(band_blocks) < 6 or page_width <= 0:
        return None
    # Check candidate gutters near the middle of the page (35%–65% width).
    # Require >= 3 lines on each side and zero wide blocks crossing the gutter.
    best_x: float | None = None
    best_score = -1
    for pct in (0.42, 0.46, 0.50, 0.54, 0.58):
        cut_x = page_width * pct
        crossing = sum(
            1 for b in band_blocks if b.bbox[0] < cut_x - 10 and b.bbox[2] > cut_x + 10
        )
        if crossing > 0:
            continue
        left = [b for b in band_blocks if b.bbox[2] <= cut_x + 10]
        right = [b for b in band_blocks if b.bbox[0] >= cut_x - 10]
        if len(left) >= 3 and len(right) >= 3:
            # Verify both sides span multiple vertical lines (not just one split row).
            left_y_span = max(b.bbox[1] for b in left) - min(b.bbox[1] for b in left)
            right_y_span = max(b.bbox[1] for b in right) - min(b.bbox[1] for b in right)
            if left_y_span >= 40 and right_y_span >= 40:
                score = min(len(left), len(right))
                if score > best_score:
                    best_score = score
                    best_x = cut_x

    if best_x is None:
        return None
    left_col = sorted(
        (b for b in band_blocks if b.bbox[2] <= best_x + 10),
        key=lambda b: (b.bbox[1], b.bbox[0]),
    )
    right_col = sorted(
        (b for b in band_blocks if b.bbox[0] >= best_x - 10),
        key=lambda b: (b.bbox[1], b.bbox[0]),
    )
    return left_col + right_col


def order_ocr_blocks(blocks: list[OcrBlock], page_width: int | None = None) -> list[OcrBlock]:
    """Order OCR blocks top-to-bottom, separating clean 2-column bands (e.g. requisites)."""
    if not blocks:
        return []
    width = float(page_width or max(b.bbox[2] for b in blocks))
    by_y = sorted(blocks, key=lambda b: (b.bbox[1], b.bbox[0]))

    # Group blocks into contiguous vertical bands separated by larger gaps or full-width headers.
    heights = [max(b.bbox[3] - b.bbox[1], 1.0) for b in by_y]
    med_h = statistics.median(heights)
    band_gap = max(med_h * 1.4, 24.0)

    bands: list[list[OcrBlock]] = []
    current: list[OcrBlock] = [by_y[0]]
    max_y = by_y[0].bbox[3]
    for blk in by_y[1:]:
        is_wide = (blk.bbox[2] - blk.bbox[0]) > width * 0.65
        prev_was_wide = (current[-1].bbox[2] - current[-1].bbox[0]) > width * 0.65
        if blk.bbox[1] - max_y > band_gap or is_wide != prev_was_wide:
            bands.append(current)
            current = [blk]
            max_y = blk.bbox[3]
        else:
            current.append(blk)
            max_y = max(max_y, blk.bbox[3])
    bands.append(current)

    ordered: list[OcrBlock] = []
    for band in bands:
        col_split = _split_band_into_columns(band, width)
        if col_split is not None:
            ordered.extend(col_split)
        else:
            # Group blocks sharing approximately the same baseline and read left-to-right.
            line_tol = max(med_h * 0.55, 8.0)
            rows: list[list[OcrBlock]] = []
            for blk in band:
                yc = 0.5 * (blk.bbox[1] + blk.bbox[3])
                if rows and abs(yc - 0.5 * (rows[-1][0].bbox[1] + rows[-1][0].bbox[3])) <= line_tol:
                    rows[-1].append(blk)
                else:
                    rows.append([blk])
            for row in rows:
                ordered.extend(sorted(row, key=lambda b: b.bbox[0]))

    result: list[OcrBlock] = []
    for idx, blk in enumerate(ordered):
        result.append(blk.model_copy(update={"reading_order": idx, "line_number": idx + 1}))
    return result


def _extract_blocks(result: object, page_num: int) -> tuple[list[OcrBlock], float | None, float]:
    txts = list(getattr(result, "txts", None) or ())
    scores = list(getattr(result, "scores", None) or ())
    boxes = getattr(result, "boxes", None)
    elapse_s = float(getattr(result, "elapse", 0.0) or 0.0)

    blocks: list[OcrBlock] = []
    valid_scores: list[float] = []
    for i, raw_txt in enumerate(txts):
        txt = str(raw_txt).strip()
        if not txt:
            continue
        conf = float(scores[i]) if i < len(scores) else 0.0
        conf = max(0.0, min(1.0, conf))
        valid_scores.append(conf)
        if boxes is not None and i < len(boxes):
            poly = [(round(float(p[0]), 1), round(float(p[1]), 1)) for p in boxes[i]]
            bbox = _poly_to_bbox(poly)
        else:
            poly = None
            bbox = (0.0, float(i * 20), 0.0, float(i * 20 + 18))
        blocks.append(
            OcrBlock(
                text=txt,
                bbox=bbox,
                polygon=poly,
                confidence=round(conf, 4),
                page_number=page_num,
                line_number=len(blocks) + 1,
                reading_order=len(blocks),
            )
        )
    avg_conf = round(sum(valid_scores) / len(valid_scores), 4) if valid_scores else None
    return blocks, avg_conf, round(elapse_s * 1000.0, 2)


def _quality_score(boxes_raw: object, avg_conf: float | None, blocks: list[OcrBlock]) -> float:
    if not blocks or avg_conf is None:
        return 0.0
    ratios = _box_aspect_ratios(boxes_raw)
    if ratios and statistics.median(ratios) > 1.05:
        return avg_conf * sum(len(b.text) for b in blocks) * 0.25
    return avg_conf * sum(len(b.text) for b in blocks)


class RapidOcrEngine:
    """CPU-only ONNX OCR engine using pypdfium2 rendering and RapidOCR PP-OCRv5."""

    engine_name: str = "rapidocr_ppocrv5"

    def __init__(
        self,
        dpi: int = 200,
        lang: OcrLang = "cyrillic",
        auto_rotate: bool = True,
        roi_ocr_enabled: bool = True,
    ) -> None:
        self.dpi = dpi
        self.lang = lang
        self.auto_rotate = auto_rotate
        self.roi_ocr_enabled = roi_ocr_enabled
        self._engine = None

    def _get_engine(self):
        if self._engine is not None:
            return self._engine
        try:
            from rapidocr import EngineType, LangRec, ModelType, OCRVersion, RapidOCR
        except ImportError as exc:
            raise ImportError(
                "OCR dependencies are not installed. Install them with: uv sync --extra ocr"
            ) from exc

        lang_enum = LangRec.CYRILLIC if self.lang == "cyrillic" else LangRec.ESLAV
        self._engine = RapidOCR(
            params={
                "Det.engine_type": EngineType.ONNXRUNTIME,
                "Cls.engine_type": EngineType.ONNXRUNTIME,
                "Rec.engine_type": EngineType.ONNXRUNTIME,
                "Rec.lang_type": lang_enum,
                "Rec.ocr_version": OCRVersion.PPOCRV5,
                "Rec.model_type": ModelType.MOBILE,
                "Global.use_cls": True,
            }
        )
        return self._engine

    def ocr_pdf_pages_structured(
        self,
        pdf_bytes: bytes,
        page_numbers: list[int],
    ) -> dict[int, OcrPageOutput]:
        """Render only ``page_numbers`` (1-based), returning structured blocks and metadata."""
        if not page_numbers:
            return {}
        try:
            import numpy as np
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise ImportError(
                "OCR dependencies are not installed. Install them with: uv sync --extra ocr"
            ) from exc

        engine = self._get_engine()
        scale = self.dpi / 72.0
        outputs: dict[int, OcrPageOutput] = {}

        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        try:
            total = len(pdf_doc)
            for page_num in sorted(set(page_numbers)):
                if page_num < 1 or page_num > total:
                    continue
                page = pdf_doc[page_num - 1]
                try:
                    bitmap = page.render(scale=scale)
                    try:
                        pil_img = bitmap.to_pil()
                        arr = np.asarray(pil_img.convert("RGB"))
                    finally:
                        if hasattr(bitmap, "close"):
                            bitmap.close()
                finally:
                    page.close()

                height, width = int(arr.shape[0]), int(arr.shape[1])
                result = engine(arr)
                boxes_raw = getattr(result, "boxes", None)
                blocks, avg_conf, latency_ms = _extract_blocks(result, page_num)
                rotation_applied: Literal[0, 90, 180, 270] = 0

                if self.auto_rotate and needs_quarter_turn(boxes_raw):
                    best_q = _quality_score(boxes_raw, avg_conf, blocks)
                    for k, deg in ((1, 90), (3, 270)):
                        rot_arr = np.ascontiguousarray(np.rot90(arr, k=k))
                        rot_res = engine(rot_arr)
                        rot_boxes = getattr(rot_res, "boxes", None)
                        rot_blocks, rot_conf, rot_ms = _extract_blocks(rot_res, page_num)
                        latency_ms = round(latency_ms + rot_ms, 2)
                        rot_ratios = _box_aspect_ratios(rot_boxes)
                        if rot_ratios and statistics.median(rot_ratios) < 0.95:
                            cand_q = _quality_score(rot_boxes, rot_conf, rot_blocks)
                            if cand_q > best_q:
                                best_q = cand_q
                                blocks = rot_blocks
                                avg_conf = rot_conf
                                rotation_applied = deg  # type: ignore[assignment]
                                height, width = int(rot_arr.shape[0]), int(rot_arr.shape[1])

                ordered_blocks = order_ocr_blocks(blocks, page_width=width)
                page_out = OcrPageOutput(
                    page_number=page_num,
                    text="\n".join(b.text for b in ordered_blocks),
                    width=width,
                    height=height,
                    rotation_applied=rotation_applied,
                    blocks=ordered_blocks,
                    avg_confidence=avg_conf,
                    latency_ms=latency_ms,
                )

                # Targeted ROI Re-OCR strictly on Page 1 problematic headers.
                if self.roi_ocr_enabled and page_num == 1 and rotation_applied == 0:
                    from invoice_intelligence.roi_ocr import maybe_enhance_header_roi

                    page_out = maybe_enhance_header_roi(
                        page_out=page_out,
                        pdf_bytes=pdf_bytes,
                        engine=engine,
                    )

                outputs[page_num] = page_out
        finally:
            pdf_doc.close()

        return outputs

    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
        """Render only ``page_numbers`` (1-based) to images and extract text lines via RapidOCR."""
        structured = self.ocr_pdf_pages_structured(pdf_bytes, page_numbers)
        return {page_num: out.text for page_num, out in structured.items()}
