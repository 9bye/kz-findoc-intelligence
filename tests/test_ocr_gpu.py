"""Unit tests for GPU/CPU OCR provider resolution, RapidOCR params, and VRAM release."""

import pytest

from invoice_intelligence.config import Settings
from invoice_intelligence.ocr import (
    RapidOcrEngine,
    build_rapidocr_params,
    resolve_ocr_provider,
)


def test_resolve_ocr_provider_auto_and_explicit_fallbacks() -> None:
    cpu_only = ["AzureExecutionProvider", "CPUExecutionProvider"]
    dml_only = ["DmlExecutionProvider", "CPUExecutionProvider"]
    cuda_and_dml = ["CUDAExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider"]

    assert resolve_ocr_provider("cpu", cuda_and_dml) == "cpu"
    assert resolve_ocr_provider("auto", cpu_only) == "cpu"
    assert resolve_ocr_provider("auto", dml_only) == "dml"
    assert resolve_ocr_provider("auto", cuda_and_dml) == "cuda"

    assert resolve_ocr_provider("dml", dml_only) == "dml"
    assert resolve_ocr_provider("dml", cpu_only) == "cpu"
    assert resolve_ocr_provider("cuda", cuda_and_dml) == "cuda"
    assert resolve_ocr_provider("cuda", dml_only) == "cpu"


def test_build_rapidocr_params_per_device() -> None:
    rapidocr_mod = pytest.importorskip("rapidocr")
    if not hasattr(rapidocr_mod, "EngineType"):
        pytest.skip("rapidocr is not installed (empty namespace directory)")
    cpu_params = build_rapidocr_params("cyrillic", "cpu", gpu_device_id=0)
    assert "EngineConfig.onnxruntime.use_cuda" not in cpu_params
    assert "EngineConfig.onnxruntime.use_dml" not in cpu_params

    dml_params = build_rapidocr_params("cyrillic", "dml", gpu_device_id=1)
    assert dml_params["EngineConfig.onnxruntime.use_dml"] is True
    assert dml_params["EngineConfig.onnxruntime.dml_ep_cfg"] == {"device_id": 1}
    assert "EngineConfig.onnxruntime.use_cuda" not in dml_params

    cuda_params = build_rapidocr_params("eslav", "cuda", gpu_device_id=0)
    assert cuda_params["EngineConfig.onnxruntime.use_cuda"] is True
    assert cuda_params["EngineConfig.onnxruntime.cuda_ep_cfg"] == {
        "device_id": 0,
        "arena_extend_strategy": "kSameAsRequested",
        "cudnn_conv_algo_search": "HEURISTIC",
        "do_copy_in_default_stream": True,
    }


def test_rapidocr_engine_release_and_settings_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.ocr_device == "auto"
    assert settings.ocr_gpu_device_id == 0
    assert settings.ocr_release_gpu_after_doc is True

    engine = RapidOcrEngine(device="dml", gpu_device_id=0, release_gpu_after_doc=True)
    engine._engine = object()
    engine.release()
    assert engine._engine is None


def test_rapidocr_dml_ep_cfg_returns_plain_dict() -> None:
    pytest.importorskip("omegaconf")
    pytest.importorskip("rapidocr")
    from omegaconf import OmegaConf
    from rapidocr.inference_engine.onnxruntime.provider_config import ProviderConfig

    from invoice_intelligence.ocr import _patch_rapidocr_dml_dict_config

    _patch_rapidocr_dml_dict_config()
    cfg = OmegaConf.create(
        {
            "use_dml": True,
            "dml_ep_cfg": {"device_id": 0},
            "cpu_ep_cfg": {"arena_extend_strategy": "kSameAsRequested"},
        }
    )
    ep_list = ProviderConfig(cfg).get_ep_list()
    assert ep_list[0][0] == "DmlExecutionProvider"
    assert type(ep_list[0][1]) is dict
    assert ep_list[0][1] == {"device_id": 0}


