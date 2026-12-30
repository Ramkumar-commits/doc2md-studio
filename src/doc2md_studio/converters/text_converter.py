"""Hardened converters for XML (defusedxml), JSON, TXT, MD, and LOG files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from defusedxml import ElementTree as DefusedET
from defusedxml.common import DefusedXmlException

from doc2md_studio.converters.base import BaseConverter
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.exceptions import ConversionFailedError, SecurityViolationError
from doc2md_studio.models import ConversionOptions


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _xml_to_markdown(elem: Any, depth: int = 0) -> list[str]:
    indent = "  " * depth
    tag = _local_name(elem.tag)
    attrs = " ".join(f"{k}={v}" for k, v in elem.attrib.items())
    label = f"**{tag}** ({attrs})" if attrs else f"**{tag}**"
    text = (elem.text or "").strip()
    children = list(elem)

    if not children:
        if text:
            return [f"{indent}- {label}: {text}"]
        return [f"{indent}- {label}"] if attrs else []

    lines = [f"{indent}- {label}: {text}" if text else f"{indent}- {label}"]
    for child in children:
        lines.extend(_xml_to_markdown(child, depth + 1))
    return lines


def _json_to_markdown(value: Any, depth: int = 0) -> list[str]:
    indent = "  " * depth
    if isinstance(value, dict):
        lines: list[str] = []
        for key, item in value.items():
            if item is None or item == "" or item == [] or item == {}:
                continue
            if isinstance(item, (dict, list)):
                lines.append(f"{indent}- **{key}:**")
                lines.extend(_json_to_markdown(item, depth + 1))
            else:
                lines.append(f"{indent}- **{key}:** {item}")
        return lines
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, (dict, list)):
                lines.extend(_json_to_markdown(item, depth))
            elif item is not None and item != "":
                lines.append(f"{indent}- {item}")
        return lines
    return [f"{indent}{value}"]


class XmlConverter(BaseConverter):
    """Safely parse XML with defusedxml and render a compact Markdown outline."""

    supported_extensions = (".xml",)
    format_label = "XML"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        try:
            raw_bytes = path.read_bytes()
        except OSError as exc:
            raise ConversionFailedError(f"Failed to read XML '{path.name}': {exc}") from exc

        baseline_tokens = estimate_tokens(raw_bytes.decode("utf-8", errors="replace"))
        if not raw_bytes.strip():
            return "", baseline_tokens, []

        try:
            root = DefusedET.fromstring(
                raw_bytes,
                forbid_dtd=True,
                forbid_entities=True,
                forbid_external=True,
            )
        except DefusedXmlException as exc:
            raise SecurityViolationError(
                f"Blocked unsafe XML construct in '{path.name}': {exc}"
            ) from exc
        except DefusedET.ParseError as exc:
            raise ConversionFailedError(f"Malformed XML in '{path.name}': {exc}") from exc

        lines = _xml_to_markdown(root)
        return "\n".join(lines), baseline_tokens, []


class JsonConverter(BaseConverter):
    """Convert JSON payloads into compact Markdown lists omitting empty noise keys."""

    supported_extensions = (".json",)
    format_label = "JSON"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        try:
            raw_text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ConversionFailedError(f"Failed to read JSON '{path.name}': {exc}") from exc

        baseline_tokens = estimate_tokens(raw_text)
        if not raw_text.strip():
            return "", baseline_tokens, []

        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ConversionFailedError(f"Invalid JSON in '{path.name}': {exc}") from exc

        lines = _json_to_markdown(payload)
        return "\n".join(lines), baseline_tokens, []


class PlainTextConverter(BaseConverter):
    """Normalize plain text, Markdown, and log files cleanly."""

    supported_extensions = (".txt", ".md", ".log")
    format_label = "TEXT"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        try:
            raw_text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ConversionFailedError(f"Failed to read text file '{path.name}': {exc}") from exc

        baseline_tokens = estimate_tokens(raw_text)
        return raw_text, baseline_tokens, []
