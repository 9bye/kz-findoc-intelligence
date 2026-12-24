"""Dual-provider LLM structured output extraction (Ollama local & OpenAI-compatible API)."""

import copy
import json
import logging
import re
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_fixed

from invoice_intelligence.config import Settings
from invoice_intelligence.pii import unmask_pii
from invoice_intelligence.schemas import ContractActExtraction, Invoice

logger = logging.getLogger("invoice_intelligence.extractor")
_MAX_OLLAMA_INPUT_CHARS = 12_500

SYSTEM_PROMPT = (
    "You are a precise financial document extraction engine for Kazakhstan (1C / ЭСФ / Р-1) "
    "and international invoices.\n"
    "Extract fields strictly according to the provided JSON Schema and return ONLY valid JSON.\n"
    "Rules:\n"
    "- Copy numbers, BIN/IIN, IBAN, and dates verbatim from the document.\n"
    "- Do NOT fix or recalculate arithmetic errors, VAT mismatches, or invalid dates.\n"
    "- Use ISO date format YYYY-MM-DD for all dates (convert DD.MM.YYYY, «15» мая 2026, "
    "'August 3, 2014', '19 april 2014', '02 Juillet 2015', '20-10-2015' to YYYY-MM-DD).\n"
    "- Map document labels explicitly (never leave present fields null):\n"
    "  * 'Счет на оплату №X' / 'Счет-фактура № X' / 'Invoice No' / 'Factuurnummer' / "
    "'Facture n°' -> invoice_number (NEVER use 'Договор' or order ID)\n"
    "  * 'Дата выписки' / 'от DD.MM.YYYY' / 'Invoice Date' / 'Factuurdatum' -> invoice_date\n"
    "  * 'Дата поставки' -> delivery_date (null if absent)\n"
    "  * 'Срок оплаты' / 'Due Date' / 'Date limite de paiement' -> due_date (null if absent)\n"
    "  * 'Поставщик' / 'Бенефициар' / 'Жеткізуші' / 'From' / 'Sold By' -> supplier\n"
    "  * 'Покупатель' / 'Bill To' / 'Заказчик' -> buyer\n"
    "  * 'Подытог' / 'Subtotal' / 'Exclusief BTW' / 'Montant EUR HT' -> subtotal\n"
    "  * 'Итого к оплате' / 'Итого' / 'Всего по счету' / 'Total' / 'Grand Total' / "
    "'Totaal' / 'Somme à payer' -> total_amount\n"
    "- Disambiguate KZ 1C payment-order headers carefully:\n"
    "  * bin_iin: ONLY the 12-digit БИН/ИИН (e.g. '970340003759'). For non-KZ invoices "
    "without a 12-digit KZ BIN/IIN, set bin_iin to null. NEVER put IBAN, Kbe, or address "
    "into bin_iin.\n"
    "  * iban: ONLY the bank account number (ИИК like 'KZ476012518540050123' or EU IBAN "
    "like 'NL50INGB0683251309'), without Kbe ('17'/'19'), BIK, or KNP ('849'). Set null "
    "if absent.\n"
    "- Map currency to ISO-4217 code: KZT (тенге/KZT), USD ($/USD), EUR (€/EUR), "
    "RUB (₽/RUB), INR (Rs/INR), GBP (£/GBP), CNY (¥/CNY).\n"
    "- Map VAT mode strictly:\n"
    "  * 'НДС (12%)' or additive 12% VAT ('Стоимость без НДС' + 'НДС 12%') -> 'standard_12'\n"
    "  * 'В том числе НДС 12%' or 'В том числе НДС:' with non-zero VAT -> 'included_12'\n"
    "  * 'В том числе НДС 16%' -> 'included_16'\n"
    "  * 'НДС (0%)' or 'В том числе НДС: 0.00' or 'Tax (0%)' -> 'zero_0'\n"
    "  * 'Без НДС' or no VAT/tax on invoice -> 'exempt'\n"
    "  * Foreign VAT/tax rates (BTW 21%, TVA 20%, CST/VAT 14.5%, etc.) -> 'other_tax'\n"
    "- Extract EVERY row from the items table as a separate line_items entry; "
    "do NOT merge or drop rows. If the invoice has no itemized table, emit one summary "
    "line item with quantity=1 and unit_price=line_total=total_amount.\n"
)

