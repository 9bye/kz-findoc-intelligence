"""Application settings loaded from environment variables and .env file."""

from decimal import Decimal
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_OLLAMA_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
DEFAULT_OLLAMA_NUM_CTX = 6144


class Settings(BaseSettings):
    """Runtime configuration for extraction, validation, and guardrails."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "testing", "production"] = "development"
    llm_provider: Literal["local", "openai"] = "local"

    # Local inference via Ollama (4GB VRAM: qwen3:4b-instruct-2507-q4_K_M @ num_ctx=6144
    # runs 100% GPU with OLLAMA_FLASH_ATTENTION=1, OLLAMA_KV_CACHE_TYPE=q8_0,
    # OLLAMA_NUM_PARALLEL=1, and LLAMA_ARG_FIT_TARGET=256).
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = DEFAULT_OLLAMA_MODEL
    ollama_num_ctx: int = Field(default=DEFAULT_OLLAMA_NUM_CTX, ge=2048, le=32768)

    # Cloud OpenAI-compatible API (OpenAI or OpenRouter via openai_base_url)
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    api_timeout: int = Field(default=60, ge=5, le=300)
    default_vat_rate: Decimal = Decimal("0.12")
    math_tolerance: Decimal = Decimal("1.00")
    pii_masking_enabled: bool = True
    guardrails_enabled: bool = True

    # Phase 3: async database persistence & upload limits
    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/invoice_intelligence"
    )
    max_upload_bytes: int = Field(default=15 * 1024 * 1024, ge=1024)

    # Phase 4/5: optional local ONNX OCR fallback (install extra: ocr, ocr-dml, or ocr-cuda)
    ocr_enabled: bool = False
    ocr_dpi: int = Field(default=200, ge=100, le=400)
    ocr_lang: Literal["cyrillic", "eslav"] = "cyrillic"
    roi_ocr_enabled: bool = True
    ocr_device: Literal["auto", "cpu", "cuda", "dml"] = "auto"
    ocr_gpu_device_id: int = Field(default=0, ge=0, le=15)
    ocr_release_gpu_after_doc: bool = True
