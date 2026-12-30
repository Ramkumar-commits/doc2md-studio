"""Pure-Python, GUI-independent view model for Doc2MD Studio desktop workflows."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from doc2md_studio.engine.pipeline import ConversionPipeline
from doc2md_studio.exceptions import TierLimitError
from doc2md_studio.models import (
    ConversionOptions,
    ConversionResult,
    EditionTier,
    RedactionConfig,
)
from doc2md_studio.security.fs_guard import (
    SUPPORTED_EXTENSIONS,
    atomic_write_contained,
    sanitize_output_filename,
)
from doc2md_studio.ui.licensing import LicenseManager


@dataclass(frozen=True, slots=True)
class DashboardSummary:
    """Aggregate KPI values displayed in the desktop dashboard header."""

    total_files: int
    total_baseline_tokens: int
    total_markdown_tokens: int
    total_tokens_saved: int
    overall_reduction_percent: float
    total_redactions: int
    total_hidden_chars_stripped: int
    estimated_cost_saved_usd_per_100_runs: float


@dataclass(slots=True)
class QueueEntry:
    """One row tracked in the UI file queue."""

    path: Path
    status: str = "Queued"
    result: ConversionResult | None = None
    error_message: str = ""


@dataclass(slots=True)
class AppViewModel:
    """Testable application state and command controller decoupled from Tkinter."""

    pipeline: ConversionPipeline = field(default_factory=ConversionPipeline)
    license_manager: LicenseManager = field(default_factory=LicenseManager)
    entries: list[QueueEntry] = field(default_factory=list)
    selected_index: int | None = None

    # Option state bound to UI checkboxes / dropdowns
    deduplicate_headers_footers: bool = True
    prune_empty_cells: bool = True
    strip_hidden_unicode: bool = True
    sanitize_links: bool = True
    include_frontmatter: bool = False
    redact_emails: bool = False
    redact_phones: bool = False
    redact_cards: bool = False
    redact_secrets: bool = False
    redact_ips: bool = False
    redact_ssn: bool = False
    chunk_max_tokens: int | None = None
    chunk_overlap_tokens: int = 120

    def build_options(self) -> ConversionOptions:
        """Build an immutable ConversionOptions snapshot from current UI toggles."""
        redaction = RedactionConfig(
            redact_emails=self.redact_emails,
            redact_phones=self.redact_phones,
            redact_cards=self.redact_cards,
            redact_secrets=self.redact_secrets,
            redact_ips=self.redact_ips,
            redact_ssn=self.redact_ssn,
        )
        return ConversionOptions(
            strip_hidden_unicode=self.strip_hidden_unicode,
            sanitize_links=self.sanitize_links,
            deduplicate_headers_footers=self.deduplicate_headers_footers,
            prune_empty_cells=self.prune_empty_cells,
            include_frontmatter=self.include_frontmatter,
            chunk_max_tokens=self.chunk_max_tokens,
            chunk_overlap_tokens=self.chunk_overlap_tokens,
            redaction=redaction,
        )

    def add_files(self, paths: Sequence[Path]) -> int:
        """Add supported unique files to the queue and return how many were added."""
        existing = {entry.path.resolve(strict=False) for entry in self.entries}
        added = 0
        for raw_path in paths:
            if raw_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            resolved = raw_path.resolve(strict=False)
            if resolved in existing:
                continue
            existing.add(resolved)
            self.entries.append(QueueEntry(path=raw_path))
            added += 1
        if self.selected_index is None and self.entries:
            self.selected_index = 0
        return added

    def add_folder(self, folder: Path) -> int:
        """Recursively enqueue all supported non-symlink files inside folder."""
        if not folder.is_dir():
            return 0
        found = [
            child
            for child in sorted(folder.rglob("*"))
            if (
                child.is_file()
                and not child.is_symlink()
                and child.suffix.lower() in SUPPORTED_EXTENSIONS
            )
        ]
        return self.add_files(found)

    def clear_queue(self) -> None:
        """Remove all queued files and results."""
        self.entries.clear()
        self.selected_index = None

    def set_edition(self, tier: EditionTier) -> None:
        """Switch Free/Pro preview edition."""
        self.license_manager.set_tier(tier)

    def convert_all(
        self,
        *,
        enforce_tier: bool = True,
        progress_callback: Callable[[int, int, Path], None] | None = None,
    ) -> list[ConversionResult]:
        """Convert every queued file according to current options and edition tier."""
        if not self.entries:
            return []

        opts = self.build_options()
        if enforce_tier and not self.license_manager.is_pro:
            if len(self.entries) > 1:
                raise TierLimitError(
                    "Free Edition converts 1 file at a time. Switch to Pro for batch folders."
                )
            if opts.redaction.any_enabled():
                raise TierLimitError("Local PII & secret redaction is a Pro Edition feature.")
            if opts.chunk_max_tokens is not None:
                raise TierLimitError("Smart context-window chunking is a Pro Edition feature.")

        results: list[ConversionResult] = []
        total = len(self.entries)
        for idx, entry in enumerate(self.entries, start=1):
            if progress_callback is not None:
                progress_callback(idx, total, entry.path)
            entry.status = "Converting..."
            try:
                res = self.pipeline.convert_file(entry.path, opts)
            except Exception as exc:
                entry.status = "Error"
                entry.result = None
                entry.error_message = str(exc)
            else:
                entry.status = "Done"
                entry.result = res
                entry.error_message = ""
                results.append(res)
        return results

    def get_results(self) -> list[ConversionResult]:
        """Return all completed ConversionResult objects in queue order."""
        return [entry.result for entry in self.entries if entry.result is not None]

    def get_selected_entry(self) -> QueueEntry | None:
        """Return the currently selected queue entry, if any."""
        if self.selected_index is None:
            return None
        if 0 <= self.selected_index < len(self.entries):
            return self.entries[self.selected_index]
        return None

    def get_dashboard_summary(self) -> DashboardSummary:
        """Compute aggregate KPI metrics across all completed conversions."""
        results = self.get_results()
        if not results:
            return DashboardSummary(0, 0, 0, 0, 0.0, 0, 0, 0.0)

        baseline = sum(r.metrics.baseline_tokens for r in results)
        md_tokens = sum(r.metrics.markdown_tokens for r in results)
        saved = sum(r.metrics.tokens_saved for r in results)
        pct = round((saved / baseline) * 100.0, 1) if baseline > 0 else 0.0
        redactions = sum(r.metrics.redactions_applied for r in results)
        hidden = sum(r.metrics.hidden_chars_stripped for r in results)
        cost_saved = round(
            sum(r.metrics.estimated_cost_saved_usd_per_100_runs for r in results),
            4,
        )
        return DashboardSummary(
            total_files=len(results),
            total_baseline_tokens=baseline,
            total_markdown_tokens=md_tokens,
            total_tokens_saved=saved,
            overall_reduction_percent=pct,
            total_redactions=redactions,
            total_hidden_chars_stripped=hidden,
            estimated_cost_saved_usd_per_100_runs=cost_saved,
        )

    def format_for_clipboard(self) -> str:
        """Return clean Markdown for the selected file (or empty string if none)."""
        entry = self.get_selected_entry()
        if entry is None or entry.result is None:
            return ""
        return entry.result.markdown

    def export_selected(self, destination_file: Path) -> Path:
        """Atomically save the selected converted Markdown document."""
        entry = self.get_selected_entry()
        if entry is None or entry.result is None:
            raise ValueError("No converted file selected to export.")
        target_dir = destination_file.parent if str(destination_file.parent) else Path(".")
        safe_name = sanitize_output_filename(destination_file.name, fallback="output.md")
        return atomic_write_contained(target_dir, safe_name, entry.result.markdown)

    def export_batch_folder(self, target_dir: Path) -> list[Path]:
        """Export every converted file (and multi-chunk subfolders) into target_dir."""
        results = self.get_results()
        if not results:
            raise ValueError("No converted files available to export.")
        written: list[Path] = []
        for res in results:
            safe_name = sanitize_output_filename(f"{res.source_path.stem}.md")
            out_path = atomic_write_contained(target_dir, safe_name, res.markdown)
            written.append(out_path)
            if len(res.chunks) > 1:
                chunk_dir = target_dir / sanitize_output_filename(
                    f"{res.source_path.stem}_chunks", fallback="chunks"
                )
                for chunk in res.chunks:
                    chunk_name = sanitize_output_filename(
                        f"chunk_{chunk.index:03d}_of_{chunk.total:03d}.md"
                    )
                    atomic_write_contained(chunk_dir, chunk_name, chunk.content)
        return written

    def export_merged_bundle(self, destination_file: Path) -> Path:
        """Merge all completed results into one LLM-ready Markdown bundle file."""
        results = self.get_results()
        if not results:
            raise ValueError("No converted files available to merge.")
        if not self.license_manager.is_pro:
            raise TierLimitError("Merged LLM bundle export requires Doc2MD Studio Pro.")
        merged = self.pipeline.merge_results_for_llm(results)
        target_dir = destination_file.parent if str(destination_file.parent) else Path(".")
        safe_name = sanitize_output_filename(destination_file.name, fallback="llm_bundle.md")
        return atomic_write_contained(target_dir, safe_name, merged)
