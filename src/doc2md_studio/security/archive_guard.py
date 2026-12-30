"""Hardened in-memory ZIP reader defending against zip bombs, Zip Slip, and XXE."""

from __future__ import annotations

import zipfile
from pathlib import Path
from types import TracebackType
from typing import Any

from defusedxml import ElementTree as DefusedET
from defusedxml.common import DefusedXmlException

from doc2md_studio.exceptions import ConversionFailedError, SecurityViolationError

_CHUNK_SIZE = 65_536
_RATIO_THRESHOLD_BYTES = 1_048_576  # 1 MiB


def _validate_member_name(member_name: str) -> None:
    if "\x00" in member_name:
        raise SecurityViolationError("Archive entry name contains null byte.")
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or ":" in normalized:
        raise SecurityViolationError(f"Unsafe absolute archive member path: {member_name}")
    parts = [part for part in normalized.split("/") if part]
    if ".." in parts:
        raise SecurityViolationError(f"Zip Slip path traversal detected: {member_name}")


class SafeZipReader:
    """Context-managed in-memory ZIP reader with strict decompression budgets."""

    def __init__(
        self,
        archive_path: Path,
        *,
        max_entries: int = 2500,
        max_total_uncompressed: int = 150 * 1024 * 1024,
        max_single_entry: int = 50 * 1024 * 1024,
        max_ratio: float = 100.0,
    ) -> None:
        self._path = archive_path
        self._max_entries = max_entries
        self._max_total_uncompressed = max_total_uncompressed
        self._max_single_entry = max_single_entry
        self._max_ratio = max_ratio
        self._zip: zipfile.ZipFile | None = None
        self._entries: dict[str, zipfile.ZipInfo] = {}
        self._total_bytes_read = 0

    def __enter__(self) -> SafeZipReader:
        try:
            zf = zipfile.ZipFile(self._path, mode="r")
        except (zipfile.BadZipFile, OSError) as exc:
            raise ConversionFailedError(f"Invalid OOXML archive '{self._path.name}': {exc}") from exc

        infos = zf.infolist()
        if len(infos) > self._max_entries:
            zf.close()
            raise SecurityViolationError(
                f"Archive exceeds maximum entry count ({len(infos)} > {self._max_entries})."
            )

        entries: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            _validate_member_name(info.filename)
            if info.is_dir():
                continue
            entries[info.filename.replace("\\", "/")] = info

        self._zip = zf
        self._entries = entries
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._zip is not None:
            self._zip.close()
            self._zip = None

    def _require_open(self) -> zipfile.ZipFile:
        if self._zip is None:
            raise RuntimeError("SafeZipReader must be used inside a 'with' statement.")
        return self._zip

    def list_members(self) -> list[str]:
        """Return validated normalized file member names in archive order."""
        return list(self._entries.keys())

    def has_member(self, member_name: str) -> bool:
        """Return True if the normalized member exists in the archive."""
        return member_name.replace("\\", "/") in self._entries

    def read_bytes(self, member_name: str) -> bytes:
        """Stream-read a member into memory while enforcing byte and ratio caps."""
        zf = self._require_open()
        normalized = member_name.replace("\\", "/")
        _validate_member_name(normalized)

        info = self._entries.get(normalized)
        if info is None:
            raise ConversionFailedError(f"Missing required archive member: {normalized}")

        compress_size = max(info.compress_size, 1)
        chunks: list[bytes] = []
        entry_bytes = 0

        try:
            with zf.open(info, mode="r") as stream:
                while True:
                    chunk = stream.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    chunk_len = len(chunk)
                    entry_bytes += chunk_len
                    self._total_bytes_read += chunk_len

                    if entry_bytes > self._max_single_entry:
                        raise SecurityViolationError(
                            f"Archive member '{normalized}' exceeds single-entry limit "
                            f"({self._max_single_entry:,} bytes)."
                        )
                    if self._total_bytes_read > self._max_total_uncompressed:
                        raise SecurityViolationError(
                            f"Archive exceeds cumulative decompression budget "
                            f"({self._max_total_uncompressed:,} bytes)."
                        )
                    if entry_bytes > _RATIO_THRESHOLD_BYTES and (
                        entry_bytes / compress_size > self._max_ratio
                    ):
                        raise SecurityViolationError(
                            f"Suspicious compression ratio detected in '{normalized}' "
                            f"({entry_bytes / compress_size:.1f}x > {self._max_ratio:.1f}x)."
                        )
                    chunks.append(chunk)
        except zipfile.BadZipFile as exc:
            raise ConversionFailedError(
                f"Corrupted compressed stream in '{normalized}': {exc}"
            ) from exc

        return b"".join(chunks)

    def read_xml(self, member_name: str) -> Any:
        """Read and safely parse an XML member with DTD/entity/external access forbidden."""
        raw = self.read_bytes(member_name)
        try:
            return DefusedET.fromstring(
                raw,
                forbid_dtd=True,
                forbid_entities=True,
                forbid_external=True,
            )
        except DefusedXmlException as exc:
            raise SecurityViolationError(
                f"Blocked unsafe XML construct in '{member_name}': {exc}"
            ) from exc
        except DefusedET.ParseError as exc:
            raise ConversionFailedError(
                f"Malformed XML in '{member_name}': {exc}"
            ) from exc
