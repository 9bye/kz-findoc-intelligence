"""Dual-provider LLM structured output extraction (Ollama local & OpenAI-compatible API)."""

import copy
import json
import re
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_fixed

from invoice_intelligence.config import Settings
from invoice_intelligence.pii import unmask_pii
from invoice_intelligence.schemas import Invoice

SYSTEM_PROMPT = (
    "You are a precise financial document extraction engine for Kazakhstan invoices (ЭСФ).\n"
    "Extract fields strictly according to the provided JSON Schema and return ONLY valid JSON.\n"
    "Rules:\n"
    "- Copy numbers, BIN/IIN, IBAN, and dates verbatim from the document.\n"
    "- Do NOT fix or recalculate arithmetic errors, VAT mismatches, or invalid dates.\n"
    "- Use ISO date format YYYY-MM-DD for all dates.\n"
    "- Map Russian labels explicitly (never leave present fields null):\n"
    "  * 'Дата выписки' -> invoice_date\n"
    "  * 'Дата поставки' -> delivery_date\n"
    "  * 'Срок оплаты' -> due_date\n"
    "  * 'Поставщик' -> supplier, 'Покупатель' -> buyer\n"
    "  * 'Подытог' -> subtotal, 'Итого к оплате' -> total_amount\n"
    "- Map VAT mode strictly (do NOT confuse 'НДС (0%)' with 'Без НДС'):\n"
    "  * 'НДС (12%)' -> 'standard_12'\n"
    "  * 'НДС (0%)' -> 'zero_0'\n"
    "  * 'Без НДС' -> 'exempt'\n"
    "- Extract EVERY row from the items table as a separate line_items entry; "
    "do NOT merge or drop rows even if descriptions repeat.\n"
    "- Preserve PII placeholders such as [KZ_BIN_IIN_1] or [KZ_IBAN_1] verbatim if present.\n"
)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)
_GPT4O_MINI_INPUT_USD_PER_1M = 0.15
_GPT4O_MINI_OUTPUT_USD_PER_1M = 0.60


class ExtractionResult(BaseModel):
    """Structured extraction output with provider telemetry and cost metadata."""

    invoice: Invoice
    provider: Literal["local", "openai"]
    model: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    attempts: int


_ROOT_FIELD_DESCRIPTIONS: dict[str, str] = {
    "delivery_date": "Дата поставки (YYYY-MM-DD) or null if absent",
    "due_date": "Срок оплаты (YYYY-MM-DD) or null if absent",
    "vat_mode": "standard_12 for НДС (12%), zero_0 for НДС (0%), exempt for Без НДС",
}


def build_extraction_schema(allow_pii_placeholders: bool = False) -> dict[str, Any]:
    """Build strict JSON Schema forcing explicit emission of every Invoice field."""
    schema = copy.deepcopy(Invoice.model_json_schema())
    defs = schema.get("$defs", {})

    # Require every field, forbid extra keys, and strip defaults so Ollama's
    # grammar-constrained decoding does not skip optional fields or default to null.
    object_schemas = [schema, *(obj for obj in defs.values() if isinstance(obj, dict))]
    for obj in object_schemas:
        props = obj.get("properties")
        if not isinstance(props, dict):
            continue
        obj["required"] = list(props.keys())
        obj["additionalProperties"] = False
        for prop in props.values():
            if isinstance(prop, dict):
                prop.pop("default", None)

    root_props = schema.get("properties", {})
    for field_name, desc in _ROOT_FIELD_DESCRIPTIONS.items():
        if isinstance(root_props.get(field_name), dict):
            root_props[field_name]["description"] = desc

    if allow_pii_placeholders:
        party_props = defs.get("Party", {}).get("properties", {})
        for field_name in ("bin_iin", "iban"):
            prop = party_props.get(field_name)
            if not isinstance(prop, dict):
                continue
            prop.pop("pattern", None)
            for branch in prop.get("anyOf", []):
                if isinstance(branch, dict):
                    branch.pop("pattern", None)
    return schema


def _extract_json_payload(raw_text: str) -> str:
    stripped = raw_text.strip()
    match = _CODE_FENCE_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def _is_retryable_error(exc: BaseException) -> bool:
    if isinstance(
        exc,
        (httpx.TimeoutException, httpx.ConnectError, json.JSONDecodeError, ValidationError),
    ):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return False


