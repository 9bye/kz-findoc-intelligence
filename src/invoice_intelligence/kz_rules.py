"""Republic of Kazakhstan identifier validation and deterministic generators."""

import random
import re

_BIN_WEIGHTS_1 = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
_BIN_WEIGHTS_2 = (3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2)
_KZ_IBAN_PATTERN = re.compile(r"^KZ\d{2}[A-Z0-9]{16}$")
_KZ_BANK_CODES = ("KSNK", "HSBK", "KCJB", "TSES", "IRTY", "ATYN", "EURK", "NURK")


def compute_kz_bin_iin_check_digit(first_11: str) -> int | None:
    """Compute the 12th check digit for a Kazakhstan BIN/IIN using the mod-11 algorithm.

    Returns None when both weighting passes produce remainder 10 (invalid base).
    """
    if len(first_11) != 11 or not first_11.isdigit():
        return None
    digits = [int(ch) for ch in first_11]
    checksum = sum(d * w for d, w in zip(digits, _BIN_WEIGHTS_1, strict=True)) % 11
    if checksum == 10:
        checksum = sum(d * w for d, w in zip(digits, _BIN_WEIGHTS_2, strict=True)) % 11
    return None if checksum == 10 else checksum


def validate_kz_bin_iin(value: str) -> bool:
    """Return True if value is a 12-digit KZ BIN/IIN with a valid mod-11 check digit."""
    if len(value) != 12 or not value.isdigit():
        return False
    expected = compute_kz_bin_iin_check_digit(value[:11])
    return expected is not None and int(value[11]) == expected


def generate_valid_kz_bin_iin(rng: random.Random) -> str:
    """Generate a deterministic valid 12-digit Kazakhstan BIN/IIN."""
    while True:
        year = rng.randint(0, 26)
        month = rng.randint(1, 12)
        seq = rng.randint(4, 6)  # Typical BIN entity/resident marker digits
        tail = rng.randint(0, 99999)
        base = f"{year:02d}{month:02d}{seq}{tail:06d}"
        check = compute_kz_bin_iin_check_digit(base)
        if check is not None:
            return f"{base}{check}"


def _iban_to_int(iban: str) -> int:
    rearranged = iban[4:] + iban[:4]
    expanded = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearranged)
    return int(expanded)


def validate_kz_iban(value: str) -> bool:
    """Return True if value is a 20-char KZ IBAN passing ISO 13616 mod-97 validation."""
    normalized = value.replace(" ", "").upper()
    if not _KZ_IBAN_PATTERN.match(normalized):
        return False
    return _iban_to_int(normalized) % 97 == 1


def generate_valid_kz_iban(rng: random.Random) -> str:
    """Generate a deterministic valid 20-character Kazakhstan IBAN."""
    bank_code = rng.choice(_KZ_BANK_CODES)
    account = f"{rng.randint(0, 999_999_999_999):012d}"
    bban = f"{bank_code}{account}"
    remainder = _iban_to_int(f"KZ00{bban}") % 97
    check_digits = 98 - remainder
    return f"KZ{check_digits:02d}{bban}"
