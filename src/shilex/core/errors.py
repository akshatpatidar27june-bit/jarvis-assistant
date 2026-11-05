"""Base exception hierarchy. Errors carry a user-safe message separate from internals."""

from __future__ import annotations


class ShilexError(Exception):
    """Base class. ``user_message`` is safe to show/speak; ``str(exc)`` is for logs."""

    code: str = "error"

    def __init__(self, message: str, *, user_message: str | None = None) -> None:
        super().__init__(message)
        self.user_message = user_message or "Something went wrong."


class ConfigurationError(ShilexError):
    code = "configuration"


class NotConnectedError(ShilexError):
    code = "not_connected"


class PermissionDeniedError(ShilexError):
    code = "permission_denied"


class PlatformError(ShilexError):
    code = "platform"
