"""End-to-end offline conversion, hardening, redaction, metrics, and bundling pipeline."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from doc2md_studio.converters import ConverterRegistry
from doc2md_studio.engine.chunker import chunk_markdown
from doc2md_studio.engine.redactor import redact_pii
from doc2md_studio.engine.tokenizer import compute_metrics
from doc2md_studio.exceptions import TierLimitError
from doc2md_studio.models import (
    ChunkItem,
    ConversionOptions,
    ConversionResult,
    EditionTier,
)
from doc2md_studio.security.content_guard import (
    normalize_markdown_whitespace,
    strip_dangerous_unicode,
)
from doc2md_studio.security.fs_guard import validate_input_file


def _build_frontmatter(source_path: Path, format_name: str, baseline_tokens: int, md_tokens: int) -> str:
    safe_name = source_path.name.replace('"', "'")
    return (
        "---\n"
        f'source: "{safe_name}"\n'
        f'format: "{format_name}"\n'
        f"baseline_tokens: {baseline_tokens}\n"
        f"markdown_tokens: {md_tokens}\n"
        "---\n\n"
    )


class ConversionPipeline:
    """Orchestrates validation, conversion, sanitization, redaction, and chunking."""

    def __init__(self, registry: ConverterRegistry | None = None) -> None:
        self._registry = registry or ConverterRegistry()

    def convert_file(
        self,
        path: Path,
        options: ConversionOptions | None = None,
    ) -> ConversionResult:
        """Convert a single validated file into hardened, LLM-ready Markdown."""
        opts = options or ConversionOptions()
        validated = validate_input_file(path, max_bytes=opts.max_file_size_bytes)
        raw_source_bytes = validated.stat().st_size

        converter = self._registry.get(validated)
        markdown, baseline_tokens, warnings = converter.convert(validated, opts)

        hidden_removed = 0
        if opts.strip_hidden_unicode and markdown:
            markdown, hidden_removed = strip_dangerous_unicode(markdown)
            if hidden_removed > 0:
                warnings.append(
                    f"Stripped {hidden_removed} hidden/bidi control character(s)."
                )

        redactions_applied = 0
        if opts.redaction.any_enabled() and markdown:
            markdown, redactions_applied = redact_pii(markdown, opts.redaction)
            if redactions_applied > 0:
                warnings.append(f"Redacted {redactions_applied} sensitive PII/secret item(s).")

        markdown = normalize_markdown_whitespace(markdown)

        metrics = compute_metrics(
            raw_source_bytes=raw_source_bytes,
            markdown=markdown,
            baseline_tokens=baseline_tokens,
            redactions_applied=redactions_applied,
            hidden_chars_stripped=hidden_removed,
        )

        if opts.include_frontmatter:
            frontmatter = _build_frontmatter(
                validated,
                converter.format_label,
                metrics.baseline_tokens,
                metrics.markdown_tokens,
            )
            markdown = frontmatter + markdown

        chunks: tuple[ChunkItem, ...] = ()
        if opts.chunk_max_tokens is not None and markdown:
            chunks = chunk_markdown(
                markdown,
                max_tokens=opts.chunk_max_tokens,
                overlap_tokens=opts.chunk_overlap_tokens,
            )

        return ConversionResult(
            source_path=validated,
            format_name=converter.format_label,
            markdown=markdown,
            metrics=metrics,
            chunks=chunks,
            warnings=tuple(warnings),
        )

    def convert_batch(
        self,
        paths: Sequence[Path],
        options: ConversionOptions | None = None,
        *,
        tier: EditionTier = EditionTier.PRO,
        enforce_tier: bool = False,
        progress_callback: Callable[[int, int, Path], None] | None = None,
    ) -> list[ConversionResult]:
        """Convert multiple files sequentially with optional tier gating and progress."""
        opts = options or ConversionOptions()
        if enforce_tier and tier == EditionTier.FREE:
            if len(paths) > 1:
                raise TierLimitError(
                    "Batch conversion of multiple files requires Doc2MD Studio Pro."
                )
            if opts.redaction.any_enabled():
                raise TierLimitError("Local PII & secret redaction requires Doc2MD Studio Pro.")
            if opts.chunk_max_tokens is not None:
                raise TierLimitError("Smart context-window chunking requires Doc2MD Studio Pro.")

        results: list[ConversionResult] = []
        total = len(paths)
        for index, item_path in enumerate(paths, start=1):
            if progress_callback is not None:
                progress_callback(index, total, item_path)
            results.append(self.convert_file(item_path, opts))
        return results

    @staticmethod
    def merge_results_for_llm(results: Sequence[ConversionResult]) -> str:
        """Combine multiple ConversionResult objects into one clean LLM-ready bundle."""
        if not results:
            return ""

        total_baseline = sum(r.metrics.baseline_tokens for r in results)
        total_md = sum(r.metrics.markdown_tokens for r in results)
        total_saved = max(0, total_baseline - total_md)
        pct = round((total_saved / total_baseline) * 100.0, 1) if total_baseline > 0 else 0.0

        lines: list[str] = [
            "# Doc2MD Studio — Combined LLM Context Bundle",
            "",
            f"- **Documents included:** {len(results)}",
            f"- **Baseline tokens:** {total_baseline:,}",
            f"- **Clean Markdown tokens:** {total_md:,}",
            f"- **Estimated tokens saved:** {total_saved:,} ({pct:.1f}%)",
            "",
            "## Table of Contents",
            "",
        ]
        for idx, res in enumerate(results, start=1):
            lines.append(
                f"{idx}. **{res.source_path.name}** ({res.format_name}, "
                f"{res.metrics.markdown_tokens:,} tokens)"
            )

        for idx, res in enumerate(results, start=1):
            lines.extend(
                [
                    "",
                    "---",
                    "",
                    f"# Document {idx}: {res.source_path.name}",
                    "",
                    res.markdown.strip(),
                ]
            )
        return "\n".join(lines).strip() + "\n"
