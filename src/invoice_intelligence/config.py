"""Application settings loaded from environment variables and .env file."""

from decimal import Decimal
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_OLLAMA_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
DEFAULT_OLLAMA_NUM_CTX = 6144
DEFAULT_OLLAMA_EMBED_MODEL = "bge-m3"
DEFAULT_RAG_EMBED_DIM = 1024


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

    # Cloud OpenAI-compatible API (OpenAI, OpenRouter, or Gemini OpenAI-compat)
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_fallback_models: str = ""
    openai_use_json_schema: bool = True
    json_logs_enabled: bool = True

    api_timeout: int = Field(default=60, ge=5, le=300)
    default_vat_rate: Decimal = Decimal("0.12")
    math_tolerance: Decimal = Decimal("0.05")
    pii_masking_enabled: bool = True
    guardrails_enabled: bool = True

    # Phase 3: async database persistence & upload limits
    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/invoice_intelligence"
    )
    max_upload_bytes: int = Field(default=15 * 1024 * 1024, ge=1024)
    max_upload_pages: int = Field(default=30, ge=1, le=500)

    # Phase 4/5: optional local ONNX OCR fallback (install extra: ocr, ocr-dml, or ocr-cuda)
    ocr_enabled: bool = False
    ocr_dpi: int = Field(default=200, ge=100, le=400)
    ocr_lang: Literal["cyrillic", "eslav"] = "cyrillic"
    roi_ocr_enabled: bool = True
    ocr_device: Literal["auto", "cpu", "cuda", "dml"] = "auto"
    ocr_gpu_device_id: int = Field(default=0, ge=0, le=15)
    ocr_release_gpu_after_doc: bool = True

    # Phase 7: local pgvector hybrid RAG & grounded contract Q&A
    rag_enabled: bool = True
    ollama_embed_model: str = DEFAULT_OLLAMA_EMBED_MODEL
    openai_embed_model: str = "text-embedding-3-small"
    openai_embed_dimensions: int | None = Field(default=None, ge=64, le=4096)
    rag_embed_dim: int = Field(default=DEFAULT_RAG_EMBED_DIM, ge=64, le=4096)
    rag_chunk_size: int = Field(default=1000, ge=200, le=4000)
    rag_chunk_overlap: int = Field(default=180, ge=0, le=1000)
    rag_top_k: int = Field(default=5, ge=1, le=20)

    # Phase 8: public demo & production API hardening
    rate_limit_enabled: bool = False
    rate_limit_uploads_per_hour: int = Field(default=10, ge=1, le=1000)
    rate_limit_qa_per_hour: int = Field(default=30, ge=1, le=5000)
    cors_origins: str = ""
    auto_run_migrations: bool = False
    enable_demo_seed_endpoint: bool = False

    @property
    def effective_openai_api_key(self) -> str:
        """Return OPENAI_API_KEY when set, falling back to GEMINI_API_KEY."""
        return self.openai_api_key.strip() or self.gemini_api_key.strip()

    @property
    def openai_model_candidates(self) -> list[str]:
        """Return primary OpenAI-compatible model followed by unique fallback models."""
        candidates: list[str] = []
        primary = self.openai_model.strip()
        if primary:
            candidates.append(primary)
        for raw in self.openai_fallback_models.split(","):
            model = raw.strip()
            if model and model not in candidates:
                candidates.append(model)
        return candidates
