"""Security hardening guards for filesystem access, archives, and content."""

from doc2md_studio.security.archive_guard import SafeZipReader
from doc2md_studio.security.content_guard import (
    normalize_markdown_whitespace,
    sanitize_url,
    strip_dangerous_unicode,
)
from doc2md_studio.security.fs_guard import (
    SUPPORTED_EXTENSIONS,
    atomic_write_contained,
    sanitize_output_filename,
    validate_input_file,
)

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "SafeZipReader",
    "atomic_write_contained",
    "normalize_markdown_whitespace",
    "sanitize_output_filename",
    "sanitize_url",
    "strip_dangerous_unicode",
    "validate_input_file",
]
