"""Tests for ConversionPipeline tier enforcement, merging, and CLI workflows."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from doc2md_studio.cli import main as cli_main
from doc2md_studio.engine.pipeline import ConversionPipeline
from doc2md_studio.exceptions import TierLimitError
from doc2md_studio.models import ConversionOptions, EditionTier, RedactionConfig


def test_pipeline_free_tier_limits(sample_files: dict[str, Path]) -> None:
    pipeline = ConversionPipeline()
    with pytest.raises(TierLimitError, match="Batch conversion"):
        pipeline.convert_batch(
            [sample_files["html"], sample_files["csv"]],
            tier=EditionTier.FREE,
            enforce_tier=True,
        )

    with pytest.raises(TierLimitError, match="redaction"):
        pipeline.convert_batch(
            [sample_files["txt"]],
            ConversionOptions(redaction=RedactionConfig(redact_emails=True)),
            tier=EditionTier.FREE,
            enforce_tier=True,
        )

    with pytest.raises(TierLimitError, match="chunking"):
        pipeline.convert_batch(
            [sample_files["txt"]],
            ConversionOptions(chunk_max_tokens=500),
            tier=EditionTier.FREE,
            enforce_tier=True,
        )


def test_pipeline_merge_bundle(sample_files: dict[str, Path]) -> None:
    pipeline = ConversionPipeline()
    results = pipeline.convert_batch([sample_files["html"], sample_files["csv"]])
    bundle = pipeline.merge_results_for_llm(results)

    assert "Table of Contents" in bundle
    assert "page.html" in bundle
    assert "data.csv" in bundle
    assert "Document 1:" in bundle
    assert "Document 2:" in bundle


def test_cli_json_report_output_dir_and_merge(
    sample_files: dict[str, Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out_dir = tmp_path / "exported"
    bundle_file = tmp_path / "merged" / "bundle.md"

    code = cli_main(
        [
            str(sample_files["html"]),
            str(sample_files["docx"]),
            "-o",
            str(out_dir),
            "--merge",
            str(bundle_file),
            "--redact-all",
            "--chunk-tokens",
            "80",
            "--json-report",
        ]
    )
    assert code == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert len(data["files"]) == 2
    assert (out_dir / "page.md").exists()
    assert (out_dir / "arch.md").exists()
    assert bundle_file.exists()


def test_cli_returns_nonzero_on_invalid_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bad = tmp_path / "bad.pdf"
    bad.write_text("not a pdf", encoding="utf-8")
    code = cli_main([str(bad)])
    assert code == 2
    err = capsys.readouterr().err
    assert "Error:" in err


def test_cli_directory_discovery_and_table_output(
    sample_files: dict[str, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder = sample_files["csv"].parent
    code = cli_main([str(folder)])
    assert code == 0
    out = capsys.readouterr().out
    assert "Baseline" in out
    assert "page.html" in out
    assert "report.pdf" in out


def test_cli_single_file_prints_markdown(
    sample_files: dict[str, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = cli_main([str(sample_files["csv"])])
    assert code == 0
    out = capsys.readouterr().out
    assert "| Name | Score |" in out

