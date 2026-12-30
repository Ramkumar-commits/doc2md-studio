"""Domain exception hierarchy for Doc2MD Studio."""


class Doc2MDError(Exception):
    """Base error for all Doc2MD Studio failures."""


class SecurityViolationError(Doc2MDError):
    """Raised when an input file or output path violates security guardrails."""


class UnsupportedFormatError(Doc2MDError):
    """Raised when a file extension is not supported for conversion."""


class ConversionFailedError(Doc2MDError):
    """Raised when a supported file cannot be parsed or converted cleanly."""


class TierLimitError(Doc2MDError):
    """Raised when a Pro-edition feature is requested under the Free tier."""
