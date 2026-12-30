"""Immutable domain models for Doc2MD Studio."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class EditionTier(StrEnum):
    """Licensing tier for feature gating."""

    FREE = "free"
    PRO = "pro"


@dataclass(frozen=True, slots=True)
class RedactionConfig:
    """Controls local PII and secret redaction before text reaches an LLM."""

    redact_emails: bool = False
    redact_phones: bool = False
    redact_cards: bool = False
    redact_secrets: bool = False
    redact_ips: bool = False
    redact_ssn: bool = False

    def any_enabled(self) -> bool:
        """Return True if at least one redaction rule is enabled."""
        return any(
            (
                self.redact_emails,
                self.redact_phones,
                self.redact_cards,
                self.redact_secrets,
                self.redact_ips,
                self.redact_ssn,
            )
        )

    @classmethod
    def all_enabled(cls) -> RedactionConfig:
        """Return a config with every local redaction rule enabled."""
        return cls(
            redact_emails=True,
            redact_phones=True,
            redact_cards=True,
            redact_secrets=True,
            redact_ips=True,
            redact_ssn=True,
        )


@dataclass(frozen=True, slots=True)
class ConversionOptions:
    """User-configurable conversion, optimization, and security options."""

    strip_hidden_unicode: bool = True
    sanitize_links: bool = True
    deduplicate_headers_footers: bool = True
    prune_empty_cells: bool = True
    include_frontmatter: bool = False
    chunk_max_tokens: int | None = None
    chunk_overlap_tokens: int = 120
    redaction: RedactionConfig = field(default_factory=RedactionConfig)
    max_file_size_bytes: int = 50 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class TokenMetrics:
    """Token reduction, cost savings, and security counters for one conversion."""

    raw_source_bytes: int
    markdown_bytes: int
    baseline_tokens: int
    markdown_tokens: int
    tokens_saved: int
    reduction_percent: float
    estimated_cost_saved_usd_per_100_runs: float
    redactions_applied: int = 0
    hidden_chars_stripped: int = 0


@dataclass(frozen=True, slots=True)
class ChunkItem:
    """One context-window-safe Markdown chunk."""

    index: int
    total: int
    token_count: int
    heading_context: str
    content: str


@dataclass(frozen=True, slots=True)
class ConversionResult:
    """Complete output of converting a single file into Markdown."""

    source_path: Path
    format_name: str
    markdown: str
    metrics: TokenMetrics
    chunks: tuple[ChunkItem, ...] = ()
    warnings: tuple[str, ...] = ()
