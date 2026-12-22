"""Structured API errors.

Every error response has the shape::

    {"error": {"code": "<machine code>", "message": "<human text>", "span": [start, end]?,
               "details": {...}?}}

Internal exceptions never leak stack traces, filesystem paths or secrets to clients.
"""

from __future__ import annotations

from typing import Any


class StudioError(Exception):
    """An error with a stable machine-readable code and an HTTP status."""

    status_code: int = 400
    code: str = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        span: tuple[int, int] | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.span = span
        self.details = details
        self.headers = headers

    def to_payload(self) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.span is not None:
            body["span"] = list(self.span)
        if self.details:
            body["details"] = self.details
        return {"error": body}


class Unauthorized(StudioError):
    status_code = 401
    code = "unauthorized"


class Forbidden(StudioError):
    status_code = 403
    code = "forbidden"


class NotFound(StudioError):
    status_code = 404
    code = "not_found"


class Conflict(StudioError):
    status_code = 409
    code = "conflict"


class PayloadTooLarge(StudioError):
    status_code = 413
    code = "payload_too_large"


class TooManyRequests(StudioError):
    status_code = 429
    code = "rate_limited"


class ServiceUnavailable(StudioError):
    status_code = 503
    code = "service_unavailable"


class DataUnavailable(StudioError):
    """Requested QuantCard data is not present in the read-only dataset."""

    status_code = 422
    code = "data_unavailable"
