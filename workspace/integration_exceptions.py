"""Exceptions raised by workspace and patch integration."""


class PatchIntegrationError(Exception):
    """Base exception for integration failures."""


class PatchIntegrationCleanupError(PatchIntegrationError):
    """Raised when failed integration cleanup cannot complete."""
