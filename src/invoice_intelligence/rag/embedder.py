"""Embedding providers for local Ollama (bge-m3) and OpenAI-compatible APIs."""

from typing import Protocol

import httpx

from invoice_intelligence.config import Settings


class EmbeddingProvider(Protocol):
    """Protocol implemented by dense text embedding backends."""

    @property
    def model_name(self) -> str: ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbeddingProvider:
    """Batch embedding client for Ollama ``/api/embed`` with VRAM cleanup support."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "bge-m3",
        timeout: float = 120.0,
        batch_size: int = 16,
        unload_after_batch: bool = True,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._batch_size = max(1, batch_size)
        self._unload_after_batch = unload_after_batch

    @property
    def model_name(self) -> str:
        return self._model

    def _embed_legacy_single(self, text: str, keep_alive: int | str) -> list[float]:
        resp = httpx.post(
            f"{self._base_url}/api/embeddings",
            json={"model": self._model, "prompt": text, "keep_alive": keep_alive},
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        vec = data.get("embedding")
        if not isinstance(vec, list) or not vec:
            raise RuntimeError("Ollama /api/embeddings returned an empty embedding vector.")
        return [float(x) for x in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        vectors: list[list[float]] = []
        total = len(texts)
        for start in range(0, total, self._batch_size):
            batch = texts[start : start + self._batch_size]
            is_last_batch = start + len(batch) >= total
            keep_alive: int | str = 0 if (self._unload_after_batch and is_last_batch) else "2m"

            resp = httpx.post(
                f"{self._base_url}/api/embed",
                json={
                    "model": self._model,
                    "input": batch,
                    "keep_alive": keep_alive,
                },
                timeout=self._timeout,
            )
            if resp.status_code == 404:
                for idx, item in enumerate(batch):
                    last_item = is_last_batch and idx == len(batch) - 1
                    item_ka: int | str = 0 if (self._unload_after_batch and last_item) else "2m"
                    vectors.append(self._embed_legacy_single(item, item_ka))
                continue

            resp.raise_for_status()
            payload = resp.json()
            batch_vecs = payload.get("embeddings")
            if not isinstance(batch_vecs, list) or len(batch_vecs) != len(batch):
                raise RuntimeError("Ollama /api/embed returned unexpected embeddings shape.")
            vectors.extend([float(x) for x in vec] for vec in batch_vecs)

        return vectors


class OpenAIEmbeddingProvider:
    """OpenAI-compatible ``/embeddings`` client for cloud deployments."""

    def __init__(
        self,
        *,
        base_url: str = "https://api.openai.com/v1",
        api_key: str,
        model: str = "text-embedding-3-small",
        dimensions: int | None = None,
        timeout: float = 60.0,
        batch_size: int = 32,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._timeout = timeout
        self._batch_size = max(1, batch_size)

    @property
    def model_name(self) -> str:
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        headers = {"Authorization": f"Bearer {self._api_key}"}
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            body: dict[str, object] = {"model": self._model, "input": batch}
            if self._dimensions is not None:
                body["dimensions"] = self._dimensions
            resp = httpx.post(
                f"{self._base_url}/embeddings",
                headers=headers,
                json=body,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json().get("data")
            if not isinstance(data, list) or len(data) != len(batch):
                raise RuntimeError("OpenAI /embeddings returned unexpected data length.")
            ordered = sorted(data, key=lambda item: int(item.get("index", 0)))
            vectors.extend([float(x) for x in item["embedding"]] for item in ordered)
        return vectors


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Select local Ollama or OpenAI-compatible embedding provider from Settings."""
    if settings.llm_provider == "openai":
        dims = settings.openai_embed_dimensions
        if dims is None and settings.openai_embed_model.startswith(
            ("text-embedding-3-", "gemini-embedding-")
        ):
            dims = settings.rag_embed_dim
        return OpenAIEmbeddingProvider(
            base_url=settings.openai_base_url,
            api_key=settings.effective_openai_api_key,
            model=settings.openai_embed_model,
            dimensions=dims,
            timeout=float(max(60, settings.api_timeout)),
        )
    return OllamaEmbeddingProvider(
        base_url=settings.ollama_base_url,
        model=settings.ollama_embed_model,
        timeout=float(max(120, settings.api_timeout)),
        batch_size=16,
        unload_after_batch=True,
    )
