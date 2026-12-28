"""Typed synchronous HTTP client for the kz-findoc-intelligence FastAPI service."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx


class ApiClientError(RuntimeError):
    """Sanitized error raised when the backend API returns a non-2xx response."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"API error {status_code}: {detail}")


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
        if isinstance(payload, dict) and "detail" in payload:
            return str(payload["detail"])
    except Exception:
        pass
    text = (response.text or "").strip()
    return text[:300] if text else response.reason_phrase or "Request failed."


class ApiClient:
    """Thin wrapper over httpx.Client supporting dependency injection for tests."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        *,
        timeout: float = 180.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(base_url=self.base_url, timeout=timeout)

    def __enter__(self) -> "ApiClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx.Client if owned by this wrapper."""
        if self._owns_client:
            self._client.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = path if self._owns_client else f"{self.base_url}{path}"
        if not self._owns_client:
            # TestClient/injected httpx.Client may already carry a base_url.
            url = path
        try:
            response = self._client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiClientError(0, f"Connection failed: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            raise ApiClientError(response.status_code, _extract_error_detail(response))
        return response.json()

    def health(self) -> dict[str, Any]:
        return dict(self._request("GET", "/health"))

    def upload_document(
        self,
        pdf_bytes: bytes,
        filename: str,
        *,
        sync: bool = True,
        retry: bool = False,
        force_reprocess: bool = False,
    ) -> dict[str, Any]:
        params = {
            "sync": str(sync).lower(),
            "retry": str(retry).lower(),
            "force_reprocess": str(force_reprocess).lower(),
        }
        files = {"file": (filename, pdf_bytes, "application/pdf")}
        return dict(self._request("POST", "/documents", params=params, files=files))

    def list_documents(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        status: str | None = None,
        review_status: str | None = None,
        document_type: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if status:
            params["status"] = status
        if review_status:
            params["review_status"] = review_status
        if document_type:
            params["document_type"] = document_type
        return dict(self._request("GET", "/documents", params=params))

    def get_document(self, document_id: str) -> dict[str, Any]:
        return dict(self._request("GET", f"/documents/{document_id}"))

    def get_report(self, document_id: str) -> dict[str, Any]:
        return dict(self._request("GET", f"/documents/{document_id}/report"))

    def submit_review(
        self,
        document_id: str,
        *,
        decision: str,
        reviewer: str,
        notes: str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "decision": decision,
            "reviewer": reviewer,
        }
        if notes is not None:
            body["notes"] = notes
        if overrides is not None:
            body["overrides"] = _json_safe(overrides)
        return dict(self._request("PATCH", f"/documents/{document_id}/review", json=body))

    def get_metrics_summary(self) -> dict[str, Any]:
        return dict(self._request("GET", "/metrics/summary"))

    def get_document_chunks(self, document_id: str) -> dict[str, Any]:
        return dict(self._request("GET", f"/documents/{document_id}/chunks"))

    def ask_document_qa(
        self,
        document_id: str,
        question: str,
        *,
        top_k: int = 5,
    ) -> dict[str, Any]:
        body = {"question": question, "top_k": top_k}
        return dict(self._request("POST", f"/documents/{document_id}/qa", json=body))
