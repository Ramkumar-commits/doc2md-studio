"""ReDoS-safe local PII and API secret redactor."""

from __future__ import annotations

import re

from doc2md_studio.models import RedactionConfig

# Bounded, linear-time regex patterns to avoid catastrophic backtracking.
_PEM_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]{1,40}PRIVATE KEY-----[\s\S]{1,8192}?-----END [A-Z0-9 ]{1,40}PRIVATE KEY-----"
)
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    _PEM_KEY_RE,
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,160}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,120}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,120}\b"),
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}\b")
_CARD_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_SSN_RE = re.compile(r"\b(?!000|666|9\d{2})(\d{3})-(?!00)(\d{2})-(?!0000)(\d{4})\b")
_IPV4_RE = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b"
)
_PHONE_RE = re.compile(
    r"(?<![\w-])(?<!\d )(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?|\d{2,4}[\s.-])\d{3,4}[\s.-]\d{4}(?!\w)(?!\d)(?! \d)"
)


def is_valid_luhn(digits: str) -> bool:
    """Validate a payment card number string using the Luhn checksum algorithm."""
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        num = ord(ch) - ord("0")
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def _replace_card(match: re.Match[str], counter: list[int]) -> str:
    raw = match.group(0)
    digits = "".join(ch for ch in raw if ch.isdigit())
    if is_valid_luhn(digits):
        counter[0] += 1
        return "[REDACTED_CARD]"
    return raw


def redact_pii(text: str, config: RedactionConfig) -> tuple[str, int]:
    """Apply enabled local redaction rules and return (redacted_text, replacement_count)."""
    if not text or not config.any_enabled():
        return text, 0

    total = 0
    result = text

    if config.redact_secrets:
        for pattern in _SECRET_PATTERNS:
            result, count = pattern.subn("[REDACTED_SECRET]", result)
            total += count

    if config.redact_cards:
        card_counter = [0]
        result = _CARD_CANDIDATE_RE.sub(lambda m: _replace_card(m, card_counter), result)
        total += card_counter[0]

    if config.redact_ssn:
        result, count = _SSN_RE.subn("[REDACTED_SSN]", result)
        total += count

    if config.redact_emails:
        result, count = _EMAIL_RE.subn("[REDACTED_EMAIL]", result)
        total += count

    if config.redact_ips:
        result, count = _IPV4_RE.subn("[REDACTED_IP]", result)
        total += count

    if config.redact_phones:
        result, count = _PHONE_RE.subn("[REDACTED_PHONE]", result)
        total += count

    return result, total
