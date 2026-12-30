"""CSV and TSV tabular converter producing pruned GFM Markdown tables."""

from __future__ import annotations

import csv
from pathlib import Path

from doc2md_studio.converters.base import BaseConverter, render_markdown_table
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.exceptions import ConversionFailedError
from doc2md_studio.models import ConversionOptions

_MAX_ROWS = 10_000


def _read_text_with_fallback(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class TabularConverter(BaseConverter):
    """Convert CSV/TSV datasets to compact Markdown tables."""

    supported_extensions = (".csv", ".tsv")
    format_label = "CSV/TSV"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        warnings: list[str] = []
        try:
            raw_text = _read_text_with_fallback(path)
        except OSError as exc:
            raise ConversionFailedError(f"Failed to read tabular file '{path.name}': {exc}") from exc

        baseline_tokens = estimate_tokens(raw_text)
        if not raw_text.strip():
            return "", baseline_tokens, []

        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        if path.suffix.lower() == ".csv":
            sample = raw_text[:4096]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                delimiter = dialect.delimiter
            except csv.Error:
                delimiter = ","

        rows: list[list[str]] = []
        reader = csv.reader(raw_text.splitlines(), delimiter=delimiter)
        for idx, row in enumerate(reader, start=1):
            if idx > _MAX_ROWS:
                warnings.append(f"Truncated CSV/TSV output at {_MAX_ROWS} rows.")
                break
            rows.append(row)

        md = render_markdown_table(rows, prune_empty=options.prune_empty_cells)
        return md, baseline_tokens, warnings
