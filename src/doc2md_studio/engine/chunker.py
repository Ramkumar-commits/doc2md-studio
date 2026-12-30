"""Markdown-aware context-window chunker preserving heading breadcrumbs and table headers."""

from __future__ import annotations

import re

from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.models import ChunkItem

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_TABLE_SEP_RE = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$")


def _update_breadcrumb(stack: list[tuple[int, str]], line: str) -> None:
    match = _HEADING_RE.match(line)
    if not match:
        return
    level = len(match.group(1))
    title = match.group(2).strip()
    while stack and stack[-1][0] >= level:
        stack.pop()
    stack.append((level, f"{'#' * level} {title}"))


def _format_breadcrumb(stack: list[tuple[int, str]]) -> str:
    return " > ".join(item[1] for item in stack)


def _split_blocks(markdown: str) -> list[tuple[str, str]]:
    """Split Markdown into atomic blocks tagged as 'table', 'heading', or 'text'."""
    lines = markdown.splitlines()
    blocks: list[tuple[str, str]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if _HEADING_RE.match(line):
            blocks.append(("heading", line))
            i += 1
            continue
        if (
            line.lstrip().startswith("|")
            and i + 1 < len(lines)
            and _TABLE_SEP_RE.match(lines[i + 1].strip())
        ):
            table_lines = [line, lines[i + 1]]
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            blocks.append(("table", "\n".join(table_lines)))
            continue
        para_lines = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not _HEADING_RE.match(lines[i]):
            if (
                lines[i].lstrip().startswith("|")
                and i + 1 < len(lines)
                and _TABLE_SEP_RE.match(lines[i + 1].strip())
            ):
                break
            para_lines.append(lines[i])
            i += 1
        blocks.append(("text", "\n".join(para_lines)))
    return blocks


def _split_oversized_table(table_md: str, max_tokens: int) -> list[str]:
    lines = table_md.splitlines()
    if len(lines) <= 2:
        return [table_md]
    header = lines[:2]
    header_block = "\n".join(header)
    header_tokens = estimate_tokens(header_block)
    chunks: list[str] = []
    current_rows: list[str] = []
    current_tokens = header_tokens

    for row in lines[2:]:
        row_tokens = estimate_tokens(row) + 1
        if current_rows and current_tokens + row_tokens > max_tokens:
            chunks.append(header_block + "\n" + "\n".join(current_rows))
            current_rows = [row]
            current_tokens = header_tokens + row_tokens
        else:
            current_rows.append(row)
            current_tokens += row_tokens

    if current_rows:
        chunks.append(header_block + "\n" + "\n".join(current_rows))
    return chunks


def _split_oversized_text(text: str, max_tokens: int) -> list[str]:
    words = text.split(" ")
    pieces: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for word in words:
        wt = estimate_tokens(word) + 1
        if current and current_tokens + wt > max_tokens:
            pieces.append(" ".join(current))
            current = [word]
            current_tokens = wt
        else:
            current.append(word)
            current_tokens += wt
    if current:
        pieces.append(" ".join(current))
    return pieces


def chunk_markdown(
    markdown: str,
    max_tokens: int,
    overlap_tokens: int = 120,
) -> tuple[ChunkItem, ...]:
    """Split Markdown into LLM-safe chunks keeping heading breadcrumbs and table headers."""
    cleaned = markdown.strip()
    if not cleaned:
        return ()
    if max_tokens < 32:
        raise ValueError("chunk max_tokens must be at least 32.")

    total_tokens = estimate_tokens(cleaned)
    if total_tokens <= max_tokens:
        first_heading = ""
        for line in cleaned.splitlines():
            if _HEADING_RE.match(line):
                first_heading = line.strip()
                break
        return (
            ChunkItem(
                index=1,
                total=1,
                token_count=total_tokens,
                heading_context=first_heading,
                content=cleaned,
            ),
        )

    blocks = _split_blocks(cleaned)
    heading_stack: list[tuple[int, str]] = []
    raw_chunks: list[tuple[str, str]] = []

    current_parts: list[str] = []
    current_tokens = 0
    current_context = ""
    effective_overlap = max(0, min(overlap_tokens, max_tokens // 4))

    def flush() -> None:
        nonlocal current_parts, current_tokens
        if not current_parts:
            return
        body = "\n\n".join(current_parts).strip()
        if body:
            raw_chunks.append((current_context, body))
        if effective_overlap > 0 and current_parts:
            tail: list[str] = []
            tail_tokens = 0
            for part in reversed(current_parts):
                pt = estimate_tokens(part)
                if pt > effective_overlap:
                    break
                if tail_tokens + pt <= effective_overlap:
                    tail.insert(0, part)
                    tail_tokens += pt
                else:
                    break
            current_parts = tail
            current_tokens = tail_tokens
        else:
            current_parts = []
            current_tokens = 0

    for kind, content in blocks:
        if kind == "heading":
            _update_breadcrumb(heading_stack, content)
            new_context = _format_breadcrumb(heading_stack)
            if not current_parts:
                current_context = new_context

        block_tokens = estimate_tokens(content)
        context_reserve = estimate_tokens(current_context) + 6 if current_context else 0
        budget = max(32, max_tokens - context_reserve)

        if block_tokens > budget:
            flush()
            current_context = _format_breadcrumb(heading_stack)
            if kind == "table":
                for piece in _split_oversized_table(content, budget):
                    raw_chunks.append((current_context, piece))
            else:
                for piece in _split_oversized_text(content, budget):
                    raw_chunks.append((current_context, piece))
            current_parts = []
            current_tokens = 0
            continue

        if current_parts and current_tokens + block_tokens + 2 > budget:
            flush()
            current_context = _format_breadcrumb(heading_stack)
            if current_tokens + block_tokens + 2 > budget:
                current_parts = []
                current_tokens = 0

        if not current_parts:
            current_context = _format_breadcrumb(heading_stack)
        current_parts.append(content)
        current_tokens += block_tokens + 2

    if current_parts:
        body = "\n\n".join(current_parts).strip()
        if body and (not raw_chunks or raw_chunks[-1][1] != body):
            raw_chunks.append((current_context, body))

    total = len(raw_chunks)
    items: list[ChunkItem] = []
    for idx, (ctx, body) in enumerate(raw_chunks, start=1):
        prefix = f"<!-- Context: {ctx} -->\n\n" if ctx and not body.startswith(ctx.split(" > ")[-1]) else ""
        full_content = f"{prefix}{body}" if prefix else body
        items.append(
            ChunkItem(
                index=idx,
                total=total,
                token_count=estimate_tokens(full_content),
                heading_context=ctx,
                content=full_content,
            )
        )
    return tuple(items)
