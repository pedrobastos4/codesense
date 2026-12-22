from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import SESSION_COOKIE, CurrentUser, Db, client_ip
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, Forbidden, Unauthorized
from app.core.rate_limit import check_rate
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.models import User, UserSession, now
from app.schemas.api import LoginIn, PasswordIn, RegisterIn, UserOut

router = APIRouter(prefix="/auth", tags=["autenticação"])


def _start_session(db: Db, user: User, request: Request, response: Response) -> None:
    settings = get_settings()
    previous = request.cookies.get(SESSION_COOKIE)
    if previous:
        db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(previous)))
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at < now()))
    token, token_hash = new_session_token()
    lifetime = timedelta(hours=settings.session_hours)
    db.add(UserSession(user_id=user.id, token_hash=token_hash, expires_at=now() + lifetime))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE, token, max_age=int(lifetime.total_seconds()), httponly=True, samesite="lax",
        secure=settings.cookie_secure, path="/",
    )  # fmt: skip


@router.post("/register", response_model=UserOut, status_code=201)
def register(data: RegisterIn, request: Request, response: Response, db: Db) -> User:
    settings = get_settings()
    check_rate("register", client_ip(request), settings.login_limit_per_minute, 60)
    if not settings.registration_enabled:
        raise Forbidden("O cadastro está desativado nesta instalação.")
    user = User(name=data.name, email=data.email.lower(), password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise Conflict("Já existe uma conta com este e-mail.") from error
    _start_session(db, user, request, response)
    return user


@router.post("/login", response_model=UserOut)
def login(data: LoginIn, request: Request, response: Response, db: Db) -> User:
    limit = get_settings().login_limit_per_minute
    email = data.email.lower()
    check_rate("login-ip", client_ip(request), limit * 3, 60)
    check_rate("login-email", hash_token(email), limit, 60)
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(user.password_hash if user else None, data.password) or user is None:
        raise Unauthorized("E-mail ou senha incorretos.")
    _start_session(db, user, request, response)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.post("/password", response_model=UserOut)
def change_password(data: PasswordIn, user: CurrentUser, request: Request, response: Response, db: Db) -> User:
    """Troca a senha e encerra as sessões abertas em outros aparelhos."""
    check_rate("password", str(user.id), get_settings().login_limit_per_minute, 60)
    if not verify_password(user.password_hash, data.current_password):
        # 400, e não 401: a sessão continua válida.
        raise AppError("A senha atual não confere.")
    user.password_hash = hash_password(data.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    _start_session(db, user, request, response)
    return user


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user
