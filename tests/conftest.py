"""Programmatic real-file fixtures for Doc2MD Studio tests."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest


def build_minimal_pdf(pages_lines: list[list[str]]) -> bytes:
    """Create a valid PDF 1.4 binary with Helvetica text lines across multiple pages."""
    objects: list[bytes] = []
    # Obj 1: Catalog, Obj 2: Pages, Obj 3: Font
    page_obj_nums: list[int] = []
    content_obj_nums: list[int] = []
    next_id = 4
    for _ in pages_lines:
        page_obj_nums.append(next_id)
        content_obj_nums.append(next_id + 1)
        next_id += 2

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_obj_nums)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_nums)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for pid, cid, lines in zip(page_obj_nums, content_obj_nums, pages_lines, strict=True):
        stream_ops = ["BT", "/F1 12 Tf", "50 750 Td", "16 TL"]
        for idx, line in enumerate(lines):
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            if idx == 0:
                stream_ops.append(f"({escaped}) Tj")
            else:
                stream_ops.append(f"T* ({escaped}) Tj")
        stream_ops.append("ET")
        stream_bytes = "\n".join(stream_ops).encode("latin-1")
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>"
        ).encode()
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode()
            + stream_bytes
            + b"\nendstream"
        )
        assert pid == len(objects) + 1
        objects.append(page_dict)
        objects.append(content_obj)

    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj_num, obj_body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{obj_num} 0 obj\n".encode())
        pdf.extend(obj_body)
        pdf.extend(b"\nendobj\n")

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def write_sample_pdf(path: Path) -> Path:
    pages = [
        [
            "ACME CORP CONFIDENTIAL REPORT",
            "1 EXECUTIVE SUMMARY",
            "Our quarterly revenue grew across multi-",
            "ple enterprise regions.",
            "Page 1",
        ],
        [
            "ACME CORP CONFIDENTIAL REPORT",
            "2 GROWTH METRICS",
            "Customer retention remained strong at ninety five percent.",
            "Page 2",
        ],
        [
            "ACME CORP CONFIDENTIAL REPORT",
            "3 OUTLOOK",
            "Expanding offline AI optimization tools in Q4.",
            "Page 3",
        ],
    ]
    path.write_bytes(build_minimal_pdf(pages))
    return path


def write_sample_docx(path: Path) -> Path:
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:t>Architecture Overview</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>This document explains </w:t></w:r>
      <w:r><w:rPr><w:b/></w:rPr><w:t>offline</w:t></w:r>
      <w:r><w:t> conversion with </w:t></w:r>
      <w:r><w:rPr><w:i/></w:rPr><w:t>zero leaks</w:t></w:r>
      <w:r><w:t> and code </w:t></w:r>
      <w:r><w:rPr><w:rStyle w:val="CodeChar"/></w:rPr><w:t>doc2md</w:t></w:r>
      <w:r><w:t>.</w:t></w:r>
    </w:p>
    <w:p>
      <w:hyperlink r:id="rIdSafe"><w:r><w:t>Docs</w:t></w:r></w:hyperlink>
      <w:r><w:t> and </w:t></w:r>
      <w:hyperlink r:id="rIdEvil"><w:r><w:t>ClickHere</w:t></w:r></w:hyperlink>
    </w:p>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="0"/></w:numPr></w:pPr>
      <w:r><w:t>First bullet item</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="1"/></w:numPr></w:pPr>
      <w:r><w:t>Nested bullet item</w:t></w:r>
    </w:p>
    <w:tbl>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Metric</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Value</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Notes</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Latency</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>12ms</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Local CPU</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Cost</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>$0</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>No API</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdSafe" Target="https://example.com/docs" TargetMode="External"/>
  <Relationship Id="rIdEvil" Target="javascript:alert(1)" TargetMode="External"/>
</Relationships>"""
    styles_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style>
</w:styles>"""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/_rels/document.xml.rels", rels_xml)
        zf.writestr("word/styles.xml", styles_xml)
    return path


def write_sample_xlsx(path: Path) -> Path:
    workbook_xml = """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Revenue" sheetId="1" r:id="rId1"/>
    <sheet name="Empty" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Target="worksheets/sheet2.xml"/>
</Relationships>"""
    sst_xml = """<?xml version="1.0" encoding="UTF-8"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <si><t>Product</t></si>
  <si><t>Region</t></si>
  <si><t>Amount</t></si>
  <si><t>Doc2MD Pro</t></si>
  <si><t>Global</t></si>
</sst>"""
    # Note sparse column B left empty to verify pruning + coordinate alignment.
    sheet1_xml = """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1">
      <c r="A1" t="s"><v>0</v></c>
      <c r="C1" t="s"><v>1</v></c>
      <c r="D1" t="s"><v>2</v></c>
    </row>
    <row r="2">
      <c r="A2" t="s"><v>3</v></c>
      <c r="C2" t="s"><v>4</v></c>
      <c r="D2"><v>99.0</v></c>
    </row>
    <row r="3">
      <c r="A3" t="inlineStr"><is><t>Active</t></is></c>
      <c r="C3" t="b"><v>1</v></c>
      <c r="D3" t="str"><v>OK</v></c>
    </row>
    <row r="4">
      <c r="A4" t="inlineStr"><is><t></t></is></c>
    </row>
  </sheetData>
</worksheet>"""
    sheet2_xml = """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData/>
</worksheet>"""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/sharedStrings.xml", sst_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml)
        zf.writestr("xl/worksheets/sheet2.xml", sheet2_xml)
    return path


def write_sample_pptx(path: Path) -> Path:
    pres_xml = """<?xml version="1.0" encoding="UTF-8"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
                xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <p:sldIdLst>
    <p:sldId id="256" r:id="rId1"/>
    <p:sldId id="257" r:id="rId2"/>
  </p:sldIdLst>
