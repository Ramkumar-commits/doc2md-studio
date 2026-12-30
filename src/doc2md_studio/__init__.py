"""Doc2MD Studio: 100% offline, hardened document-to-Markdown optimizer."""

from doc2md_studio.exceptions import (
    ConversionFailedError,
    Doc2MDError,
    SecurityViolationError,
    TierLimitError,
    UnsupportedFormatError,
)
from doc2md_studio.models import (
    ChunkItem,
    ConversionOptions,
    ConversionResult,
    EditionTier,
    RedactionConfig,
    TokenMetrics,
)

__version__ = "1.0.0"

__all__ = [
    "ChunkItem",
    "ConversionFailedError",
    "ConversionOptions",
    "ConversionResult",
    "Doc2MDError",
    "EditionTier",
    "RedactionConfig",
    "SecurityViolationError",
    "TierLimitError",
    "TokenMetrics",
    "UnsupportedFormatError",
    "__version__",
]
