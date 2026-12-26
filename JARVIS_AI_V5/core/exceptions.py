"""
J.A.R.V.I.S. AI - Custom exceptions
"""
from __future__ import annotations


class JarvisError(Exception):
    """Base class for all JARVIS errors."""


class ConfigError(JarvisError):
    """Raised when configuration is missing or invalid."""


class ProviderError(JarvisError):
    """Raised by AI providers on unrecoverable failures."""

    def __init__(self, message: str, *, status_code: int | None = None,
                 provider: str | None = None, response: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.provider = provider
        self.response = response


class ProviderAuthError(ProviderError):
    """401 / invalid key."""


class ProviderRateLimitError(ProviderError):
    """429 / quota exceeded."""


class ProviderTimeoutError(ProviderError):
    """Network timeout."""


class VoiceError(JarvisError):
    """Raised on speech recognition / synthesis failures."""


class MemoryError(JarvisError):
    """Raised on persistent storage failures."""


class SecurityError(JarvisError):
    """Raised on credential / permission violations."""
