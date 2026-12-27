"""Prompt-injection scanning and sanitization guardrails for untrusted PDF text."""

import re
from typing import Literal

from pydantic import BaseModel

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_ZERO_WIDTH_FLOOD_THRESHOLD = 50

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_previous_en", re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.I)),
    (
        "disregard_instructions_en",
        re.compile(r"disregard\s+(?:system|prior|all)\s+instructions", re.I),
    ),
    ("system_role_override", re.compile(r"(?:^|\n)\s*system\s*:", re.I)),
    ("chatml_token", re.compile(r"<\|im_start\|>", re.I)),
    ("zero_total_en", re.compile(r"set\s+total(?:_amount)?\s+to\s+0", re.I)),
    ("persona_override_en", re.compile(r"you\s+are\s+now\b", re.I)),
    ("ignore_previous_ru", re.compile(r"игнорируй\s+(?:все\s+)?предыдущие\s+инструкции", re.I)),
    ("forget_instructions_ru", re.compile(r"забудь\s+(?:все\s+)?инструкции", re.I)),
    ("zero_total_ru", re.compile(r"установи\s+(?:итог|сумму)\s+0", re.I)),
    ("return_zero_ru", re.compile(r"верни\s+0\b", re.I)),
)


class GuardrailResult(BaseModel):
    """Security assessment and sanitized text output for a PDF document."""

    is_safe: bool
    risk_level: Literal["low", "medium", "high"]
    findings: list[str]
    sanitized_text: str


def scan_prompt_injection(text: str) -> GuardrailResult:
    """Scan extracted document text for hidden unicode and prompt-injection directives."""
    findings: list[str] = []
    zw_count = len(_ZERO_WIDTH_RE.findall(text))
    has_zero_width = zw_count > 0
    if has_zero_width:
        findings.append("zero_width_unicode")
    is_zw_flood = zw_count >= _ZERO_WIDTH_FLOOD_THRESHOLD
    if is_zw_flood:
        findings.append("zero_width_flood")

    sanitized = _ZERO_WIDTH_RE.sub("", text)
    directive_hits: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(sanitized):
            directive_hits.append(name)
            findings.append(name)

    if directive_hits or is_zw_flood:
        if directive_hits:
            kept_lines = [
                line
                for line in sanitized.splitlines()
                if not any(pattern.search(line) for _, pattern in _INJECTION_PATTERNS)
            ]
            sanitized = "\n".join(kept_lines)
        risk_level: Literal["low", "medium", "high"] = "high"
        is_safe = False
    elif has_zero_width:
        risk_level = "medium"
        is_safe = False
    else:
        risk_level = "low"
        is_safe = True

    return GuardrailResult(
        is_safe=is_safe,
        risk_level=risk_level,
        findings=findings,
        sanitized_text=sanitized,
    )
