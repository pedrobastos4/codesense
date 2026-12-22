"""Erros de domínio. A API os traduz para HTTP; as mensagens podem ir ao usuário."""

from __future__ import annotations


class AppError(Exception):
    status = 400
    code = "invalid_request"

    def __init__(self, message: str, *, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.headers = headers


class NotFound(AppError):
    status, code = 404, "not_found"


class Unauthorized(AppError):
    status, code = 401, "unauthorized"


class Forbidden(AppError):
    status, code = 403, "forbidden"


class Conflict(AppError):
    status, code = 409, "conflict"


class TooLarge(AppError):
    status, code = 413, "too_large"


class RateLimited(AppError):
    status, code = 429, "rate_limited"


class AIUnavailable(AppError):
    status, code = 409, "ai_not_configured"


class AIFailure(AppError):
    status, code = 502, "ai_failed"
