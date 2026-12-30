"""Hardened XLSX-to-Markdown converter using SafeZipReader and defusedxml."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from doc2md_studio.converters.base import BaseConverter, render_markdown_table
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.models import ConversionOptions
from doc2md_studio.security.archive_guard import SafeZipReader

_CELL_REF_RE = re.compile(r"^([A-Za-z]+)\d+$")
_MAX_ROWS_PER_SHEET = 5000
_MAX_COLS_PER_SHEET = 200
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _col_letters_to_index(letters: str) -> int:
    index = 0
    for ch in letters.upper():
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def _format_number(raw: str) -> str:
    if "." in raw:
        try:
            val = float(raw)
        except ValueError:
            return raw
        if val.is_integer():
            return str(int(val))
    return raw


def _load_shared_strings(zf: SafeZipReader) -> tuple[list[str], int]:
    path = "xl/sharedStrings.xml"
    if not zf.has_member(path):
        return [], 0
    raw = zf.read_bytes(path)
    root = zf.read_xml(path)
    strings: list[str] = []
    for si in root:
        if _local_name(si.tag) != "si":
            continue
        texts: list[str] = []
        for node in si.iter():
            if _local_name(node.tag) == "t" and node.text:
                texts.append(node.text)
        strings.append("".join(texts))
    return strings, estimate_tokens(raw.decode("utf-8", errors="ignore"))


def _load_sheet_targets(zf: SafeZipReader) -> list[tuple[str, str]]:
    rels: dict[str, str] = {}
    rels_path = "xl/_rels/workbook.xml.rels"
    if zf.has_member(rels_path):
        rels_root = zf.read_xml(rels_path)
        for rel in rels_root:
            if _local_name(rel.tag) != "Relationship":
                continue
            rel_id = rel.attrib.get("Id", "")
            target = rel.attrib.get("Target", "").lstrip("/")
            if rel_id and target:
                if not target.startswith("xl/"):
                    target = f"xl/{target}"
                rels[rel_id] = target

    sheets: list[tuple[str, str]] = []
    if zf.has_member("xl/workbook.xml"):
        wb_root = zf.read_xml("xl/workbook.xml")
        for elem in wb_root.iter():
            if _local_name(elem.tag) != "sheet":
                continue
            name = elem.attrib.get("name", "Sheet")
            rid = elem.attrib.get(f"{{{_REL_NS}}}id", "")
            target = rels.get(rid, "")
            if target and zf.has_member(target):
                sheets.append((name, target))

    if not sheets:
        for member in sorted(zf.list_members()):
            if member.startswith("xl/worksheets/sheet") and member.endswith(".xml"):
                sheets.append((Path(member).stem, member))
    return sheets


def _extract_cell_value(cell: Any, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t", "")
    if cell_type == "inlineStr":
        return "".join(
            node.text for node in cell.iter() if _local_name(node.tag) == "t" and node.text
        )

    v_elem: Any = None
    for child in cell:
        if _local_name(child.tag) == "v":
            v_elem = child
            break
    if v_elem is None or v_elem.text is None:
        return ""
    raw = v_elem.text.strip()
    if cell_type == "s" and raw.isdigit():
        idx = int(raw)
        return shared_strings[idx] if 0 <= idx < len(shared_strings) else ""
    if cell_type == "b":
        return "TRUE" if raw == "1" else "FALSE"
    if cell_type == "str":
        return str(raw)
    return _format_number(raw)


class XlsxConverter(BaseConverter):
    """Convert Excel (.xlsx) workbooks to compact per-sheet Markdown tables."""

    supported_extensions = (".xlsx",)
    format_label = "XLSX"

    def convert(self, path: Path, options: ConversionOptions) -> tuple[str, int, list[str]]:
        warnings: list[str] = []
        sections: list[str] = []
        baseline_tokens = 0

        with SafeZipReader(path) as zf:
            shared_strings, sst_tokens = _load_shared_strings(zf)
            baseline_tokens += sst_tokens
            sheet_targets = _load_sheet_targets(zf)

            if not sheet_targets:
                return "", baseline_tokens, ["Workbook contains no readable worksheets."]

            for sheet_name, target in sheet_targets:
                raw_sheet = zf.read_bytes(target)
                baseline_tokens += estimate_tokens(raw_sheet.decode("utf-8", errors="ignore"))
                sheet_root = zf.read_xml(target)

                rows: list[list[str]] = []
                row_count = 0
                for elem in sheet_root.iter():
                    if _local_name(elem.tag) != "row":
                        continue
                    row_count += 1
                    if row_count > _MAX_ROWS_PER_SHEET:
                        warnings.append(
                            f"Sheet '{sheet_name}' truncated at {_MAX_ROWS_PER_SHEET} rows."
                        )
                        break

                    sparse_row: dict[int, str] = {}
                    fallback_col = 0
                    for cell in elem:
                        if _local_name(cell.tag) != "c":
                            continue
                        ref = cell.attrib.get("r", "")
                        match = _CELL_REF_RE.match(ref)
                        col_idx = _col_letters_to_index(match.group(1)) if match else fallback_col
                        fallback_col = col_idx + 1
                        if col_idx >= _MAX_COLS_PER_SHEET:
                            continue
                        sparse_row[col_idx] = _extract_cell_value(cell, shared_strings)

                    if sparse_row:
                        width = max(sparse_row.keys()) + 1
                        rows.append([sparse_row.get(i, "") for i in range(width)])

                table_md = render_markdown_table(rows, prune_empty=options.prune_empty_cells)
                if table_md:
                    sections.append(f"## Sheet: {sheet_name}\n\n{table_md}")
                else:
                    warnings.append(f"Skipped empty sheet '{sheet_name}'.")

        return "\n\n".join(sections), baseline_tokens, warnings