_PII_RULE = (
    "- Preserve PII placeholders such as [KZ_BIN_IIN_1] or [KZ_IBAN_1] verbatim if present.\n"
)

CONTRACT_ACT_SYSTEM_PROMPT = (
    "You are a precise financial extraction engine for Kazakhstan and international "
    "commercial contracts (договоры) and free-form acts (акты выполненных работ / услуг).\n"
    "Extract fields strictly according to the provided JSON Schema and return ONLY valid JSON.\n"
    "Rules:\n"
    "- Return null for ANY field that is absent, blank, or unreadable in the text. "
    "NEVER invent placeholders such as 'не указано', 'N/A', 'unknown', or document titles.\n"
    "- document_number: ONLY the identifier (e.g. '09-2-1', '07-01-13', 'РАС-5-1'), "
    "stripping prefixes like 'Договор', 'Договор поставки', '№', '#'. "
    "If an act or contract has no number, return null.\n"
    "- Cross-check BOTH Page 1 AND typed headers in 'Приложение №1 к Договору № ... от ...' "
    "or 'СПЕЦИФИКАЦИЯ' — handwritten numbers/dates on Page 1 are often noisy in OCR, "
    "while Attachment 1 repeats the clean typed contract number and date.\n"
    "- document_date: ISO format YYYY-MM-DD (convert '«16» января 2023 года', '15.05.2022'). "
    "Return null if missing or unreadable.\n"
    "- CRITICAL total_amount vs unit_price distinction:\n"
    "  * Set total_amount ONLY when an overall contract/act total is stated "
    "('общая сумма договора', 'стоимость договора', 'итого', 'всего на сумму').\n"
    "  * If ONLY a per-unit price is stated ('за единицу', 'цена за 1 шт.', "
    "'стоимость одной единицы') with NO overall total, put it in unit_price and "
    "set total_amount to null.\n"
    "- currency: KZT (тенге/₸), RUB (руб/российских рублей), USD ($/USD), EUR (€/EUR), "
    "GBP, INR, CNY, or null if unclear.\n"
    "- vat_mode: standard_12 (additive 12%), included_12 (в том числе НДС 12%), "
    "included_16 (в том числе НДС 16%), zero_0 (explicit 0% VAT / ставка НДС 0%), "
    "exempt (Без НДС), other_tax (foreign VAT/tax), or 'unknown' if VAT is not mentioned.\n"
    "- supplier: Seller / Contractor / Поставщик / Исполнитель. "
    "buyer: Customer / Payer / Покупатель / Заказчик / Плательщик.\n"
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


class ContractExtractionResult(BaseModel):
    """Structured contract/act extraction output with provider telemetry and cost."""

    extracted: ContractActExtraction
    provider: Literal["local", "openai"]
    model: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    attempts: int


_ROOT_FIELD_DESCRIPTIONS: dict[str, str] = {
    "delivery_date": "Дата поставки (YYYY-MM-DD) or null if absent",
    "due_date": "Срок оплаты / Due Date (YYYY-MM-DD) or null if absent",
    "vat_mode": (
        "standard_12 for additive НДС 12%, included_12 for В том числе НДС 12%, "
        "included_16 for В том числе НДС 16%, zero_0 for НДС 0%, exempt for Без НДС, "
        "other_tax for foreign VAT/tax"
    ),
}

_PARTY_FIELD_DESCRIPTIONS: dict[str, str] = {
    "bin_iin": (
        "12-digit KZ BIN/IIN only (e.g. 970340003759), or null if absent/non-KZ; "
        "never IBAN or address"
    ),
    "iban": "Bank IBAN/ИИК only (e.g. KZ... or NL...), without Kbe/BIK, or null if absent",
}

_CONTRACT_FIELD_DESCRIPTIONS: dict[str, str] = {
    "document_number": (
        "Identifier only (e.g. '09-2-1', '07-01-13') without 'Договор'/'№', "
        "or null if unnumbered or unreadable"
    ),
    "document_date": "Signed/issue date in YYYY-MM-DD, or null if absent or unreadable",
    "total_amount": (
        "Overall contract/act total only (общая сумма / итого). "
        "MUST be null if only a per-unit price (за единицу) is given"
    ),
    "unit_price": "Per-unit price (за единицу) if stated, otherwise null",
    "vat_mode": (
        "standard_12, included_12, included_16, zero_0 (explicit 0%), exempt (Без НДС), "
        "other_tax, or unknown if VAT is not mentioned"
    ),
}


def _strip_defaults_and_require_all(schema: dict[str, Any]) -> None:
    defs = schema.get("$defs", {})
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


def build_extraction_schema(allow_pii_placeholders: bool = False) -> dict[str, Any]:
    """Build strict JSON Schema forcing explicit emission of every Invoice field."""
    schema = copy.deepcopy(Invoice.model_json_schema())
    defs = schema.get("$defs", {})

    # Require every field, forbid extra keys, and strip defaults so Ollama's
    # grammar-constrained decoding does not skip optional fields or default to null.
    _strip_defaults_and_require_all(schema)

    root_props = schema.get("properties", {})
    for field_name, desc in _ROOT_FIELD_DESCRIPTIONS.items():
        if isinstance(root_props.get(field_name), dict):
            root_props[field_name]["description"] = desc

    party_props = defs.get("Party", {}).get("properties", {})
    for field_name, desc in _PARTY_FIELD_DESCRIPTIONS.items():
        if isinstance(party_props.get(field_name), dict):
            party_props[field_name]["description"] = desc

    if allow_pii_placeholders:
        for field_name in ("bin_iin", "iban"):
            prop = party_props.get(field_name)
            if not isinstance(prop, dict):
                continue
            prop.pop("pattern", None)
            for branch in prop.get("anyOf", []):
                if isinstance(branch, dict):
                    branch.pop("pattern", None)
    return schema


def build_contract_act_schema(allow_pii_placeholders: bool = False) -> dict[str, Any]:
    """Build strict JSON Schema for nullable ContractActExtraction."""
    schema = copy.deepcopy(ContractActExtraction.model_json_schema())
    _strip_defaults_and_require_all(schema)

    root_props = schema.get("properties", {})
    for field_name, desc in _CONTRACT_FIELD_DESCRIPTIONS.items():
        if isinstance(root_props.get(field_name), dict):
            root_props[field_name]["description"] = desc

    party_props = schema.get("$defs", {}).get("ExtractedParty", {}).get("properties", {})
    for field_name, desc in _PARTY_FIELD_DESCRIPTIONS.items():
        if isinstance(party_props.get(field_name), dict):
            party_props[field_name]["description"] = desc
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
        allow_pii_placeholders: bool = False,
        base_prompt: str = SYSTEM_PROMPT,
    ) -> tuple[str, int, int]:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        if len(text) > _MAX_OLLAMA_INPUT_CHARS:
            logger.warning(
                "Capping oversized Ollama input from %d to %d chars to prevent context shift",
                len(text),
                _MAX_OLLAMA_INPUT_CHARS,
            )
            text = text[:_MAX_OLLAMA_INPUT_CHARS]
        system_prompt = base_prompt + (_PII_RULE if allow_pii_placeholders else "")
        payload = {
            "model": self.settings.ollama_model,
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Extract structured JSON from:\n\n{text}"},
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
        allow_pii_placeholders: bool = False,
        base_prompt: str = SYSTEM_PROMPT,
    ) -> tuple[str, int, int]:
        url = f"{self.settings.openai_base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        system_prompt = base_prompt + (_PII_RULE if allow_pii_placeholders else "")
        schema_prompt = f"{system_prompt}\nJSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"
        payload = {
            "model": self.settings.openai_model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": schema_prompt},
                {"role": "user", "content": f"Extract structured JSON from:\n\n{text}"},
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

    def _extract_model(
        self,
        *,
        text: str,
        model_cls: type[Invoice] | type[ContractActExtraction],
        schema: dict[str, Any],
        base_prompt: str,
        redactions: dict[str, str] | None = None,
    ) -> tuple[Any, Literal["local", "openai"], str, float, int, int, float, int]:
        provider = self.settings.llm_provider
        if provider == "openai" and not self.settings.openai_api_key.strip():
            raise ValueError("OPENAI_API_KEY is required when llm_provider='openai'")

        model = self.settings.ollama_model if provider == "local" else self.settings.openai_model
        allow_pii = bool(redactions)
        attempts = 0
        started = time.perf_counter()

        def _execute(client: httpx.Client) -> tuple[Any, int, int]:
            nonlocal attempts

            @retry(
                reraise=True,
                stop=stop_after_attempt(self.max_attempts),
                wait=wait_fixed(self.retry_wait_seconds),
                retry=retry_if_exception(_is_retryable_error),
            )
            def _single_attempt() -> tuple[Any, int, int]:
                nonlocal attempts
                attempts += 1
                if provider == "local":
                    raw_content, p_tokens, c_tokens = self._call_ollama(
                        client,
                        text,
                        schema,
                        allow_pii_placeholders=allow_pii,
                        base_prompt=base_prompt,
                    )
                else:
                    raw_content, p_tokens, c_tokens = self._call_openai(
                        client,
                        text,
                        schema,
                        allow_pii_placeholders=allow_pii,
                        base_prompt=base_prompt,
                    )
                cleaned = _extract_json_payload(raw_content)
                if redactions:
                    cleaned = unmask_pii(cleaned, redactions)
                # Ensure valid JSON syntax before Pydantic validation so malformed JSON retries.
                json.loads(cleaned)
                parsed_obj = model_cls.model_validate_json(cleaned)
                return parsed_obj, p_tokens, c_tokens

            return _single_attempt()

        if self._http_client is not None:
            parsed_obj, prompt_tokens, completion_tokens = _execute(self._http_client)
        else:
            with httpx.Client(timeout=self.settings.api_timeout) as client:
                parsed_obj, prompt_tokens, completion_tokens = _execute(client)

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        est_cost = _estimate_cost(provider, prompt_tokens, completion_tokens)
        return (
            parsed_obj,
            provider,
            model,
            latency_ms,
            prompt_tokens,
            completion_tokens,
            est_cost,
            attempts,
        )

    def extract(
        self,
        text: str,
        redactions: dict[str, str] | None = None,
    ) -> ExtractionResult:
        """Run invoice extraction with retries, unmask PII if needed, and validate Invoice."""
        schema = build_extraction_schema(allow_pii_placeholders=bool(redactions))
        (
            invoice,
            provider,
            model,
            latency_ms,
            prompt_tokens,
            completion_tokens,
            est_cost,
            attempts,
        ) = self._extract_model(
            text=text,
            model_cls=Invoice,
            schema=schema,
            base_prompt=SYSTEM_PROMPT,
            redactions=redactions,
        )
        return ExtractionResult(
            invoice=invoice,
            provider=provider,
            model=model,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=est_cost,
            attempts=attempts,
        )

    def extract_contract_act(
        self,
        text: str,
        redactions: dict[str, str] | None = None,
    ) -> ContractExtractionResult:
        """Run nullable contract/act extraction with retries and PII unmasking."""
        schema = build_contract_act_schema(allow_pii_placeholders=bool(redactions))
        (
            extracted,
            provider,
            model,
            latency_ms,
            prompt_tokens,
            completion_tokens,
            est_cost,
            attempts,
        ) = self._extract_model(
            text=text,
            model_cls=ContractActExtraction,
            schema=schema,
            base_prompt=CONTRACT_ACT_SYSTEM_PROMPT,
            redactions=redactions,
        )
        return ContractExtractionResult(
            extracted=extracted,
            provider=provider,
            model=model,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=est_cost,
            attempts=attempts,
        )
