"""Deterministic PII masking and restoration for Kazakhstan financial text."""

import re

from pydantic import BaseModel

_MASK_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "KZ_IBAN",
        re.compile(r"\b[KkКк][Zz]\d{2}(?:[A-Za-z0-9]{16}|(?:[\s\-][A-Za-z0-9]{4}){4})\b"),
    ),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "KZ_PHONE",
        re.compile(
            r"(?<!\d)(?:\+7|8)[\s\-]?"
            r"(?:\(?7\d{2}\)?[\s\-]?\d{3}|\(?7\d{3}\)?[\s\-]?\d{2})"
            r"[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)"
        ),
    ),
    ("KZ_BIN_IIN", re.compile(r"(?<!\d)(?:\d{12}|\d{6}[\s\-]\d{6})(?!\d)")),
)


class MaskingResult(BaseModel):
    """Result of replacing sensitive entities with reversible placeholders."""

    masked_text: str
    redactions: dict[str, str]
    counts: dict[str, int]


def _canonical_pii_key(label: str, original: str) -> str:
    if label == "KZ_IBAN":
        return re.sub(r"[\s\-]+", "", original).replace("к", "K").replace("К", "K").upper()
    if label == "KZ_BIN_IIN":
        return re.sub(r"[\s\-]+", "", original)
    return original


class PIIMasker:
    """Stateful PII masker that assigns consistent tokens across multiple pages."""

    def __init__(self) -> None:
        self.value_to_token: dict[str, str] = {}
        self.redactions: dict[str, str] = {}
        self.counts: dict[str, int] = {}

    def mask(self, text: str) -> MaskingResult:
        """Replace sensitive KZ entities while preserving numbering across calls."""
        masked = text
        for label, pattern in _MASK_RULES:

            def _replace(match: re.Match[str], _label: str = label) -> str:
                original = match.group(0)
                lookup = f"{_label}:{_canonical_pii_key(_label, original)}"
                if lookup in self.value_to_token:
                    return self.value_to_token[lookup]
                next_index = self.counts.get(_label, 0) + 1
                self.counts[_label] = next_index
                token = f"[{_label}_{next_index}]"
                self.value_to_token[lookup] = token
                self.redactions[token] = original
                return token

            masked = pattern.sub(_replace, masked)

        return MaskingResult(
            masked_text=masked,
            redactions=dict(self.redactions),
            counts=dict(self.counts),
        )


def mask_pii(text: str) -> MaskingResult:
    """Replace KZ IBANs, emails, KZ phone numbers, and 12-digit BIN/IINs with placeholders.

    Identical values within one document map to the same placeholder.
    """
    return PIIMasker().mask(text)


def unmask_pii(text: str, redactions: dict[str, str]) -> str:
    """Restore original sensitive values from placeholder mapping."""
    restored = text
    for token, original in redactions.items():
        restored = restored.replace(token, original)
    return restored
