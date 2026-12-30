"""PDF-to-Markdown converter using pure-Python pypdf."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from doc2md_studio.converters.base import BaseConverter
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.exceptions import ConversionFailedError
from doc2md_studio.models import ConversionOptions

_MAX_PDF_PAGES = 2000
# Approximate vision/page-tile overhead per PDF page when ingested raw by multimodal LLMs.
_MULTIMODAL_TOKENS_PER_PAGE = 258
_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z])-\n([a-z])")
_NUMBERED_HEADING_RE = re.compile(r"^\d+(?:\.\d+){0,3}\s+[A-Z][^\n]{2,80}$")
_PAGE_NUMBER_RE = re.compile(r"^(?:page\s+)?\d+(?:\s*(?:/|of)\s*\d+)?$", re.IGNORECASE)


def _find_repeated_edge_lines(pages_lines: list[list[str]], *, edge: str) -> set[str]:
    if len(pages_lines) < 3:
        return set()
    counts: Counter[str] = Counter()
    for lines in pages_lines:
        if not lines:
            continue
        candidate = lines[0] if edge == "top" else lines[-1]
        if 0 < len(candidate) <= 120:
            counts[candidate] += 1
    threshold = max(2, int(len(pages_lines) * 0.6))
    return {line for line, count in counts.items() if count >= threshold}


def _format_pdf_line(line: str) -> str:
    stripped = line.strip()
    if not stripped:
        return ""
    words = stripped.split()
    if (
        len(stripped) <= 72
        and len(words) <= 10
        and stripped.isupper()
        and any(ch.isalpha() for ch in stripped)
    ):
        return f"### {stripped.title()}"
    if _NUMBERED_HEADING_RE.match(stripped) and not stripped.endswith("."):
        return f"### {stripped}"
    return stripped


class PdfConverter(BaseConverter):
    """Extract clean Markdown from PDF files with running header/footer deduplication."""

    supported_extensions = (".pdf",)
    format_label = "PDF"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        warnings: list[str] = []
        try:
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ConversionFailedError(
                    f"Encrypted PDF '{path.name}' requires unlocking before conversion."
                )
            page_count = len(reader.pages)
        except ConversionFailedError:
            raise
        except (PdfReadError, OSError, ValueError) as exc:
            raise ConversionFailedError(f"Failed to read PDF '{path.name}': {exc}") from exc

        if page_count == 0:
            return "", 0, ["PDF contains no pages."]
        if page_count > _MAX_PDF_PAGES:
            raise ConversionFailedError(
                f"PDF '{path.name}' has {page_count} pages (maximum supported is {_MAX_PDF_PAGES})."
            )

        raw_pages: list[str] = []
        for idx, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
            except Exception as exc:
                warnings.append(f"Page {idx} extraction warning: {exc}")
                text = ""
            raw_pages.append(text)

        raw_joined = "\n\n".join(raw_pages)
        raw_text_tokens = estimate_tokens(raw_joined)
        if raw_text_tokens == 0:
            warnings.append(
                "No embedded text found (this PDF may be scanned images; OCR is not enabled offline)."
            )

        pages_lines: list[list[str]] = [
            [ln.strip() for ln in page.replace("\r\n", "\n").replace("\r", "\n").split("\n") if ln.strip()]
            for page in raw_pages
        ]

        repeated_headers: set[str] = set()
        repeated_footers: set[str] = set()
        if options.deduplicate_headers_footers:
            repeated_headers = _find_repeated_edge_lines(pages_lines, edge="top")
            repeated_footers = _find_repeated_edge_lines(pages_lines, edge="bottom")

        sections: list[str] = []
        for page_num, lines in enumerate(pages_lines, start=1):
            cleaned_lines = list(lines)
            if cleaned_lines and cleaned_lines[0] in repeated_headers:
                cleaned_lines.pop(0)
            if cleaned_lines and (
                cleaned_lines[-1] in repeated_footers
                or (options.deduplicate_headers_footers and len(pages_lines) >= 3 and _PAGE_NUMBER_RE.match(cleaned_lines[-1]))
            ):
                cleaned_lines.pop()

            page_body = "\n".join(cleaned_lines)
            page_body = _HYPHEN_WRAP_RE.sub(r"\1\2", page_body)
            formatted_lines = [_format_pdf_line(ln) for ln in page_body.split("\n")]
            content = "\n".join(ln for ln in formatted_lines if ln)
            if content:
                sections.append(f"## Page {page_num}\n\n{content}")

        if repeated_headers or repeated_footers:
            removed = len(repeated_headers) + len(repeated_footers)
            warnings.append(f"Removed {removed} repeated running header/footer pattern(s).")

        markdown = "\n\n".join(sections)
        baseline_tokens = max(
            raw_text_tokens,
            (page_count * _MULTIMODAL_TOKENS_PER_PAGE) + raw_text_tokens,
        )
        return markdown, baseline_tokens, warnings