def _estimate_cost(
    provider: Literal["local", "openai"],
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    if provider == "local":
        return 0.0
    input_cost = (prompt_tokens / 1_000_000) * _GPT4O_MINI_INPUT_USD_PER_1M
    output_cost = (completion_tokens / 1_000_000) * _GPT4O_MINI_OUTPUT_USD_PER_1M
    return round(input_cost + output_cost, 6)


class LLMExtractor:
    """Extract structured Invoice objects via local Ollama or an OpenAI-compatible API."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.Client | None = None,
        max_attempts: int = 3,
        retry_wait_seconds: float = 1.0,
    ) -> None:
        self.settings = settings
        self._http_client = http_client
        self.max_attempts = max_attempts
        self.retry_wait_seconds = retry_wait_seconds

    def _call_ollama(
        self,
        client: httpx.Client,
        text: str,
        schema: dict[str, Any],
    ) -> tuple[str, int, int]:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": self.settings.ollama_model,
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Extract invoice JSON from:\n\n{text}"},
            ],
        }
        response = client.post(url, json=payload)
        response.raise_for_status()
        body = response.json()
        raw_content = body["message"]["content"]
        prompt_tokens = int(body.get("prompt_eval_count", 0))
        completion_tokens = int(body.get("eval_count", 0))
        return raw_content, prompt_tokens, completion_tokens

    def _call_openai(
        self,
        client: httpx.Client,
        text: str,
        schema: dict[str, Any],
    ) -> tuple[str, int, int]:
        url = f"{self.settings.openai_base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        schema_prompt = f"{SYSTEM_PROMPT}\nJSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"
        payload = {
            "model": self.settings.openai_model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": schema_prompt},
                {"role": "user", "content": f"Extract invoice JSON from:\n\n{text}"},
            ],
        }
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        body = response.json()
        raw_content = body["choices"][0]["message"]["content"]
        usage = body.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens", 0))
        completion_tokens = int(usage.get("completion_tokens", 0))
        return raw_content, prompt_tokens, completion_tokens

    def extract(
        self,
        text: str,
        redactions: dict[str, str] | None = None,
    ) -> ExtractionResult:
        """Run extraction with retries, unmask PII if needed, and strictly validate Invoice."""
        provider = self.settings.llm_provider
        if provider == "openai" and not self.settings.openai_api_key.strip():
            raise ValueError("OPENAI_API_KEY is required when llm_provider='openai'")

        model = self.settings.ollama_model if provider == "local" else self.settings.openai_model
        schema = build_extraction_schema(allow_pii_placeholders=bool(redactions))
        attempts = 0
        started = time.perf_counter()

        def _execute(client: httpx.Client) -> tuple[Invoice, int, int]:
            nonlocal attempts

            @retry(
                reraise=True,
                stop=stop_after_attempt(self.max_attempts),
                wait=wait_fixed(self.retry_wait_seconds),
                retry=retry_if_exception(_is_retryable_error),
            )
            def _single_attempt() -> tuple[Invoice, int, int]:
                nonlocal attempts
                attempts += 1
                if provider == "local":
                    raw_content, p_tokens, c_tokens = self._call_ollama(client, text, schema)
                else:
                    raw_content, p_tokens, c_tokens = self._call_openai(client, text, schema)
                cleaned = _extract_json_payload(raw_content)
                if redactions:
                    cleaned = unmask_pii(cleaned, redactions)
                # Ensure valid JSON syntax before Pydantic validation so malformed JSON retries.
                json.loads(cleaned)
                invoice = Invoice.model_validate_json(cleaned)
                return invoice, p_tokens, c_tokens

            return _single_attempt()

        if self._http_client is not None:
            invoice, prompt_tokens, completion_tokens = _execute(self._http_client)
        else:
            with httpx.Client(timeout=self.settings.api_timeout) as client:
                invoice, prompt_tokens, completion_tokens = _execute(client)

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return ExtractionResult(
            invoice=invoice,
            provider=provider,
            model=model,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=_estimate_cost(provider, prompt_tokens, completion_tokens),
            attempts=attempts,
        )
