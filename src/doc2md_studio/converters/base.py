"""Base converter protocol and shared GFM Markdown table renderer."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from doc2md_studio.models import ConversionOptions


def _escape_cell(value: str) -> str:
    cleaned = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    cleaned = cleaned.replace("\n", " <br> ")
    cleaned = cleaned.replace("|", r"\|")
    return " ".join(cleaned.split())


def render_markdown_table(rows: list[list[str]], prune_empty: bool = True) -> str:
    """Render a rectangular grid of strings as a clean GFM Markdown table."""
    if not rows:
        return ""

    max_cols = max((len(row) for row in rows), default=0)
    if max_cols == 0:
        return ""

    padded: list[list[str]] = [
        [_escape_cell(cell) for cell in row] + [""] * (max_cols - len(row))
        for row in rows
    ]

    if prune_empty:
        padded = [row for row in padded if any(cell for cell in row)]
        if not padded:
            return ""
        keep_cols = [
            col_idx
            for col_idx in range(max_cols)
            if any(row[col_idx] for row in padded)
        ]
        if not keep_cols:
            return ""
        padded = [[row[col_idx] for col_idx in keep_cols] for row in padded]

    col_count = len(padded[0])
    header = padded[0]
    separator = ["---"] * col_count
    body = padded[1:]

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    for row in body:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


class BaseConverter(ABC):
    """Abstract base class for all local document-to-Markdown converters."""

    supported_extensions: tuple[str, ...]
    format_label: str

    @abstractmethod
    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        """Convert path into Markdown.

        Returns:
            Tuple of ``(markdown_text, baseline_token_estimate, warnings)``.
        """
