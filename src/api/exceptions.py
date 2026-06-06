"""Custom exceptions for provider/API failures."""

from __future__ import annotations


class InstagramAnalyticsError(Exception):
    """Base application error."""


class ConfigurationError(InstagramAnalyticsError):
    """Raised when configuration is missing or invalid."""


class APIError(InstagramAnalyticsError):
    """Raised when the configured provider returns an error."""

    def __init__(self, message: str, *, status_code: int | None = None, body: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body or ""


class RateLimitError(APIError):
    """Raised when the provider rate-limits the request."""


class ValidationError(InstagramAnalyticsError):
    """Raised when a provider response is malformed."""