</p:presentation>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Target="slides/slide1.xml"/>
  <Relationship Id="rId2" Target="slides/slide2.xml"/>
</Relationships>"""
    slide1_xml = """<?xml version="1.0" encoding="UTF-8"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:cSld><p:spTree>
    <p:sp>
      <p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
      <p:txBody><a:p><a:r><a:t>Token Optimization Pitch</a:t></a:r></a:p></p:txBody>
    </p:sp>
    <p:sp>
      <p:txBody>
        <a:p><a:pPr lvl="0"/><a:r><a:t>Reduce LLM payload noise</a:t></a:r></a:p>
        <a:p><a:pPr lvl="1"/><a:r><a:t>Works 100% offline</a:t></a:r></a:p>
      </p:txBody>
    </p:sp>
  </p:spTree></p:cSld>
</p:sld>"""
    slide2_xml = """<?xml version="1.0" encoding="UTF-8"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:cSld><p:spTree>
    <p:sp>
      <p:nvSpPr><p:nvPr><p:ph type="ctrTitle"/></p:nvPr></p:nvSpPr>
      <p:txBody><a:p><a:r><a:t>Pricing Matrix</a:t></a:r></a:p></p:txBody>
    </p:sp>
    <p:graphicFrame><a:tbl>
      <a:tr>
        <a:tc><a:txBody><a:p><a:r><a:t>Tier</a:t></a:r></a:p></a:txBody></a:tc>
        <a:tc><a:txBody><a:p><a:r><a:t>Price</a:t></a:r></a:p></a:txBody></a:tc>
      </a:tr>
      <a:tr>
        <a:tc><a:txBody><a:p><a:r><a:t>Pro</a:t></a:r></a:p></a:txBody></a:tc>
        <a:tc><a:txBody><a:p><a:r><a:t>$9</a:t></a:r></a:p></a:txBody></a:tc>
      </a:tr>
    </a:tbl></p:graphicFrame>
  </p:spTree></p:cSld>
</p:sld>"""
    notes1_xml = """<?xml version="1.0" encoding="UTF-8"?>
<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
         xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:cSld><p:spTree><p:sp>
    <p:txBody>
      <a:p><a:r><a:t>Emphasize privacy benefits.</a:t></a:r></a:p>
      <a:p><a:r><a:t>1</a:t></a:r></a:p>
    </p:txBody>
  </p:sp></p:spTree></p:cSld>
</p:notes>"""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ppt/presentation.xml", pres_xml)
        zf.writestr("ppt/_rels/presentation.xml.rels", rels_xml)
        zf.writestr("ppt/slides/slide1.xml", slide1_xml)
        zf.writestr("ppt/slides/slide2.xml", slide2_xml)
        zf.writestr("ppt/notesSlides/notesSlide1.xml", notes1_xml)
    return path


def write_sample_html(path: Path) -> Path:
    bloat = "body { color: #333; margin: 0; padding: 0; }\n" * 40
    img_b64 = "data:image/png;base64," + ("A" * 400)
    html = f"""<!DOCTYPE html>
<html>
<head>
  <title>Test Page</title>
  <style>{bloat}</style>
  <script>console.log("tracking payload"); window.evil = true;</script>
</head>
<body>
  <svg><path d="M0 0 L100 100 Z"/></svg>
  <h1>Quarterly Update</h1>
  <p>Read the <strong>official</strong> <em>summary</em> with <code>doc2md</code>.</p>
  <p>Links: <a href="https://example.com">Valid</a> and <a href="javascript:alert(1)">Bad</a></p>
  <img src="{img_b64}" alt="Revenue Chart"/>
  <ul><li>Alpha</li><li>Beta</li></ul>
  <ol><li>One</li><li>Two</li></ol>
  <blockquote>Key takeaway line</blockquote>
  <pre><code>x = 1 + 2</code></pre>
  <table>
    <tr><th>Item</th><th>Qty</th></tr>
    <tr><td>Licenses</td><td>50</td></tr>
  </table>
</body>
</html>"""
    path.write_text(html, encoding="utf-8")
    return path


@pytest.fixture
def sample_files(tmp_path: Path) -> dict[str, Path]:
    pdf = write_sample_pdf(tmp_path / "report.pdf")
    docx = write_sample_docx(tmp_path / "arch.docx")
    xlsx = write_sample_xlsx(tmp_path / "metrics.xlsx")
    pptx = write_sample_pptx(tmp_path / "deck.pptx")
    html = write_sample_html(tmp_path / "page.html")
    csv_file = tmp_path / "data.csv"
    csv_file.write_text("Name,,Score,\nAlice,,95,\n,,,\nBob,,88,\n", encoding="utf-8")
    tsv_file = tmp_path / "data.tsv"
    tsv_file.write_text("Key\tValue\nMode\tOffline\n", encoding="utf-8")
    xml_file = tmp_path / "config.xml"
    xml_file.write_text(
        '<config env="prod"><database><host>localhost</host><port>5432</port></database></config>',
        encoding="utf-8",
    )
    json_file = tmp_path / "payload.json"
    json_file.write_text(
        '{"app": "Doc2MD", "empty": null, "blank": "", "features": ["fast", "offline"]}',
        encoding="utf-8",
    )
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("Hello\u200b\u202eworld!\n\n\n\nClean ending.\n", encoding="utf-8")
    return {
        "pdf": pdf,
        "docx": docx,
        "xlsx": xlsx,
        "pptx": pptx,
        "html": html,
        "csv": csv_file,
        "tsv": tsv_file,
        "xml": xml_file,
        "json": json_file,
        "txt": txt_file,
    }
