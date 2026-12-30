"""Windows 11 Fluent-styled Tkinter desktop application for Doc2MD Studio."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from doc2md_studio import __version__
from doc2md_studio.exceptions import TierLimitError
from doc2md_studio.models import EditionTier
from doc2md_studio.ui.theme import DARK_THEME, LIGHT_THEME, ThemePalette
from doc2md_studio.ui.viewmodel import AppViewModel

_CHUNK_CHOICES: dict[str, int | None] = {
    "Off": None,
    "4K tokens": 4_000,
    "8K tokens": 8_000,
    "32K tokens": 32_000,
    "128K tokens": 128_000,
}

_FILE_DIALOG_TYPES = [
    (
        "Supported Documents",
        "*.pdf *.docx *.xlsx *.pptx *.html *.htm *.csv *.tsv *.json *.xml *.txt *.md *.log",
    ),
    ("PDF Files", "*.pdf"),
    ("Office Documents", "*.docx *.xlsx *.pptx"),
    ("Web & Data", "*.html *.htm *.csv *.tsv *.json *.xml"),
    ("Text & Markdown", "*.txt *.md *.log"),
    ("All Files", "*.*"),
]


class Doc2MDApp:
    """Main desktop window coordinating background conversions and live previews."""

    def __init__(
        self,
        root: tk.Tk | None = None,
        viewmodel: AppViewModel | None = None,
    ) -> None:
        self.root = root if root is not None else tk.Tk()
        self.vm = viewmodel if viewmodel is not None else AppViewModel()
        self.palette: ThemePalette = DARK_THEME
        self._events: queue.Queue[tuple[str, object]] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._selected_chunk_idx = 0

        self.root.title(f"Doc2MD Studio v{__version__} — Offline LLM Token Optimizer")
        self.root.geometry("1260x800")
        self.root.minsize(980, 640)

        self._init_vars()
        self._build_layout()
        self._apply_theme()
        self._refresh_all()

    def _init_vars(self) -> None:
        self.var_dedup = tk.BooleanVar(value=self.vm.deduplicate_headers_footers)
        self.var_prune = tk.BooleanVar(value=self.vm.prune_empty_cells)
        self.var_unicode = tk.BooleanVar(value=self.vm.strip_hidden_unicode)
        self.var_links = tk.BooleanVar(value=self.vm.sanitize_links)
        self.var_frontmatter = tk.BooleanVar(value=self.vm.include_frontmatter)
        self.var_redact_all = tk.BooleanVar(value=False)
        self.var_chunk_label = tk.StringVar(value="Off")
        self.var_status = tk.StringVar(value="Ready — 100% offline, zero data leaves your PC.")

        self.var_kpi_files = tk.StringVar(value="0")
        self.var_kpi_md_tokens = tk.StringVar(value="0")
        self.var_kpi_saved = tk.StringVar(value="0.0%")
        self.var_kpi_shield = tk.StringVar(value="0")

    def _build_layout(self) -> None:
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")

        self.main_frame = ttk.Frame(self.root, padding=14)
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # Header
        header = ttk.Frame(self.main_frame)
        header.pack(fill=tk.X, pady=(0, 12))

        title_box = ttk.Frame(header)
        title_box.pack(side=tk.LEFT)
        self.lbl_title = ttk.Label(
            title_box,
            text="Doc2MD Studio",
            font=("Segoe UI", 18, "bold"),
        )
        self.lbl_title.pack(anchor=tk.W)
        self.lbl_subtitle = ttk.Label(
            title_box,
            text="Offline LLM Token Optimizer & Hardened Document Converter",
            font=("Segoe UI", 9),
        )
        self.lbl_subtitle.pack(anchor=tk.W)

        header_actions = ttk.Frame(header)
        header_actions.pack(side=tk.RIGHT)
        self.btn_edition = ttk.Button(
            header_actions,
            text="PRO Edition",
            command=self._toggle_edition,
        )
        self.btn_edition.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_theme = ttk.Button(
            header_actions,
            text="Light Mode",
            command=self._toggle_theme,
        )
        self.btn_theme.pack(side=tk.LEFT)

        # KPI Cards
        kpi_row = ttk.Frame(self.main_frame)
        kpi_row.pack(fill=tk.X, pady=(0, 12))
        self._kpi_cards: list[tuple[tk.Frame, tk.Label, tk.Label]] = []
        for idx, (label, var) in enumerate(
            [
                ("Files Converted", self.var_kpi_files),
                ("Clean MD Tokens", self.var_kpi_md_tokens),
                ("Tokens Saved", self.var_kpi_saved),
                ("Security Shield Items", self.var_kpi_shield),
            ]
        ):
            card = tk.Frame(kpi_row, bd=1, relief=tk.SOLID, padx=14, pady=10)
            card.pack(
                side=tk.LEFT,
                fill=tk.X,
                expand=True,
                padx=(0 if idx == 0 else 8, 0),
            )
            lbl_k = tk.Label(card, text=label, font=("Segoe UI", 9))
            lbl_k.pack(anchor=tk.W)
            lbl_v = tk.Label(card, textvariable=var, font=("Segoe UI", 16, "bold"))
            lbl_v.pack(anchor=tk.W, pady=(2, 0))
            self._kpi_cards.append((card, lbl_k, lbl_v))

        # Body split pane
        body = ttk.PanedWindow(self.main_frame, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True)

        left_pane = ttk.Frame(body, padding=(0, 0, 10, 0))
        right_pane = ttk.Frame(body, padding=(10, 0, 0, 0))
        body.add(left_pane, weight=1)
        body.add(right_pane, weight=2)

        # Left: Queue actions
        btn_row = ttk.Frame(left_pane)
        btn_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Button(btn_row, text="Add Files...", command=self._on_add_files).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(btn_row, text="Add Folder", command=self._on_add_folder).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(btn_row, text="Clear", command=self._on_clear).pack(side=tk.LEFT)
        self.btn_convert = ttk.Button(
            btn_row,
            text="Convert All",
            style="Accent.TButton",
            command=self._on_convert_all,
        )
        self.btn_convert.pack(side=tk.RIGHT)

        # Left: Optimization & Security Toggles
        opts_frame = ttk.LabelFrame(left_pane, text="Optimization & Security Guards", padding=10)
        opts_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Checkbutton(
            opts_frame,
            text="Strip repeated PDF headers/footers",
            variable=self.var_dedup,
            command=self._sync_options,
        ).pack(anchor=tk.W, pady=1)
        ttk.Checkbutton(
            opts_frame,
            text="Prune empty Excel/CSV rows & columns",
            variable=self.var_prune,
            command=self._sync_options,
        ).pack(anchor=tk.W, pady=1)
        ttk.Checkbutton(
            opts_frame,
            text="Strip hidden prompt-injection Unicode",
            variable=self.var_unicode,
            command=self._sync_options,
        ).pack(anchor=tk.W, pady=1)
        ttk.Checkbutton(
            opts_frame,
            text="Sanitize unsafe links (javascript:/data:/file:)",
            variable=self.var_links,
            command=self._sync_options,
        ).pack(anchor=tk.W, pady=1)
        ttk.Checkbutton(
            opts_frame,
            text="Include YAML frontmatter metadata",
            variable=self.var_frontmatter,
            command=self._sync_options,
        ).pack(anchor=tk.W, pady=1)
        ttk.Checkbutton(
            opts_frame,
            text="Redact PII & API secrets locally (PRO)",
            variable=self.var_redact_all,
            command=self._sync_options,
        ).pack(anchor=tk.W, pady=(4, 1))

        chunk_row = ttk.Frame(opts_frame)
        chunk_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(chunk_row, text="Smart Chunker (PRO):").pack(side=tk.LEFT)
        self.cmb_chunk = ttk.Combobox(
            chunk_row,
            textvariable=self.var_chunk_label,
            values=list(_CHUNK_CHOICES.keys()),
            state="readonly",
            width=14,
        )
        self.cmb_chunk.pack(side=tk.RIGHT)
        self.cmb_chunk.bind("<<ComboboxSelected>>", lambda _e: self._sync_options())

        # Left: Queue Treeview
        columns = ("file", "type", "baseline", "md", "saved", "status")
        self.tree = ttk.Treeview(left_pane, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("file", text="File")
        self.tree.heading("type", text="Type")
        self.tree.heading("baseline", text="Baseline")
        self.tree.heading("md", text="MD Tok")
        self.tree.heading("saved", text="Saved %")
        self.tree.heading("status", text="Status")

        self.tree.column("file", width=180, anchor=tk.W)
        self.tree.column("type", width=65, anchor=tk.CENTER)
        self.tree.column("baseline", width=75, anchor=tk.E)
        self.tree.column("md", width=70, anchor=tk.E)
        self.tree.column("saved", width=70, anchor=tk.E)
        self.tree.column("status", width=80, anchor=tk.CENTER)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select_row)

        # Right: Preview Notebook
        self.notebook = ttk.Notebook(right_pane)
        self.notebook.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        md_tab = ttk.Frame(self.notebook, padding=4)
        self.notebook.add(md_tab, text="Clean Markdown Preview")
        self.txt_preview = scrolledtext.ScrolledText(
            md_tab,
            wrap=tk.WORD,
            font=("Consolas", 10),
            relief=tk.FLAT,
            padx=10,
            pady=10,
        )
        self.txt_preview.pack(fill=tk.BOTH, expand=True)

        chunks_tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(chunks_tab, text="Smart Chunks Inspector")
        chunk_nav = ttk.Frame(chunks_tab)
        chunk_nav.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(chunk_nav, text="< Prev", command=self._prev_chunk).pack(side=tk.LEFT)
        self.lbl_chunk_info = ttk.Label(chunk_nav, text="No chunks generated.")
        self.lbl_chunk_info.pack(side=tk.LEFT, padx=10)
        ttk.Button(chunk_nav, text="Next >", command=self._next_chunk).pack(side=tk.LEFT)
        ttk.Button(chunk_nav, text="Copy Chunk", command=self._copy_chunk).pack(side=tk.RIGHT)
        self.txt_chunk = scrolledtext.ScrolledText(
            chunks_tab,
            wrap=tk.WORD,
            font=("Consolas", 10),
            relief=tk.FLAT,
            padx=10,
            pady=10,
        )
        self.txt_chunk.pack(fill=tk.BOTH, expand=True)

        # Right: Export action bar
        export_bar = ttk.Frame(right_pane)
        export_bar.pack(fill=tk.X)
        ttk.Button(
            export_bar,
            text="Copy Markdown for AI Chat",
            style="Accent.TButton",
            command=self._on_copy_markdown,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(export_bar, text="Save .md", command=self._on_export_selected).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(export_bar, text="Export Batch Folder", command=self._on_export_batch).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(export_bar, text="Export Merged Bundle", command=self._on_export_merged).pack(
            side=tk.LEFT
        )

        # Status bar
        status_bar = ttk.Frame(self.main_frame, padding=(0, 8, 0, 0))
        status_bar.pack(fill=tk.X)
        ttk.Label(status_bar, textvariable=self.var_status, font=("Segoe UI", 9)).pack(
            side=tk.LEFT
        )
        self.progress = ttk.Progressbar(status_bar, mode="determinate", length=200)
        self.progress.pack(side=tk.RIGHT)

    def _apply_theme(self) -> None:
        p = self.palette
        self.root.configure(bg=p.bg)
        self.style.configure("TFrame", background=p.bg)
        self.style.configure("TLabelframe", background=p.bg, foreground=p.fg)
        self.style.configure("TLabelframe.Label", background=p.bg, foreground=p.fg)
        self.style.configure("TLabel", background=p.bg, foreground=p.fg)
        self.style.configure("TCheckbutton", background=p.bg, foreground=p.fg)
        self.style.map("TCheckbutton", background=[("active", p.surface_alt)])
        self.style.configure("TButton", background=p.surface, foreground=p.fg, padding=(10, 5))
        self.style.map("TButton", background=[("active", p.surface_alt)])
        self.style.configure(
            "Accent.TButton",
            background=p.accent,
            foreground=p.accent_fg,
            padding=(12, 5),
        )
        self.style.map("Accent.TButton", background=[("active", p.accent_hover)])
        self.style.configure(
            "Treeview",
            background=p.surface,
            fieldbackground=p.surface,
            foreground=p.fg,
            rowheight=26,
        )
        self.style.configure("Treeview.Heading", background=p.surface_alt, foreground=p.fg)
        self.style.configure("TNotebook", background=p.bg)
        self.style.configure("TNotebook.Tab", background=p.surface, foreground=p.fg, padding=(12, 5))
        self.style.map("TNotebook.Tab", background=[("selected", p.accent)], foreground=[("selected", p.accent_fg)])

        self.lbl_subtitle.configure(foreground=p.fg_muted)
        self.btn_theme.configure(text="Light Mode" if p.name == "dark" else "Dark Mode")
        for card, lbl_k, lbl_v in self._kpi_cards:
            card.configure(bg=p.surface, highlightbackground=p.border, highlightcolor=p.border)
            lbl_k.configure(bg=p.surface, fg=p.fg_muted)
            lbl_v.configure(bg=p.surface, fg=p.fg)

        for editor in (self.txt_preview, self.txt_chunk):
            editor.configure(
                bg=p.editor_bg,
                fg=p.editor_fg,
                insertbackground=p.fg,
                selectbackground=p.accent,
            )

    def _sync_options(self) -> None:
        self.vm.deduplicate_headers_footers = self.var_dedup.get()
        self.vm.prune_empty_cells = self.var_prune.get()
        self.vm.strip_hidden_unicode = self.var_unicode.get()
        self.vm.sanitize_links = self.var_links.get()
        self.vm.include_frontmatter = self.var_frontmatter.get()
        redact = self.var_redact_all.get()
        self.vm.redact_emails = redact
        self.vm.redact_phones = redact
        self.vm.redact_cards = redact
        self.vm.redact_secrets = redact
        self.vm.redact_ips = redact
        self.vm.redact_ssn = redact
        self.vm.chunk_max_tokens = _CHUNK_CHOICES.get(self.var_chunk_label.get())

    def _toggle_theme(self) -> None:
        self.palette = LIGHT_THEME if self.palette.name == "dark" else DARK_THEME
        self._apply_theme()

    def _toggle_edition(self) -> None:
        next_tier = EditionTier.FREE if self.vm.license_manager.is_pro else EditionTier.PRO
        self.vm.set_edition(next_tier)
        self.btn_edition.configure(
            text="PRO Edition" if next_tier == EditionTier.PRO else "FREE Preview"
        )
        self.var_status.set(f"Switched to {next_tier.value.upper()} Edition preview.")

    def _on_add_files(self) -> None:
        raw_paths = filedialog.askopenfilenames(
            title="Select documents to convert to Markdown",
            filetypes=_FILE_DIALOG_TYPES,
        )
        if not raw_paths:
            return
        added = self.vm.add_files([Path(p) for p in raw_paths])
        self.var_status.set(f"Added {added} file(s) to queue.")
        self._refresh_all()

    def _on_add_folder(self) -> None:
        folder = filedialog.askdirectory(title="Select folder to convert recursively")
        if not folder:
            return
        added = self.vm.add_folder(Path(folder))
        self.var_status.set(f"Added {added} supported file(s) from folder.")
        self._refresh_all()

    def _on_clear(self) -> None:
        self.vm.clear_queue()
        self._selected_chunk_idx = 0
        self.progress.configure(value=0)
        self.var_status.set("Queue cleared.")
        self._refresh_all()

    def _on_convert_all(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        if not self.vm.entries:
            messagebox.showinfo("Doc2MD Studio", "Add one or more files or a folder first.")
            return
        self._sync_options()
        self.btn_convert.configure(state=tk.DISABLED)
        self.progress.configure(maximum=len(self.vm.entries), value=0)
        self.var_status.set("Converting locally...")

        def run_job() -> None:
            try:
                results = self.vm.convert_all(
                    enforce_tier=True,
                    progress_callback=lambda idx, total, path: self._events.put(
                        ("progress", (idx, total, path.name))
                    ),
                )
            except TierLimitError as exc:
                self._events.put(("tier_error", str(exc)))
            except Exception as exc:
                self._events.put(("error", str(exc)))
            else:
                self._events.put(("done", len(results)))

        self._worker = threading.Thread(target=run_job, daemon=True)
        self._worker.start()
        self.root.after(50, self._poll_events)

    def _poll_events(self) -> None:
        finished = False
        while True:
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress" and isinstance(payload, tuple):
                idx, total, name = payload
                self.progress.configure(value=idx)
                self.var_status.set(f"Converting {idx}/{total}: {name}")
            elif kind == "tier_error":
                self.var_status.set(str(payload))
                messagebox.showwarning("Pro Feature", str(payload))
                finished = True
            elif kind == "error":
                self.var_status.set(f"Conversion error: {payload}")
                messagebox.showerror("Doc2MD Studio", str(payload))
                finished = True
            elif kind == "done":
                self.var_status.set(f"Completed {payload} file(s) locally.")
                finished = True

        if finished:
            self.btn_convert.configure(state=tk.NORMAL)
            self._selected_chunk_idx = 0
            self._refresh_all()
        else:
            self.root.after(50, self._poll_events)

    def _refresh_all(self) -> None:
        summary = self.vm.get_dashboard_summary()
        self.var_kpi_files.set(f"{summary.total_files:,}")
        self.var_kpi_md_tokens.set(f"{summary.total_markdown_tokens:,}")
        self.var_kpi_saved.set(f"{summary.overall_reduction_percent:.1f}%")
        self.var_kpi_shield.set(
            f"{summary.total_redactions + summary.total_hidden_chars_stripped:,}"
        )

        self.tree.delete(*self.tree.get_children())
        for idx, entry in enumerate(self.vm.entries):
            if entry.result is not None:
                m = entry.result.metrics
                self.tree.insert(
                    "",
                    tk.END,
                    iid=str(idx),
                    values=(
                        entry.path.name,
                        entry.result.format_name,
                        f"{m.baseline_tokens:,}",
                        f"{m.markdown_tokens:,}",
                        f"{m.reduction_percent:.1f}%",
                        entry.status,
                    ),
                )
            else:
                self.tree.insert(
                    "",
                    tk.END,
                    iid=str(idx),
                    values=(
                        entry.path.name,
                        entry.path.suffix.lstrip(".").upper(),
                        "-",
                        "-",
                        "-",
                        entry.status,
                    ),
                )

        if self.vm.selected_index is not None and self.tree.exists(str(self.vm.selected_index)):
            self.tree.selection_set(str(self.vm.selected_index))
        self._refresh_preview()

    def _on_select_row(self, _event: object) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        self.vm.selected_index = int(selection[0])
        self._selected_chunk_idx = 0
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        self.txt_preview.delete("1.0", tk.END)
        self.txt_chunk.delete("1.0", tk.END)
        entry = self.vm.get_selected_entry()
        if entry is None:
            self.lbl_chunk_info.configure(text="No file selected.")
            return
        if entry.result is None:
            message = entry.error_message or "Click 'Convert All' to generate clean Markdown."
            self.txt_preview.insert("1.0", message)
            self.lbl_chunk_info.configure(text="No chunks generated.")
            return

        self.txt_preview.insert("1.0", entry.result.markdown)
        chunks = entry.result.chunks
        if not chunks:
            self.lbl_chunk_info.configure(text="Enable Smart Chunker to inspect chunks.")
            return
        self._selected_chunk_idx = max(0, min(self._selected_chunk_idx, len(chunks) - 1))
        chunk = chunks[self._selected_chunk_idx]
        self.lbl_chunk_info.configure(
            text=f"Chunk {chunk.index}/{chunk.total} ({chunk.token_count:,} tokens)"
        )
        self.txt_chunk.insert("1.0", chunk.content)

    def _prev_chunk(self) -> None:
        self._selected_chunk_idx = max(0, self._selected_chunk_idx - 1)
        self._refresh_preview()

    def _next_chunk(self) -> None:
        entry = self.vm.get_selected_entry()
        if entry is not None and entry.result is not None and entry.result.chunks:
            self._selected_chunk_idx = min(
                len(entry.result.chunks) - 1,
                self._selected_chunk_idx + 1,
            )
            self._refresh_preview()

    def _copy_text(self, text: str, label: str) -> None:
        if not text:
            messagebox.showinfo("Doc2MD Studio", f"No {label} available to copy yet.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.var_status.set(f"Copied {label} to clipboard ({len(text):,} chars).")

    def _copy_chunk(self) -> None:
        entry = self.vm.get_selected_entry()
        if entry is None or entry.result is None or not entry.result.chunks:
            self._copy_text("", "chunk")
            return
        chunk = entry.result.chunks[self._selected_chunk_idx]
        self._copy_text(chunk.content, f"chunk {chunk.index}/{chunk.total}")

    def _on_copy_markdown(self) -> None:
        self._copy_text(self.vm.format_for_clipboard(), "Markdown")

    def _on_export_selected(self) -> None:
        entry = self.vm.get_selected_entry()
        if entry is None or entry.result is None:
            messagebox.showinfo("Doc2MD Studio", "Select a converted file first.")
            return
        dest = filedialog.asksaveasfilename(
            title="Save Clean Markdown",
            defaultextension=".md",
            initialfile=f"{entry.path.stem}.md",
            filetypes=[("Markdown", "*.md"), ("All Files", "*.*")],
        )
        if not dest:
            return
        saved = self.vm.export_selected(Path(dest))
        self.var_status.set(f"Saved Markdown to {saved}")

    def _on_export_batch(self) -> None:
        target = filedialog.askdirectory(title="Select output folder for converted .md files")
        if not target:
            return
        try:
            written = self.vm.export_batch_folder(Path(target))
        except Exception as exc:
            messagebox.showerror("Doc2MD Studio", str(exc))
            return
        self.var_status.set(f"Exported {len(written)} Markdown file(s) to {target}")

    def _on_export_merged(self) -> None:
        dest = filedialog.asksaveasfilename(
            title="Save Merged LLM Context Bundle",
            defaultextension=".md",
            initialfile="llm_context_bundle.md",
            filetypes=[("Markdown", "*.md"), ("All Files", "*.*")],
        )
        if not dest:
            return
        try:
            saved = self.vm.export_merged_bundle(Path(dest))
        except TierLimitError as exc:
            messagebox.showwarning("Pro Feature", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("Doc2MD Studio", str(exc))
            return
        self.var_status.set(f"Saved merged LLM bundle to {saved}")


def launch_app() -> None:
    """Launch the Doc2MD Studio desktop GUI."""
    root = tk.Tk()
    Doc2MDApp(root=root)
    root.mainloop()
