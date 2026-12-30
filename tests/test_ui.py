"""Tests for AppViewModel workflows and Tkinter Doc2MDApp smoke test."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

import pytest

from doc2md_studio.exceptions import TierLimitError
from doc2md_studio.models import EditionTier
from doc2md_studio.ui.app_window import Doc2MDApp
from doc2md_studio.ui.viewmodel import AppViewModel


def test_viewmodel_batch_convert_kpis_and_exports(
    sample_files: dict[str, Path],
    tmp_path: Path,
) -> None:
    vm = AppViewModel()
    added = vm.add_files([sample_files["html"], sample_files["csv"], sample_files["docx"]])
    assert added == 3
    # Duplicate ignored
    assert vm.add_files([sample_files["html"]]) == 0

    results = vm.convert_all()
    assert len(results) == 3

    summary = vm.get_dashboard_summary()
    assert summary.total_files == 3
    assert summary.total_tokens_saved > 0
    assert summary.overall_reduction_percent > 30.0
    assert "# Quarterly Update" in vm.format_for_clipboard()

    single_out = vm.export_selected(tmp_path / "single.md")
    assert single_out.exists()

    batch_out = vm.export_batch_folder(tmp_path / "batch")
    assert len(batch_out) == 3

    bundle_out = vm.export_merged_bundle(tmp_path / "all_in_one.md")
    assert bundle_out.exists()
    assert "Table of Contents" in bundle_out.read_text(encoding="utf-8")


def test_viewmodel_free_edition_blocks_batch_and_merge(
    sample_files: dict[str, Path],
    tmp_path: Path,
) -> None:
    vm = AppViewModel()
    vm.set_edition(EditionTier.FREE)
    vm.add_files([sample_files["html"], sample_files["csv"]])

    with pytest.raises(TierLimitError):
        vm.convert_all(enforce_tier=True)

    # Single file succeeds in Free edition
    vm.clear_queue()
    vm.add_files([sample_files["csv"]])
    assert len(vm.convert_all(enforce_tier=True)) == 1

    with pytest.raises(TierLimitError):
        vm.export_merged_bundle(tmp_path / "blocked.md")


def test_tkinter_app_smoke_construct_and_destroy() -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Headless environment without display server")
    root.withdraw()
    app = Doc2MDApp(root=root)
    root.update_idletasks()
    app._toggle_theme()
    app._toggle_edition()
    app._on_clear()
    root.update_idletasks()
    root.destroy()


def test_viewmodel_add_folder_sync_and_error_handling(
    sample_files: dict[str, Path],
    tmp_path: Path,
) -> None:
    folder = sample_files["csv"].parent
    vm = AppViewModel()
    added = vm.add_folder(folder)
    assert added >= 5

    # Unsupported extension ignored
    ignored = tmp_path / "ignore.bin"
    ignored.write_bytes(b"\x00\x01")
    assert vm.add_files([ignored]) == 0
    assert vm.add_folder(ignored) == 0

    vm.clear_queue()
    bad_pdf = tmp_path / "broken.pdf"
    bad_pdf.write_text("not really pdf", encoding="utf-8")
    vm.add_files([bad_pdf, sample_files["csv"]])
    results = vm.convert_all()
    assert len(results) == 1
    assert vm.entries[0].status == "Error"
    assert vm.entries[0].error_message
    assert vm.entries[1].status == "Done"

    vm.selected_index = 999
    assert vm.get_selected_entry() is None
    assert vm.format_for_clipboard() == ""


def test_tkinter_app_populates_rows_and_preview(sample_files: dict[str, Path]) -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Headless environment without display server")
    root.withdraw()
    vm = AppViewModel()
    vm.add_files([sample_files["html"], sample_files["docx"]])
    vm.chunk_max_tokens = 64
    vm.convert_all()
    app = Doc2MDApp(root=root, viewmodel=vm)
    app.var_chunk_label.set("4K tokens")
    app._sync_options()
    app._refresh_all()
    app._next_chunk()
    app._prev_chunk()
    root.update_idletasks()
    root.destroy()

