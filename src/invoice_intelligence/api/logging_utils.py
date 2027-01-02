"""Structured JSON logging and X-Request-ID correlation context."""

from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._\-]{1,64}$")
_STRUCTURED_FIELDS = ("method", "path", "status_code", "duration_ms")


def sanitize_request_id(raw: str | None) -> str | None:
    """Allow short alphanumeric/dash request IDs from callers; reject unsafe values."""
    if not raw:
        return None
    stripped = raw.strip()
    if _SAFE_REQUEST_ID_RE.match(stripped):
        return stripped
    return None


class JsonLogFormatter(logging.Formatter):
    """Single-line JSON formatter with request_id correlation and no document payloads."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", request_id_ctx.get()),
            "message": record.getMessage(),
        }
        for key in _STRUCTURED_FIELDS:
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val
        if record.exc_info:
            payload["error_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Error"
        return json.dumps(payload, ensure_ascii=False)


def configure_structured_logging(enabled: bool = True) -> None:
    """Attach JsonLogFormatter to the invoice_intelligence logger without duplicating handlers."""
    if not enabled:
        return
    target = logging.getLogger("invoice_intelligence")
    if any(isinstance(h.formatter, JsonLogFormatter) for h in target.handlers):
        return
    if not target.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        target.addHandler(handler)
        target.propagate = False
    else:
        for handler in target.handlers:
            handler.setFormatter(JsonLogFormatter())
    if target.level == logging.NOTSET:
        target.setLevel(logging.INFO)
