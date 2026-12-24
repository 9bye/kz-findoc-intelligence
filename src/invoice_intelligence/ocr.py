"""Optional pluggable local CPU ONNX OCR fallback (RapidOCR + pypdfium2)."""

from typing import Literal, Protocol

OcrLang = Literal["cyrillic", "eslav"]


class OcrEngine(Protocol):
    """Protocol for page-level PDF OCR engines returning 1-based page_number -> text."""

    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
        """Run OCR strictly on the requested 1-based PDF pages."""
        ...


class RapidOcrEngine:
    """CPU-only ONNX OCR engine using pypdfium2 rendering and RapidOCR PP-OCRv5."""

    def __init__(self, dpi: int = 200, lang: OcrLang = "cyrillic") -> None:
        self.dpi = dpi
        self.lang = lang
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

    def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
        """Render only ``page_numbers`` (1-based) to images and extract text lines via RapidOCR."""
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
        outputs: dict[int, str] = {}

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

                result = engine(arr)
                lines = [
                    str(txt).strip()
                    for txt in (getattr(result, "txts", None) or ())
                    if str(txt).strip()
                ]
                outputs[page_num] = "\n".join(lines)
        finally:
            pdf_doc.close()

        return outputs
