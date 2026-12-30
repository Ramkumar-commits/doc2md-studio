"""Content sanitization for prompt-injection Unicode and unsafe URI schemes."""

from __future__ import annotations

import re

# Zero-width, directional override/isolate, and BOM chars often abused in hidden prompt injection.
_DANGEROUS_UNICODE_PATTERN = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)

_ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https", "mailto"})
_SCHEME_PATTERN = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")
_EXCESS_BLANK_LINES = re.compile(r"\n{3,}")


def strip_dangerous_unicode(text: str) -> tuple[str, int]:
    """Remove zero-width, bidi-override, and unsafe C0 control characters."""
    cleaned, count = _DANGEROUS_UNICODE_PATTERN.subn("", text)
    return cleaned, count


def sanitize_url(url: str) -> str | None:
    """Allow safe web/mailto/relative URLs and reject executable or local file URIs."""
    stripped = _DANGEROUS_UNICODE_PATTERN.sub("", url).strip()
    if not stripped:
        return None
    # Strip ASCII whitespace inside scheme obfuscation attempts like "java\tscript:"
    compact_for_check = re.sub(r"\s+", "", stripped).lower()
    if compact_for_check.startswith(("#", "/", "./", "../")):
        return stripped

    match = _SCHEME_PATTERN.match(compact_for_check)
    if match is None:
        return stripped

    scheme = match.group(1).lower()
    if scheme in _ALLOWED_SCHEMES:
        return stripped
    return None


def normalize_markdown_whitespace(text: str) -> str:
    """Normalize line endings, strip trailing line whitespace, and collapse blank runs."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    joined = "\n".join(lines).strip()
    if not joined:
        return ""
    return _EXCESS_BLANK_LINES.sub("\n\n", joined) + "\n"
