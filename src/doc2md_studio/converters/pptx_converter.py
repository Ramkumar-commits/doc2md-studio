"""Hardened PPTX-to-Markdown converter using SafeZipReader and defusedxml."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from doc2md_studio.converters.base import BaseConverter, render_markdown_table
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.models import ConversionOptions
from doc2md_studio.security.archive_guard import SafeZipReader

_SLIDE_NUM_RE = re.compile(r"slide(\d+)\.xml$", re.IGNORECASE)
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _slide_sort_key(member: str) -> int:
    match = _SLIDE_NUM_RE.search(member)
    return int(match.group(1)) if match else 999999


def _ordered_slides(zf: SafeZipReader) -> list[str]:
    rels: dict[str, str] = {}
    rels_path = "ppt/_rels/presentation.xml.rels"
    if zf.has_member(rels_path):
        rels_root = zf.read_xml(rels_path)
        for rel in rels_root:
            if _local_name(rel.tag) != "Relationship":
                continue
            rid = rel.attrib.get("Id", "")
            target = rel.attrib.get("Target", "").lstrip("/")
            if rid and target:
                if not target.startswith("ppt/"):
                    target = f"ppt/{target}"
                rels[rid] = target

    ordered: list[str] = []
    if zf.has_member("ppt/presentation.xml"):
        pres_root = zf.read_xml("ppt/presentation.xml")
        for elem in pres_root.iter():
            if _local_name(elem.tag) == "sldId":
                rid = elem.attrib.get(f"{{{_REL_NS}}}id", "")
                target = rels.get(rid, "")
                if target and zf.has_member(target):
                    ordered.append(target)

    if ordered:
        return ordered
    return sorted(
        (m for m in zf.list_members() if m.startswith("ppt/slides/slide") and m.endswith(".xml")),
        key=_slide_sort_key,
    )


def _is_title_shape(shape: Any) -> bool:
    for elem in shape.iter():
        if _local_name(elem.tag) == "ph":
            ph_type = elem.attrib.get("type", "").lower()
            if ph_type in {"title", "ctrtitle"}:
                return True
    return False


def _extract_paragraphs(container: Any) -> list[tuple[int, str]]:
    items: list[tuple[int, str]] = []
    for p in container.iter():
        if _local_name(p.tag) != "p":
            continue
        level = 0
        texts: list[str] = []
        for child in p:
            cname = _local_name(child.tag)
            if cname == "pPr":
                raw_lvl = child.attrib.get("lvl", "0")
                if raw_lvl.isdigit():
                    level = min(5, int(raw_lvl))
            elif cname == "r":
                for t in child:
                    if _local_name(t.tag) == "t" and t.text:
                        texts.append(t.text)
        line = "".join(texts).strip()
        if line:
            items.append((level, line))
    return items


def _extract_graphic_tables(slide_root: Any, options: ConversionOptions) -> list[str]:
    tables: list[str] = []
    for elem in slide_root.iter():
        if _local_name(elem.tag) != "tbl":
            continue
        rows: list[list[str]] = []
        for tr in elem:
            if _local_name(tr.tag) != "tr":
                continue
            cells: list[str] = []
            for tc in tr:
                if _local_name(tc.tag) != "tc":
                    continue
                paras = _extract_paragraphs(tc)
                cells.append(" ".join(txt for _, txt in paras))
            if cells:
                rows.append(cells)
        md = render_markdown_table(rows, prune_empty=options.prune_empty_cells)
        if md:
            tables.append(md)
    return tables


class PptxConverter(BaseConverter):
    """Convert PowerPoint (.pptx) presentations to structured Markdown slides."""

    supported_extensions = (".pptx",)
    format_label = "PPTX"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        warnings: list[str] = []
        sections: list[str] = []
        baseline_tokens = 0

        with SafeZipReader(path) as zf:
            slides = _ordered_slides(zf)
            if not slides:
                return "", 0, ["Presentation contains no readable slides."]

            for idx, slide_member in enumerate(slides, start=1):
                raw_slide = zf.read_bytes(slide_member)
                baseline_tokens += estimate_tokens(raw_slide.decode("utf-8", errors="ignore"))
                slide_root = zf.read_xml(slide_member)

                title = ""
                bullets: list[str] = []

                for elem in slide_root.iter():
                    if _local_name(elem.tag) != "sp":
                        continue
                    paras = _extract_paragraphs(elem)
                    if not paras:
                        continue
                    if not title and _is_title_shape(elem):
                        title = " ".join(txt for _, txt in paras)
                    else:
                        for lvl, txt in paras:
                            bullets.append(f"{'  ' * lvl}- {txt}")

                tables = _extract_graphic_tables(slide_root, options)

                notes_lines: list[str] = []
                notes_match = _SLIDE_NUM_RE.search(slide_member)
                if notes_match:
                    notes_member = f"ppt/notesSlides/notesSlide{notes_match.group(1)}.xml"
                    if zf.has_member(notes_member):
                        raw_notes = zf.read_bytes(notes_member)
                        baseline_tokens += estimate_tokens(raw_notes.decode("utf-8", errors="ignore"))
                        notes_root = zf.read_xml(notes_member)
                        for _, txt in _extract_paragraphs(notes_root):
                            if txt != str(idx):
                                notes_lines.append(txt)

                heading = f"## Slide {idx}: {title}" if title else f"## Slide {idx}"
                parts = [heading]
                if bullets:
                    parts.append("\n".join(bullets))
                parts.extend(tables)
                if notes_lines:
                    parts.append("> **Notes:** " + " ".join(notes_lines))
                sections.append("\n\n".join(parts))

        return "\n\n".join(sections), baseline_tokens, warnings