def test_rapidocr_uses_gpu_and_subprocess_isolation(monkeypatch) -> None:
    from invoice_intelligence.parser import OcrPageOutput

    monkeypatch.setattr(
        "invoice_intelligence.ocr.resolve_ocr_provider",
        lambda requested="auto", available_providers=None: "dml"
        if requested in ("auto", "dml")
        else "cpu",
    )
    gpu_eng = RapidOcrEngine(device="auto", release_gpu_after_doc=True)
    cpu_eng = RapidOcrEngine(device="cpu", release_gpu_after_doc=True)
    assert gpu_eng.uses_gpu is True
    assert cpu_eng.uses_gpu is False

    called: list[tuple[list[int], str]] = []

    def fake_sub(pdf_bytes: bytes, page_numbers: list[int], resolved: str):
        called.append((page_numbers, resolved))
        return {
            1: OcrPageOutput(
                page_number=1, text="Тест", width=100, height=100, avg_confidence=0.99
            )
        }

    monkeypatch.setattr(gpu_eng, "_run_in_subprocess", fake_sub)
    out = gpu_eng.ocr_pdf_pages_structured(b"%PDF-1.4", [1])
    assert called == [([1], "dml")]
    assert gpu_eng.engine_name == "rapidocr_ppocrv5_dml"
    assert out[1].text == "Тест"


def test_pipeline_unloads_ollama_only_for_scanned_pdf_with_gpu_ocr(monkeypatch) -> None:
    from datetime import date
    from decimal import Decimal

    from invoice_intelligence.extractor import ExtractionResult, LLMExtractor
    from invoice_intelligence.parser import ParsedDocument, ParsedPage
    from invoice_intelligence.pipeline import InvoicePipeline
    from invoice_intelligence.schemas import Invoice, LineItem, Party

    unload_calls: list[str] = []
    monkeypatch.setattr(
        "invoice_intelligence.pipeline._unload_local_ollama_best_effort",
        lambda settings: unload_calls.append(settings.ollama_model),
    )
    monkeypatch.setattr(
        "invoice_intelligence.pipeline.apply_ocr_to_parsed",
        lambda parsed, raw_bytes, engine: parsed.model_copy(
            update={"is_scanned_likely": False, "text": "Счет на оплату №1", "ocr_applied": True}
        ),
    )

    class _FakeGpuOcr:
        uses_gpu = True
        engine_name = "rapidocr_ppocrv5_dml"
        dpi = 200
        lang = "cyrillic"

        def ocr_pdf_pages(self, pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
            return {p: "text" for p in page_numbers}

    inv = Invoice(
        invoice_number="1",
        invoice_date=date(2026, 1, 15),
        currency="KZT",
        supplier=Party(name="ТОО Поставщик", bin_iin="970340003759"),
        buyer=Party(name="ТОО Покупатель", bin_iin="240240024022"),
        line_items=[
            LineItem(
                description="Услуга",
                quantity=Decimal("1"),
                unit_price=Decimal("100"),
                line_total=Decimal("100"),
            )
        ],
        subtotal=Decimal("100"),
        vat_mode="exempt",
        vat_amount=Decimal("0"),
        total_amount=Decimal("100"),
    )
    settings = Settings(_env_file=None, llm_provider="local", ocr_release_gpu_after_doc=True)
    extractor = LLMExtractor(settings=settings)
    monkeypatch.setattr(
        extractor,
        "extract",
        lambda text, redactions=None: ExtractionResult(
            invoice=inv,
            provider="local",
            model=settings.ollama_model,
            latency_ms=10.0,
            prompt_tokens=10,
            completion_tokens=10,
            estimated_cost_usd=0.0,
            attempts=1,
        ),
    )
    pipe = InvoicePipeline(settings=settings, extractor=extractor, ocr_engine=_FakeGpuOcr())

    # 1. Native text PDF -> MUST NOT unload Ollama
    native = ParsedDocument(
        filename="native.pdf",
        sha256="a" * 64,
        page_count=1,
        text="Счет на оплату № 1 от 15.01.2026 на сумму 100 KZT",
        is_scanned_likely=False,
        pages=[
            ParsedPage(
                page_number=1,
                text="Счет на оплату № 1 от 15.01.2026 на сумму 100 KZT",
                char_count=49,
                is_scanned_likely=False,
            )
        ],
        scanned_page_numbers=[],
    )
    monkeypatch.setattr("invoice_intelligence.pipeline.parse_pdf", lambda *a, **k: native)
    pipe.process_pdf(b"%PDF-native")
    assert unload_calls == []

    # 2. Scanned PDF -> MUST unload Ollama before GPU OCR
    scan = ParsedDocument(
        filename="scan.pdf",
        sha256="b" * 64,
        page_count=1,
        text="",
        is_scanned_likely=True,
        pages=[ParsedPage(page_number=1, text="", char_count=0, is_scanned_likely=True)],
        scanned_page_numbers=[1],
    )
    monkeypatch.setattr("invoice_intelligence.pipeline.parse_pdf", lambda *a, **k: scan)
    pipe.process_pdf(b"%PDF-scan")
    assert unload_calls == [settings.ollama_model]
