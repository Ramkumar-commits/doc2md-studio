# Doc2MD Studio

**100% Offline Windows Desktop & CLI Tool** that converts bloated documents (`PDF`, `DOCX`, `XLSX`, `PPTX`, `HTML`, `CSV`, `TSV`, `JSON`, `XML`, `TXT`, `MD`, `LOG`) into **clean, token-optimized, LLM-ready Markdown**—with **zero server costs**, **local PII/secret redaction**, **prompt-injection hardening**, and **smart context-window chunking**.

---

## Why Doc2MD Studio?

Uploading raw `.html`, `.docx`, `.xlsx`, `.xml`, or multi-page `.pdf` files directly to AI assistants wastes context window and API budget on XML tags, scripts, styles, empty cells, repeated headers/footers, and page-vision tiles.

| Format | What Doc2MD Studio Strips / Optimizes |
| :--- | :--- |
| **HTML / HTM** | Strips `<script>`, `<style>`, `<svg>`, `<noscript>`, `data:` base64 payloads, and layout tags |
| **DOCX** | Parses OOXML strictly in-memory (`defusedxml`), keeps headings, lists, emphasis, safe links, tables |
| **XLSX / CSV / TSV** | Resolves sparse cell refs, prunes empty rows/columns, outputs compact GFM Markdown tables |
| **PPTX** | Extracts slide titles, nested bullet hierarchies, tables, and speaker notes |
| **PDF** | Deduplicates repeated running headers/footers, repairs hyphenated line wraps, detects headings |
| **XML / JSON** | Converts verbose closing tags and empty null keys into compact Markdown outlines |

> **Transparency note on token savings:** Token metrics compare the raw unprocessed source payload (e.g., raw HTML/OOXML/XML text or standard PDF multimodal page-ingestion estimate of `258` tokens/page + extracted text) against the cleaned Markdown token count using an offline BPE-calibrated estimator. Actual savings vary by document density.

---

## Security & Zero-Vulnerability Design

- **Zero network access:** Runs 100% locally on your PC. Zero telemetry, zero analytics, zero API keys required.
- **Minimal attack surface:** Only 2 pure-Python runtime dependencies (`pypdf` and `defusedxml`).
- **Archive bomb & Zip Slip protection:** `SafeZipReader` enforces entry caps, member path checks, single-entry & cumulative decompression byte budgets, and compression-ratio checks **while streaming in memory** (never calls `extractall`, defeats spoofed `ZipInfo.file_size` headers).
- **XXE & Billion Laughs defense:** All XML parses enforce `forbid_dtd=True`, `forbid_entities=True`, and `forbid_external=True`.
- **Prompt-injection hygiene:** Strips hidden zero-width and bidirectional override Unicode characters (`\u200b`–`\u200f`, `\u202a`–`\u202e`, `\u2060`–`\u2069`, `\ufeff`) and blocks `javascript:`, `vbscript:`, `data:`, and `file:` URIs.
- **Local PII & secret redaction:** Redacts emails, phones, Luhn-verified credit cards, US SSNs, IPv4 addresses, API keys (`sk-`, `AIza`, `AKIA`, `ghp_`, `xoxb-`), and PEM private keys before text leaves your device.
- **Safe filesystem writes:** Validates magic bytes, rejects symlinks and oversized files, prevents output path traversal (`Path.is_relative_to`), and writes atomically via temp file + `os.replace`.

---

## Quickstart

### Install locally

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
```

### Launch the Windows Desktop App

```powershell
doc2md-studio
# or:
python -m doc2md_studio
```

### Use the CLI

```powershell
# Convert a single file and inspect token savings
doc2md report.pdf

# Batch convert a folder, redact PII/secrets, split into 8K chunks, and merge into one LLM bundle
doc2md ./docs -o ./out --merge ./out/llm_bundle.md --redact-all --chunk-tokens 8000

# Print machine-readable JSON metrics
doc2md ./docs --json-report
```

---

## Verification & Quality Gates

Every push and PR runs the full gate suite across Windows & Ubuntu in `.github/workflows/ci.yml`:

```powershell
ruff check src tests
mypy src
bandit -r src
pip-audit
pytest tests --cov=doc2md_studio --cov-report=term-missing
```

---

## Branching & Release Workflow (`dev` → `test` → `main`)

This repository follows a three-branch promotion workflow:

| Branch | Purpose | CI Checks |
| :--- | :--- | :--- |
| **`dev`** | Active daily development (default local branch) | Full CI (`ruff`, `mypy`, `bandit`, `pip-audit`, `pytest`) |
| **`test`** | QA / staging verification before production | Full CI + manual desktop/CLI testing |
| **`main`** | Production release branch (protected) | Full CI + tag-triggered `.exe` release (`v*`) |

**Promotion flow:**
1. Work on `dev` (or short-lived `feature/*` branches merged into `dev`).
2. Open a Pull Request from **`dev` → `test`** once CI is green; verify desktop app & CLI behavior on `test`.
3. Open a Pull Request from **`test` → `main`** when QA passes.
4. Tag `main` (e.g., `git tag v1.0.0 && git push origin v1.0.0`) to trigger `.github/workflows/release-windows.yml`.

**Recommended GitHub Branch Protection (`Settings → Branches`):**
- Enable **Require a pull request before merging** and **Require status checks to pass before merging** on both **`main`** and **`test`**.
- Keep **`main`** restricted from direct pushes and force pushes.

---

## Building Windows Executable & Microsoft Store Package

```powershell
.venv\Scripts\pip install -e ".[build]"
.venv\Scripts\python packaging/build_exe.py
```

See [STORE_PUBLISHING.md](STORE_PUBLISHING.md) for Microsoft Partner Center MSIX submission instructions, and [PRIVACY.md](PRIVACY.md) for the Store-ready offline privacy policy.

## License

MIT — see [LICENSE](LICENSE).
