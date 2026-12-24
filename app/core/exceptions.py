"""Application-level exceptions, mapped to HTTP responses by a global handler.

Domain services raise these instead of HTTPException directly. Keeps domain
code framework-agnostic.
"""

from typing import Any


class AppError(Exception):
    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_error"


class AuthorizationError(AppError):
    status_code = 403
    code = "authorization_error"


class UnavailableError(AppError):
    status_code = 503
    code = "unavailable"


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, message: str, *, retry_after: int) -> None:
        super().__init__(message, details={"retry_after": retry_after})
        self.retry_after = retry_after


class GeofenceViolation(ValidationError):
    """The submitted GPS point falls outside the plot polygon (plus buffer)."""

    code = "geofence_violation"


class EvidenceIntegrityError(ValidationError):
    """A media asset failed EXIF, hash, or capture-time validation."""

    code = "evidence_integrity_error"
