"""Tests for offline tokenizer, Luhn-verified PII/secret redactor, and smart chunker."""

from __future__ import annotations

from doc2md_studio.engine.chunker import chunk_markdown
from doc2md_studio.engine.redactor import is_valid_luhn, redact_pii
from doc2md_studio.engine.tokenizer import estimate_tokens
from doc2md_studio.models import RedactionConfig


def test_estimate_tokens_offline_determinism() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("Hello world") >= 2
    # Long identifiers scale up subword count
    assert estimate_tokens("supercalifragilisticexpialidocious") > 3
    assert estimate_tokens("日本語テスト") == 6


def test_redactor_masks_secrets_pii_and_avoids_non_luhn_false_positives() -> None:
    sample_openai = "sk-" + "a1b2c3d4e5f6g7h8i9j0k1l2"
    sample_gemini = "AIza" + "B" * 35
    sample_aws = "AKIA" + "1234567890ABCDEF"
    sample_card_valid = "4111 1111 1111 1111"  # Valid Luhn
    sample_card_invalid = "4111 1111 1111 1112"  # Invalid Luhn

    assert is_valid_luhn("4111111111111111") is True
    assert is_valid_luhn("4111111111111112") is False

    text = (
        f"Email: jane.doe@example.com\n"
        f"Phone: +1 415-555-0199\n"
        f"Card OK: {sample_card_valid}\n"
        f"Order ID: {sample_card_invalid}\n"
        f"SSN: 123-45-6789\n"
        f"IP: 192.168.10.25\n"
        f"OpenAI: {sample_openai}\n"
        f"Gemini: {sample_gemini}\n"
        f"AWS: {sample_aws}\n"
    )
    redacted, count = redact_pii(text, RedactionConfig.all_enabled())

    assert count == 8
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_CARD]" in redacted
    assert sample_card_invalid in redacted  # NOT falsely redacted!
    assert "[REDACTED_SSN]" in redacted
    assert "[REDACTED_IP]" in redacted
    assert redacted.count("[REDACTED_SECRET]") == 3
    assert "jane.doe@example.com" not in redacted


def test_chunker_preserves_heading_breadcrumbs_and_repeats_table_headers() -> None:
    rows = "\n".join(f"| Row {i} | Description number {i} for quarterly revenue |" for i in range(40))
    doc = (
        "# Annual Report\n\n"
        "## Financials\n\n"
        "| Item | Details |\n"
        "| --- | --- |\n"
        f"{rows}\n"
    )
    chunks = chunk_markdown(doc, max_tokens=160, overlap_tokens=20)
    assert len(chunks) >= 2
    assert all(chunk.total == len(chunks) for chunk in chunks)
    # Every table continuation chunk must keep the GFM header row.
    table_chunks = [c for c in chunks if "| Row " in c.content]
    assert len(table_chunks) >= 2
    assert all("| Item | Details |" in c.content for c in table_chunks)
    assert any("Annual Report" in c.heading_context for c in chunks)


def test_chunker_splits_oversized_prose_and_handles_small_or_empty_docs() -> None:
    assert chunk_markdown("   ", max_tokens=100) == ()
    single = chunk_markdown("# Short\n\nJust a brief note.", max_tokens=100)
    assert len(single) == 1
    assert single[0].heading_context == "# Short"

    long_prose = "# Notes\n\n" + " ".join(f"word{i}" for i in range(250))
    chunks = chunk_markdown(long_prose, max_tokens=64, overlap_tokens=10)
    assert len(chunks) >= 3
    assert all(c.content.strip() for c in chunks)

