# Security Policy & Threat Model

## Reporting a Vulnerability

Please report security issues privately by opening a GitHub Security Advisory on this repository rather than filing a public issue.

## Threat Model & Mitigations

| Threat | Mitigation |
| :--- | :--- |
| **Zip Bombs (including spoofed headers)** | `SafeZipReader` streams archive entries in 64 KiB chunks, counts actual decompressed bytes across single-entry and cumulative budgets, and enforces max compression ratios above 1 MiB. |
| **Zip Slip / Path Traversal** | Archive members containing `..`, drive letters, leading slashes, or null bytes are rejected. Output writes verify containment with `Path.is_relative_to()` and sanitize Windows reserved names. |
| **XXE / DTD / Billion Laughs** | All XML parsing uses `defusedxml.ElementTree.fromstring(..., forbid_dtd=True, forbid_entities=True, forbid_external=True)`. Standard `xml.etree` is never imported. |
| **File Extension Spoofing** | Magic-byte checks verify `%PDF-` for `.pdf` and `PK\x03\x04` for `.docx`/`.xlsx`/`.pptx`. Symlinks and oversized inputs are rejected. |
| **Hidden Prompt Injection** | `strip_dangerous_unicode()` strips zero-width, directional override/isolate, BOM, and unsafe C0 control characters. |
| **Malicious Links** | `sanitize_url()` allows only `http`, `https`, `mailto`, and safe relative paths; blocks `javascript:`, `vbscript:`, `data:`, `file:`, and `blob:` schemes. |
| **PII & Secret Leakage** | Local offline redaction masks API keys, PEM keys, emails, phones, SSNs, IPv4s, and Luhn-validated payment card numbers. |
| **ReDoS** | All regex patterns in `redactor.py` and `content_guard.py` use bounded quantifiers. |
| **Supply Chain / CVEs** | Only 2 pure-Python runtime dependencies (`pypdf`, `defusedxml`). CI runs `bandit` and `pip-audit` on every push and release tag. |
