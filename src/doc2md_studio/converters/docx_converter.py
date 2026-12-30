"""Hardened DOCX-to-Markdown converter using SafeZipReader and defusedxml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from doc2md_studio.converters.base import BaseConverter, render_markdown_table
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.models import ConversionOptions
from doc2md_studio.security.archive_guard import SafeZipReader
from doc2md_studio.security.content_guard import sanitize_url

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _w(name: str) -> str:
    return f"{{{_W_NS}}}{name}"


def _r(name: str) -> str:
    return f"{{{_R_NS}}}{name}"


def _load_relationships(zf: SafeZipReader) -> dict[str, str]:
    rels_path = "word/_rels/document.xml.rels"
    if not zf.has_member(rels_path):
        return {}
    root = zf.read_xml(rels_path)
    rels: dict[str, str] = {}
    for elem in root:
        if _local_name(elem.tag) != "Relationship":
            continue
        rel_id = elem.attrib.get("Id", "")
        target = elem.attrib.get("Target", "")
        mode = elem.attrib.get("TargetMode", "")
        if rel_id and target and mode.lower() == "external":
            rels[rel_id] = target
    return rels


def _extract_run_text(run_elem: Any) -> str:
    parts: list[str] = []
    for child in run_elem:
        name = _local_name(child.tag)
        if name == "t" and child.text:
            parts.append(child.text)
        elif name == "tab":
            parts.append("\t")
        elif name == "br":
            parts.append("\n")
    text = "".join(parts)
    if not text:
        return ""

    rpr = run_elem.find(_w("rPr"))
    if rpr is None:
        return text

    is_bold = rpr.find(_w("b")) is not None
    is_italic = rpr.find(_w("i")) is not None
    rstyle = rpr.find(_w("rStyle"))
    is_code = rstyle is not None and "code" in rstyle.attrib.get(_w("val"), "").lower()

    stripped = text.strip()
    if not stripped:
        return text

    lead_ws = text[: len(text) - len(text.lstrip())]
    trail_ws = text[len(text.rstrip()) :]
    formatted = stripped
    if is_code:
        formatted = f"`{formatted}`"
    else:
        if is_bold and is_italic:
            formatted = f"***{formatted}***"
        elif is_bold:
            formatted = f"**{formatted}**"
        elif is_italic:
            formatted = f"*{formatted}*"
    return f"{lead_ws}{formatted}{trail_ws}"


def _paragraph_text(p_elem: Any, rels: dict[str, str], *, sanitize_links: bool) -> str:
    chunks: list[str] = []
    for child in p_elem:
        name = _local_name(child.tag)
        if name == "r":
            chunks.append(_extract_run_text(child))
        elif name == "hyperlink":
            rel_id = child.attrib.get(_r("id"), "")
            label = "".join(_extract_run_text(r) for r in child if _local_name(r.tag) == "r").strip()
            target = rels.get(rel_id, "")
            if not label:
                continue
            if target:
                safe_target = sanitize_url(target) if sanitize_links else target
                if safe_target:
                    chunks.append(f"[{label}]({safe_target})")
                else:
                    chunks.append(label)
            else:
                chunks.append(label)
    return "".join(chunks).strip()


def _heading_prefix(p_elem: Any) -> str:
    ppr = p_elem.find(_w("pPr"))
    if ppr is None:
        return ""
    pstyle = ppr.find(_w("pStyle"))
    if pstyle is None:
        return ""
    style_val = pstyle.attrib.get(_w("val"), "").strip().lower()
    if style_val == "title":
        return "# "
    if style_val == "subtitle":
        return "## "
    if style_val.startswith("heading"):
        suffix = style_val.removeprefix("heading").strip()
        if suffix.isdigit():
            level = max(1, min(6, int(suffix)))
            return "#" * level + " "
    return ""


def _list_prefix(p_elem: Any) -> str:
    ppr = p_elem.find(_w("pPr"))
    if ppr is None:
        return ""
    numpr = ppr.find(_w("numPr"))
    if numpr is None:
        return ""
    ilvl = numpr.find(_w("ilvl"))
    level = 0
    if ilvl is not None:
        raw = ilvl.attrib.get(_w("val"), "0")
        if raw.isdigit():
            level = min(6, int(raw))
    return ("  " * level) + "- "


def _extract_table(tbl_elem: Any, rels: dict[str, str], options: ConversionOptions) -> str:
    rows: list[list[str]] = []
    for tr in tbl_elem:
        if _local_name(tr.tag) != "tr":
            continue
        row_cells: list[str] = []
        for tc in tr:
            if _local_name(tc.tag) != "tc":
                continue
            cell_paras = [
                _paragraph_text(p, rels, sanitize_links=options.sanitize_links)
                for p in tc
                if _local_name(p.tag) == "p"
            ]
            row_cells.append(" ".join(part for part in cell_paras if part))
        if row_cells:
            rows.append(row_cells)
    return render_markdown_table(rows, prune_empty=options.prune_empty_cells)


class DocxConverter(BaseConverter):
    """Convert Word (.docx) OOXML documents to structured Markdown."""

    supported_extensions = (".docx",)
    format_label = "DOCX"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        warnings: list[str] = []
        with SafeZipReader(path) as zf:
            raw_xml_bytes = zf.read_bytes("word/document.xml")
            baseline_tokens = estimate_tokens(raw_xml_bytes.decode("utf-8", errors="ignore"))

            for extra_xml in ("word/styles.xml", "word/_rels/document.xml.rels"):
                if zf.has_member(extra_xml):
                    baseline_tokens += estimate_tokens(
                        zf.read_bytes(extra_xml).decode("utf-8", errors="ignore")
                    )

            rels = _load_relationships(zf)
            root = zf.read_xml("word/document.xml")

        body = root.find(_w("body"))
        if body is None:
            return "", baseline_tokens, ["DOCX document body is empty."]

        blocks: list[str] = []
        for child in body:
            name = _local_name(child.tag)
            if name == "p":
                text = _paragraph_text(child, rels, sanitize_links=options.sanitize_links)
                if not text:
                    continue
                heading = _heading_prefix(child)
                if heading:
                    blocks.append(f"{heading}{text}")
                else:
                    bullet = _list_prefix(child)
                    blocks.append(f"{bullet}{text}" if bullet else text)
            elif name == "tbl":
                table_md = _extract_table(child, rels, options)
                if table_md:
                    blocks.append(table_md)

        return "\n\n".join(blocks), baseline_tokens, warnings
