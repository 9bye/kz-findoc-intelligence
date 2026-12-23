"""Deterministic PII masking and restoration for Kazakhstan financial text."""

import re

from pydantic import BaseModel

_MASK_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("KZ_IBAN", re.compile(r"\bKZ\d{2}[A-Z0-9]{16}\b")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "KZ_PHONE",
        re.compile(r"(?<!\d)(?:\+7|8)[\s\-]?\(?7\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)"),
    ),
    ("KZ_BIN_IIN", re.compile(r"(?<!\d)\d{12}(?!\d)")),
)


class MaskingResult(BaseModel):
    """Result of replacing sensitive entities with reversible placeholders."""

    masked_text: str
    redactions: dict[str, str]
    counts: dict[str, int]


def mask_pii(text: str) -> MaskingResult:
    """Replace KZ IBANs, emails, KZ phone numbers, and 12-digit BIN/IINs with placeholders.

    Identical values within one document map to the same placeholder.
    """
    value_to_token: dict[str, str] = {}
    redactions: dict[str, str] = {}
    counts: dict[str, int] = {}
    masked = text

    for label, pattern in _MASK_RULES:
        def _replace(match: re.Match[str], _label: str = label) -> str:
            original = match.group(0)
            if original in value_to_token:
                return value_to_token[original]
            next_index = counts.get(_label, 0) + 1
            counts[_label] = next_index
            token = f"[{_label}_{next_index}]"
            value_to_token[original] = token
            redactions[token] = original
            return token

        masked = pattern.sub(_replace, masked)

    return MaskingResult(masked_text=masked, redactions=redactions, counts=counts)


def unmask_pii(text: str, redactions: dict[str, str]) -> str:
    """Restore original sensitive values from placeholder mapping."""
    restored = text
    for token, original in redactions.items():
        restored = restored.replace(token, original)
    return restored
