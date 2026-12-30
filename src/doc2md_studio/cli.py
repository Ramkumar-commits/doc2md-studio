"""Command-line interface for Doc2MD Studio."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from doc2md_studio import __version__
from doc2md_studio.engine.pipeline import ConversionPipeline
from doc2md_studio.exceptions import Doc2MDError
from doc2md_studio.models import ConversionOptions, ConversionResult, RedactionConfig
from doc2md_studio.security.fs_guard import (
    SUPPORTED_EXTENSIONS,
    atomic_write_contained,
    sanitize_output_filename,
)


def _discover_inputs(raw_inputs: Sequence[str]) -> list[Path]:
    discovered: list[Path] = []
    seen: set[Path] = set()
    for entry in raw_inputs:
        path = Path(entry)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if (
                    child.is_file()
                    and not child.is_symlink()
                    and child.suffix.lower() in SUPPORTED_EXTENSIONS
                ):
                    resolved = child.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        discovered.append(child)
        else:
            discovered.append(path)
    return discovered


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="doc2md",
        description="Convert PDF, DOCX, XLSX, PPTX, HTML, CSV, XML, and JSON to clean LLM-ready Markdown offline.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"doc2md-studio {__version__}",
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="Input file(s) or folder(s) to convert recursively.",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=None,
        help="Write each converted Markdown file into this directory.",
    )
    parser.add_argument(
        "--merge",
        type=Path,
        default=None,
        help="Merge all converted files into one LLM-ready Markdown bundle.",
    )
    parser.add_argument(
        "--chunk-tokens",
        type=int,
        default=None,
        help="Split output into context-window-safe chunks of at most N tokens (min 32).",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=120,
        help="Token overlap between consecutive chunks (default: 120).",
    )
    parser.add_argument(
        "--frontmatter",
        action="store_true",
        help="Include YAML frontmatter metadata at the top of each Markdown file.",
    )
    parser.add_argument(
        "--keep-headers-footers",
        action="store_true",
        help="Disable automatic PDF running header/footer deduplication.",
    )
    parser.add_argument(
        "--keep-empty-cells",
        action="store_true",
        help="Disable pruning of empty Excel/CSV rows and columns.",
    )
    parser.add_argument(
        "--redact-all",
        action="store_true",
        help="Enable all local PII & secret redaction rules.",
    )
    parser.add_argument("--redact-emails", action="store_true", help="Redact email addresses.")
    parser.add_argument("--redact-phones", action="store_true", help="Redact phone numbers.")
    parser.add_argument("--redact-cards", action="store_true", help="Redact Luhn-valid card numbers.")
    parser.add_argument("--redact-secrets", action="store_true", help="Redact API keys & private keys.")
    parser.add_argument("--redact-ips", action="store_true", help="Redact IPv4 addresses.")
    parser.add_argument("--redact-ssn", action="store_true", help="Redact US SSNs.")
    parser.add_argument(
        "--json-report",
        action="store_true",
        help="Print structured JSON conversion metrics to stdout.",
    )
    return parser


def _result_to_dict(result: ConversionResult, output_path: Path | None = None) -> dict[str, Any]:
    return {
        "source": str(result.source_path),
        "output": str(output_path) if output_path else None,
        "format": result.format_name,
        "baseline_tokens": result.metrics.baseline_tokens,
        "markdown_tokens": result.metrics.markdown_tokens,
        "tokens_saved": result.metrics.tokens_saved,
        "reduction_percent": result.metrics.reduction_percent,
        "cost_saved_usd_per_100_runs": result.metrics.estimated_cost_saved_usd_per_100_runs,
        "redactions_applied": result.metrics.redactions_applied,
        "hidden_chars_stripped": result.metrics.hidden_chars_stripped,
        "chunks": len(result.chunks),
        "warnings": list(result.warnings),
    }


def _build_redaction(args: argparse.Namespace) -> RedactionConfig:
    if args.redact_all:
        return RedactionConfig.all_enabled()
    return RedactionConfig(
        redact_emails=bool(args.redact_emails),
        redact_phones=bool(args.redact_phones),
        redact_cards=bool(args.redact_cards),
        redact_secrets=bool(args.redact_secrets),
        redact_ips=bool(args.redact_ips),
        redact_ssn=bool(args.redact_ssn),
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Execute the Doc2MD Studio CLI and return an exit status code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    input_paths = _discover_inputs(args.inputs)
    if not input_paths:
        print("No supported input files found.", file=sys.stderr)
        return 2

    options = ConversionOptions(
        deduplicate_headers_footers=not args.keep_headers_footers,
        prune_empty_cells=not args.keep_empty_cells,
        include_frontmatter=bool(args.frontmatter),
        chunk_max_tokens=args.chunk_tokens,
        chunk_overlap_tokens=args.chunk_overlap,
        redaction=_build_redaction(args),
    )

    pipeline = ConversionPipeline()
    try:
        results = pipeline.convert_batch(input_paths, options)
    except (Doc2MDError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    written_outputs: list[Path | None] = []
    try:
        for res in results:
            out_path: Path | None = None
            if args.output_dir is not None:
                safe_name = sanitize_output_filename(f"{res.source_path.stem}.md")
                out_path = atomic_write_contained(args.output_dir, safe_name, res.markdown)
                if res.chunks and len(res.chunks) > 1:
                    chunk_dir = args.output_dir / sanitize_output_filename(
                        f"{res.source_path.stem}_chunks", fallback="chunks"
                    )
                    for chunk in res.chunks:
                        chunk_name = sanitize_output_filename(
                            f"chunk_{chunk.index:03d}_of_{chunk.total:03d}.md"
                        )
                        atomic_write_contained(chunk_dir, chunk_name, chunk.content)
            written_outputs.append(out_path)

        merge_path: Path | None = None
        if args.merge is not None:
            merged_md = pipeline.merge_results_for_llm(results)
            target_dir = args.merge.parent if str(args.merge.parent) else Path(".")
            merge_name = sanitize_output_filename(args.merge.name, fallback="bundle.md")
            merge_path = atomic_write_contained(target_dir, merge_name, merged_md)
    except Doc2MDError as exc:
        print(f"Output error: {exc}", file=sys.stderr)
        return 2

    if args.json_report:
        payload = {
            "files": [
                _result_to_dict(res, out) for res, out in zip(results, written_outputs, strict=True)
            ],
            "merged_bundle": str(merge_path) if merge_path else None,
        }
        print(json.dumps(payload, indent=2))
        return 0

    header = f"{'File':<30} {'Type':<8} {'Baseline':>10} {'Markdown':>10} {'Saved':>8}"
    print(header)
    print("-" * len(header))
    for res, out_path in zip(results, written_outputs, strict=True):
        m = res.metrics
        name = res.source_path.name
        if len(name) > 29:
            name = name[:26] + "..."
        print(
            f"{name:<30} {res.format_name:<8} {m.baseline_tokens:>10,} "
            f"{m.markdown_tokens:>10,} {m.reduction_percent:>7.1f}%"
        )
        if out_path is not None:
            print(f"  -> {out_path}")
    if merge_path is not None:
        print(f"\nMerged LLM bundle -> {merge_path}")
    elif args.output_dir is None and len(results) == 1:
        print("\n" + results[0].markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
