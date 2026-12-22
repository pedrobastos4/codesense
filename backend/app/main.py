from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import __version__
from app.api import account, analyses, auth, chat, repositories
from app.api.deps import Db, require_client_header
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.services.analysis import fail_interrupted

log = structlog.get_logger()
MAX_JSON_BYTES = 256 * 1024
UPLOAD_PATH = "/api/v1/repositories/upload"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    if get_settings().task_mode == "thread":
        with SessionLocal() as db:
            if count := fail_interrupted(db):
                log.warning("interrupted_analyses", count=count)
    yield


def _error(status: int, code: str, message: str, headers: dict[str, str] | None = None, **extra) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, **extra}}, status, headers)


def create_app() -> FastAPI:
    docs = get_settings().environment != "production"
    app = FastAPI(
        title="CodeSense API", version=__version__, lifespan=lifespan,
        openapi_url="/api/openapi.json" if docs else None, docs_url="/api/docs" if docs else None, redoc_url=None,
    )  # fmt: skip

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        limit = get_settings().max_upload_bytes + 64 * 1024 if request.url.path == UPLOAD_PATH else MAX_JSON_BYTES
        length = request.headers.get("content-length")
        if request.method in {"POST", "PUT", "PATCH"}:
            if length is None and "transfer-encoding" in request.headers:
                return _error(411, "length_required", "Envie o cabeçalho Content-Length.")
            if length and (not length.isdigit() or int(length) > limit):
                return _error(413, "too_large", "O conteúdo enviado passa do tamanho máximo permitido.")
        request_id = uuid.uuid4().hex[:12]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled_error", method=request.method, path=request.url.path)
            response = _error(500, "internal_error", "Erro interno. Tente novamente.", request_id=request_id)
        log.info(
            "request", method=request.method, path=request.url.path, status=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )  # fmt: skip
        response.headers["X-Request-ID"] = request_id
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, error: AppError) -> JSONResponse:
        return _error(error.status, error.code, error.message, error.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_request: Request, error: RequestValidationError) -> JSONResponse:
        # Não devolve o valor recebido: ele pode ser uma senha ou chave.
        fields = [{"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in error.errors()]
        return _error(422, "validation_error", "Confira os campos enviados.", fields=fields)

    api = APIRouter(prefix="/api/v1", dependencies=[Depends(require_client_header)])
    for module in (auth, repositories, analyses, chat, account):
        api.include_router(module.router)
    app.include_router(api)

    @app.get("/api/health", tags=["sistema"])
    def health(db: Db) -> dict:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "version": __version__}

    return app


app = create_app()
