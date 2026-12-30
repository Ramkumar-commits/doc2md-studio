"""Security hardening tests: zip bombs, Zip Slip, XXE, traversal, magic bytes, prompt hygiene."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from doc2md_studio.engine.pipeline import ConversionPipeline
from doc2md_studio.exceptions import SecurityViolationError, UnsupportedFormatError
from doc2md_studio.security.archive_guard import SafeZipReader
from doc2md_studio.security.content_guard import sanitize_url, strip_dangerous_unicode
from doc2md_studio.security.fs_guard import (
    atomic_write_contained,
    sanitize_output_filename,
    validate_input_file,
)


def test_zip_slip_member_rejected(tmp_path: Path) -> None:
    evil_zip = tmp_path / "slip.docx"
    with zipfile.ZipFile(evil_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("../evil.txt", "pwned")

    with pytest.raises(SecurityViolationError, match="Zip Slip"), SafeZipReader(evil_zip):
        pass


def test_zip_absolute_and_drive_member_rejected(tmp_path: Path) -> None:
    evil_zip = tmp_path / "abs.docx"
    with zipfile.ZipFile(evil_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("C:/Windows/System32/config", "nope")

    with pytest.raises(SecurityViolationError, match="Unsafe absolute"), SafeZipReader(evil_zip):
        pass


def test_zip_bomb_streaming_cap_defeats_spoofed_header(tmp_path: Path) -> None:
    bomb = tmp_path / "bomb.docx"
    payload = b"A" * (2 * 1024 * 1024)  # 2 MiB compresses tightly
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", payload)

    with (
        SafeZipReader(bomb, max_single_entry=512 * 1024) as zf,
        pytest.raises(SecurityViolationError, match="single-entry limit"),
    ):
        zf.read_bytes("word/document.xml")


def test_zip_bomb_high_compression_ratio_rejected(tmp_path: Path) -> None:
    bomb = tmp_path / "ratio.docx"
    payload = b"0" * (2 * 1024 * 1024)
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", payload)

    with (
        SafeZipReader(bomb, max_ratio=50.0) as zf,
        pytest.raises(SecurityViolationError, match="compression ratio"),
    ):
        zf.read_bytes("word/document.xml")


def test_xxe_and_billion_laughs_blocked_in_xml_and_docx(tmp_path: Path) -> None:
    xxe_xml = tmp_path / "xxe.xml"
    xxe_xml.write_text(
        '<?xml version="1.0"?>'
        '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        "<root>&xxe;</root>",
        encoding="utf-8",
    )
    pipeline = ConversionPipeline()
    with pytest.raises(SecurityViolationError):
        pipeline.convert_file(xxe_xml)

    laughs_docx = tmp_path / "laughs.docx"
    laughs_xml = (
        '<?xml version="1.0"?>'
        "<!DOCTYPE lolz ["
        '<!ENTITY lol "lol">'
        '<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
        "]><w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
        "<w:body><w:p><w:r><w:t>&lol2;</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(laughs_docx, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", laughs_xml)

    with pytest.raises(SecurityViolationError):
        pipeline.convert_file(laughs_docx)


def test_magic_byte_mismatch_rejected(tmp_path: Path) -> None:
    fake_pdf = tmp_path / "fake.pdf"
    fake_pdf.write_text("definitely not a pdf", encoding="utf-8")
    with pytest.raises(SecurityViolationError, match=r"\.pdf"):
        validate_input_file(fake_pdf)

    fake_docx = tmp_path / "fake.docx"
    fake_docx.write_text("not a zip archive", encoding="utf-8")
    with pytest.raises(SecurityViolationError, match="OOXML"):
        validate_input_file(fake_docx)


def test_unsupported_extension_and_oversized_file(tmp_path: Path) -> None:
    exe = tmp_path / "malware.exe"
    exe.write_bytes(b"MZ")
    with pytest.raises(UnsupportedFormatError):
        validate_input_file(exe)

    big_txt = tmp_path / "huge.txt"
    big_txt.write_text("x" * 1024, encoding="utf-8")
    with pytest.raises(SecurityViolationError, match="exceeds maximum"):
        validate_input_file(big_txt, max_bytes=128)


def test_output_path_traversal_and_reserved_names(tmp_path: Path) -> None:
    out_dir = tmp_path / "safe_out"
    with pytest.raises(SecurityViolationError, match="traversal"):
        atomic_write_contained(out_dir, "../../escape.md", "nope")

    with pytest.raises(SecurityViolationError, match="traversal"):
        atomic_write_contained(out_dir, str(tmp_path / "abs.md"), "nope")

    written = atomic_write_contained(out_dir, "report.md", "# Clean\n")
    assert written.exists()
    assert written.is_relative_to(out_dir.resolve())
    assert sanitize_output_filename("CON.md") == "_CON.md"


def test_url_sanitization_and_hidden_unicode_stripping() -> None:
    assert sanitize_url("https://example.com/path") == "https://example.com/path"
    assert sanitize_url("http://example.com") == "http://example.com"
    assert sanitize_url("mailto:user@example.com") == "mailto:user@example.com"
    assert sanitize_url("#section-1") == "#section-1"
    assert sanitize_url("javascript:alert(1)") is None
    assert sanitize_url("java\tscript:alert(1)") is None
    assert sanitize_url("data:text/html,<script>alert(1)</script>") is None
    assert sanitize_url("file:///C:/Windows/win.ini") is None
    assert sanitize_url("vbscript:msgbox(1)") is None

    cleaned, removed = strip_dangerous_unicode("Safe\u200b\u202eText\ufeff")
    assert cleaned == "SafeText"
    assert removed == 3
