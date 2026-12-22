from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import Forbidden, Unauthorized
from app.core.security import hash_token
from app.models import User, UserSession, now

SESSION_COOKIE = "codesense_session"
CLIENT_HEADER = "X-CodeSense-Client"
Db = Annotated[Session, Depends(get_db)]


def require_client_header(request: Request) -> None:
    """Proteção contra CSRF: outro site não consegue enviar este cabeçalho sem CORS, que não é habilitado."""
    if request.method not in {"GET", "HEAD", "OPTIONS"} and not request.headers.get(CLIENT_HEADER):
        raise Forbidden(f"Envie o cabeçalho {CLIENT_HEADER} em requisições que alteram dados.")


def current_user(request: Request, db: Db) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
        if session and session.expires_at > now():
            return session.user
    raise Unauthorized("Entre na sua conta para continuar.")


CurrentUser = Annotated[User, Depends(current_user)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"
