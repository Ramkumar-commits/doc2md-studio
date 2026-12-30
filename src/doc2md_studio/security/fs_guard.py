"""Filesystem containment, magic-byte validation, and atomic output writes."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from doc2md_studio.exceptions import SecurityViolationError, UnsupportedFormatError

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pdf",
        ".docx",
        ".xlsx",
        ".pptx",
        ".html",
        ".htm",
        ".csv",
        ".tsv",
        ".json",
        ".xml",
        ".txt",
        ".md",
        ".log",
    }
)

_ZIP_EXTENSIONS: frozenset[str] = frozenset({".docx", ".xlsx", ".pptx"})
_ZIP_LOCAL_HEADER = b"PK\x03\x04"
_PDF_MAGIC = b"%PDF-"
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_WINDOWS_NAMES: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def _check_no_null_bytes(raw_path: str) -> None:
    if "\x00" in raw_path:
        raise SecurityViolationError("Path contains illegal null byte.")


def _check_magic_bytes(path: Path, suffix: str) -> None:
    try:
        with path.open("rb") as handle:
            header = handle.read(1024)
    except OSError as exc:
        raise SecurityViolationError(f"Unable to read file header for {path.name}: {exc}") from exc

    if suffix == ".pdf" and _PDF_MAGIC not in header:
        raise SecurityViolationError(
            f"File signature does not match .pdf format: {path.name}"
        )
    if suffix in _ZIP_EXTENSIONS and not header.startswith(_ZIP_LOCAL_HEADER):
        raise SecurityViolationError(
            f"File signature does not match OOXML archive format ({suffix}): {path.name}"
        )


def validate_input_file(path: Path, max_bytes: int = 50 * 1024 * 1024) -> Path:
    """Validate an input file before any parser touches it."""
    raw_str = str(path)
    _check_no_null_bytes(raw_str)

    if path.is_symlink():
        raise SecurityViolationError(f"Refusing to follow symlink input: {path}")

    resolved = path.resolve(strict=False)
    if not resolved.exists():
        raise SecurityViolationError(f"Input file does not exist: {path}")
    if not resolved.is_file():
        raise SecurityViolationError(f"Input path is not a regular file: {path}")

    suffix = resolved.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFormatError(f"Unsupported file extension: '{suffix or '(none)'}'")

    stat_info = resolved.stat()
    if stat_info.st_size > max_bytes:
        raise SecurityViolationError(
            f"File {resolved.name} exceeds maximum allowed size "
            f"({stat_info.st_size:,} > {max_bytes:,} bytes)."
        )

    if stat_info.st_size > 0 and (suffix == ".pdf" or suffix in _ZIP_EXTENSIONS):
        _check_magic_bytes(resolved, suffix)

    return resolved


def sanitize_output_filename(name: str, fallback: str = "output.md") -> str:
    """Return a safe single-component filename free of traversal or reserved names."""
    _check_no_null_bytes(name)
    cleaned = _INVALID_FILENAME_CHARS.sub("_", name).strip(" .")
    if not cleaned:
        cleaned = fallback

    stem = Path(cleaned).stem.upper()
    if stem in _RESERVED_WINDOWS_NAMES:
        cleaned = f"_{cleaned}"
    return cleaned


def atomic_write_contained(target_dir: Path, relative_name: str, content: str) -> Path:
    """Atomically write UTF-8 text ensuring destination stays strictly within target_dir."""
    _check_no_null_bytes(str(target_dir))
    _check_no_null_bytes(relative_name)

    rel_path = Path(relative_name)
    if rel_path.is_absolute() or ".." in rel_path.parts:
        raise SecurityViolationError(f"Blocked path traversal in output name: {relative_name}")

    resolved_root = target_dir.resolve(strict=False)
    resolved_root.mkdir(parents=True, exist_ok=True)

    destination = (resolved_root / rel_path).resolve(strict=False)
    if not destination.is_relative_to(resolved_root):
        raise SecurityViolationError(f"Output path escapes target directory: {relative_name}")
    if destination.exists() and destination.is_symlink():
        raise SecurityViolationError(f"Refusing to overwrite symlink destination: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True)

    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(destination.parent),
            prefix=".doc2md_",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_name = handle.name
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, destination)
        temp_name = None
    finally:
        if temp_name is not None:
            temp_path = Path(temp_name)
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)

    return destination
