"""Tests covering every supported document format and token reduction metrics."""

from __future__ import annotations

from pathlib import Path

from doc2md_studio.engine.pipeline import ConversionPipeline
from doc2md_studio.models import ConversionOptions


def test_pdf_conversion_deduplicates_running_headers_and_repairs_hyphens(
    sample_files: dict[str, Path],
) -> None:
    pipeline = ConversionPipeline()
    result = pipeline.convert_file(sample_files["pdf"])

    assert result.format_name == "PDF"
    assert "## Page 1" in result.markdown
    assert "## Page 3" in result.markdown
    assert "multiple" in result.markdown
    assert "ACME CORP CONFIDENTIAL REPORT" not in result.markdown
    assert result.metrics.tokens_saved > 0
    assert result.metrics.reduction_percent > 50.0


def test_docx_conversion_preserves_structure_and_sanitizes_links(
    sample_files: dict[str, Path],
) -> None:
    pipeline = ConversionPipeline()
    result = pipeline.convert_file(sample_files["docx"])

    assert result.format_name == "DOCX"
    assert "# Architecture Overview" in result.markdown
    assert "**offline**" in result.markdown
    assert "*zero leaks*" in result.markdown
    assert "`doc2md`" in result.markdown
    assert "[Docs](https://example.com/docs)" in result.markdown
    assert "javascript:" not in result.markdown
    assert "ClickHere" in result.markdown
    assert "- First bullet item" in result.markdown
    assert "  - Nested bullet item" in result.markdown
    assert "| Metric | Value | Notes |" in result.markdown
    assert result.metrics.reduction_percent > 40.0


def test_xlsx_conversion_aligns_sparse_columns_and_prunes_empty_rows(
    sample_files: dict[str, Path],
) -> None:
    pipeline = ConversionPipeline()
    result = pipeline.convert_file(sample_files["xlsx"])

    assert result.format_name == "XLSX"
    assert "## Sheet: Revenue" in result.markdown
    assert "| Product | Region | Amount |" in result.markdown
    assert "| Doc2MD Pro | Global | 99 |" in result.markdown
    assert "| Active | TRUE | OK |" in result.markdown
    assert any("Skipped empty sheet 'Empty'" in w for w in result.warnings)
    assert result.metrics.tokens_saved > 0


def test_pptx_conversion_extracts_titles_bullets_tables_and_notes(
    sample_files: dict[str, Path],
) -> None:
    pipeline = ConversionPipeline()
    result = pipeline.convert_file(sample_files["pptx"])

    assert result.format_name == "PPTX"
    assert "## Slide 1: Token Optimization Pitch" in result.markdown
    assert "- Reduce LLM payload noise" in result.markdown
    assert "  - Works 100% offline" in result.markdown
    assert "> **Notes:** Emphasize privacy benefits." in result.markdown
    assert "## Slide 2: Pricing Matrix" in result.markdown
    assert "| Tier | Price |" in result.markdown


def test_html_conversion_strips_scripts_styles_base64_and_achieves_high_savings(
    sample_files: dict[str, Path],
) -> None:
    pipeline = ConversionPipeline()
    result = pipeline.convert_file(sample_files["html"])

    assert result.format_name == "HTML"
    assert "# Quarterly Update" in result.markdown
    assert "tracking payload" not in result.markdown
    assert "base64" not in result.markdown
    assert "javascript:" not in result.markdown
    assert "[Valid](https://example.com)" in result.markdown
    assert "[Image: Revenue Chart]" in result.markdown
    assert "| Item | Qty |" in result.markdown
    assert result.metrics.reduction_percent > 60.0


def test_csv_tsv_xml_json_txt_conversions(sample_files: dict[str, Path]) -> None:
    pipeline = ConversionPipeline()

    csv_res = pipeline.convert_file(sample_files["csv"])
    assert "| Name | Score |" in csv_res.markdown
    assert "| Alice | 95 |" in csv_res.markdown

    tsv_res = pipeline.convert_file(sample_files["tsv"])
    assert "| Key | Value |" in tsv_res.markdown

    xml_res = pipeline.convert_file(sample_files["xml"])
    assert "**host**: localhost" in xml_res.markdown
    assert xml_res.metrics.tokens_saved >= 0

    json_res = pipeline.convert_file(sample_files["json"])
    assert "**app:** Doc2MD" in json_res.markdown
    assert "empty" not in json_res.markdown

    txt_res = pipeline.convert_file(
        sample_files["txt"],
        ConversionOptions(include_frontmatter=True),
    )
    assert txt_res.markdown.startswith("---\n")
    assert "Helloworld!" in txt_res.markdown
    assert txt_res.metrics.hidden_chars_stripped == 2
