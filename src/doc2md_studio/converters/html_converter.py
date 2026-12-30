"""HTML-to-Markdown converter stripping scripts, styles, SVGs, and unsafe links."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

from doc2md_studio.converters.base import BaseConverter, render_markdown_table
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.exceptions import ConversionFailedError
from doc2md_studio.models import ConversionOptions
from doc2md_studio.security.content_guard import sanitize_url

_SKIP_TAGS: frozenset[str] = frozenset({"script", "style", "noscript", "svg", "template", "iframe"})
_HEADING_TAGS: dict[str, int] = {f"h{i}": i for i in range(1, 7)}


class _MarkdownHTMLParser(HTMLParser):
    def __init__(self, *, sanitize_links: bool, prune_empty: bool) -> None:
        super().__init__(convert_charrefs=True)
        self._sanitize_links = sanitize_links
        self._prune_empty = prune_empty
        self._skip_depth = 0
        self._in_pre = False
        self._in_blockquote = False
        self._list_stack: list[tuple[str, int]] = []
        self._link_href_stack: list[str | None] = []
        self._link_text_parts: list[list[str]] = []

        self._in_table = False
        self._table_rows: list[list[str]] = []
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None

        self._out: list[str] = []

    def _emit(self, text: str) -> None:
        if self._current_cell is not None:
            self._current_cell.append(text)
        elif self._link_text_parts:
            self._link_text_parts[-1].append(text)
        else:
            self._out.append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return

        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t in _HEADING_TAGS:
            level = _HEADING_TAGS[t]
            self._emit(f"\n\n{'#' * level} ")
        elif t == "p":
            if self._in_blockquote:
                self._emit("\n> ")
            else:
                self._emit("\n\n")
        elif t == "br":
            self._emit(" " if self._current_cell is not None else "\n")
        elif t == "hr":
            self._emit("\n\n---\n\n")
        elif t in {"strong", "b"}:
            self._emit("**")
        elif t in {"em", "i"}:
            self._emit("*")
        elif t == "pre":
            self._in_pre = True
            self._emit("\n\n```\n")
        elif t == "code":
            if not self._in_pre:
                self._emit("`")
        elif t == "blockquote":
            self._in_blockquote = True
            self._emit("\n\n> ")
        elif t in {"ul", "ol"}:
            self._list_stack.append((t, 0))
            self._emit("\n")
        elif t == "li":
            depth = max(0, len(self._list_stack) - 1)
            indent = "  " * depth
            if self._list_stack:
                kind, count = self._list_stack[-1]
                count += 1
                self._list_stack[-1] = (kind, count)
                marker = f"{count}. " if kind == "ol" else "- "
            else:
                marker = "- "
            self._emit(f"\n{indent}{marker}")
        elif t == "a":
            href = attr_map.get("href", "")
            safe_href = sanitize_url(href) if self._sanitize_links else (href or None)
            self._link_href_stack.append(safe_href)
            self._link_text_parts.append([])
        elif t == "img":
            alt = attr_map.get("alt", "").strip()
            if alt:
                self._emit(f"[Image: {alt}]")
        elif t == "table":
            self._in_table = True
            self._table_rows = []
        elif t == "tr" and self._in_table:
            self._current_row = []
        elif t in {"th", "td"} and self._current_row is not None:
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return

        if t in _HEADING_TAGS or t == "p":
            self._emit("\n\n")
        elif t in {"strong", "b"}:
            self._emit("**")
        elif t in {"em", "i"}:
            self._emit("*")
        elif t == "pre":
            self._in_pre = False
            self._emit("\n```\n\n")
        elif t == "code":
            if not self._in_pre:
                self._emit("`")
        elif t == "blockquote":
            self._in_blockquote = False
            self._emit("\n\n")
        elif t in {"ul", "ol"}:
            if self._list_stack:
                self._list_stack.pop()
            self._emit("\n")
        elif t == "a" and self._link_href_stack:
            href = self._link_href_stack.pop()
            label = "".join(self._link_text_parts.pop()).strip()
            if label:
                self._emit(f"[{label}]({href})" if href else label)
        elif t in {"th", "td"} and self._current_cell is not None and self._current_row is not None:
            cell_text = " ".join("".join(self._current_cell).split())
            self._current_row.append(cell_text)
            self._current_cell = None
        elif t == "tr" and self._current_row is not None:
            if any(self._current_row) or not self._prune_empty:
                self._table_rows.append(self._current_row)
            self._current_row = None
        elif t == "table" and self._in_table:
            self._in_table = False
            table_md = render_markdown_table(self._table_rows, prune_empty=self._prune_empty)
            self._table_rows = []
            if table_md:
                self._emit(f"\n\n{table_md}\n\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_pre:
            self._emit(data)
        else:
            collapsed = " ".join(data.split())
            if collapsed:
                leading = " " if data[0].isspace() else ""
                trailing = " " if data[-1].isspace() else ""
                self._emit(f"{leading}{collapsed}{trailing}")

    def get_markdown(self) -> str:
        return "".join(self._out)


class HtmlConverter(BaseConverter):
    """Convert HTML documents into clean, token-efficient Markdown."""

    supported_extensions = (".html", ".htm")
    format_label = "HTML"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        try:
            raw_html = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ConversionFailedError(f"Failed to read HTML '{path.name}': {exc}") from exc

        baseline_tokens = estimate_tokens(raw_html)
        parser = _MarkdownHTMLParser(
            sanitize_links=options.sanitize_links,
            prune_empty=options.prune_empty_cells,
        )
        parser.feed(raw_html)
        parser.close()
        return parser.get_markdown(), baseline_tokens, []
