"""100% offline, deterministic BPE-calibrated token estimator and metrics calculator."""

from __future__ import annotations

import math
import re

from doc2md_studio.models import TokenMetrics

# Matches words/contractions, short digit groups, CJK chars, newline clusters, or punctuation.
_TOKEN_PATTERN = re.compile(
    r"[A-Za-z]+(?:'[A-Za-z]+)?|\d{1,3}|[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]|\n+|[^\sA-Za-z0-9]"
)

# Benchmark frontier LLM input pricing (USD per 1,000,000 input tokens).
DEFAULT_INPUT_USD_PER_MILLION = 2.50


def estimate_tokens(text: str) -> int:
    """Estimate BPE token count offline with subword scaling for long identifiers/URLs."""
    if not text:
        return 0
    total = 0
    for match in _TOKEN_PATTERN.finditer(text):
        piece = match.group(0)
        length = len(piece)
        if piece[0].isalpha() and length > 6:
            total += max(1, math.ceil(length / 4))
        elif piece[0] == "\n":
            total += max(1, math.ceil(length / 2))
        else:
            total += 1
    return total


def compute_metrics(
    *,
    raw_source_bytes: int,
    markdown: str,
    baseline_tokens: int,
    redactions_applied: int = 0,
    hidden_chars_stripped: int = 0,
    price_usd_per_million: float = DEFAULT_INPUT_USD_PER_MILLION,
) -> TokenMetrics:
    """Build TokenMetrics comparing baseline payload tokens vs. clean Markdown tokens."""
    md_bytes = len(markdown.encode("utf-8"))
    md_tokens = estimate_tokens(markdown)
    effective_baseline = max(baseline_tokens, md_tokens)
    tokens_saved = max(0, effective_baseline - md_tokens)
    reduction_pct = (
        round((tokens_saved / effective_baseline) * 100.0, 1)
        if effective_baseline > 0
        else 0.0
    )
    cost_saved_per_100 = round(
        (tokens_saved * 100.0 / 1_000_000.0) * price_usd_per_million,
        4,
    )
    return TokenMetrics(
        raw_source_bytes=raw_source_bytes,
        markdown_bytes=md_bytes,
        baseline_tokens=effective_baseline,
        markdown_tokens=md_tokens,
        tokens_saved=tokens_saved,
        reduction_percent=reduction_pct,
        estimated_cost_saved_usd_per_100_runs=cost_saved_per_100,
        redactions_applied=redactions_applied,
        hidden_chars_stripped=hidden_chars_stripped,
    )
