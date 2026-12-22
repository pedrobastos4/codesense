from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.models import User, UserSession, now
from tests.conftest import HEADERS, PASSWORD

LOGIN = "/api/v1/auth/login"


def test_register_login_logout(client):
    assert client.get("/api/v1/auth/me").json()["email"] == "ana@example.com"
    token = client.cookies["codesense_session"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set("codesense_session", token)
    assert client.get("/api/v1/auth/me").status_code == 401  # revogada no servidor
    client.cookies.clear()
    assert client.post(LOGIN, json={"email": "ANA@example.com", "password": PASSWORD}).status_code == 200


def test_session_cookie_is_protected(anonymous):
    response = anonymous.post(
        "/api/v1/auth/register", json={"name": "Bia", "email": "bia@example.com", "password": PASSWORD}
    )
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_secrets_are_hashed_at_rest(client):
    with SessionLocal() as db:
        assert db.scalar(select(User)).password_hash.startswith("$argon2id$")
        assert db.scalar(select(UserSession)).token_hash != client.cookies["codesense_session"]


def test_wrong_password_and_unknown_email_look_the_same(client):
    wrong = client.post(LOGIN, json={"email": "ana@example.com", "password": "errada-errada"})
    unknown = client.post(LOGIN, json={"email": "ninguem@example.com", "password": "errada-errada"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_duplicate_email_and_weak_password(client):
    data = {"name": "Ana", "email": "ANA@example.com", "password": PASSWORD}
    assert client.post("/api/v1/auth/register", json=data).status_code == 409
    weak = client.post("/api/v1/auth/register", json=data | {"password": "curta"})
    assert weak.status_code == 422
    assert "curta" not in weak.text


def test_expired_session_is_rejected(client):
    with SessionLocal() as db:
        db.execute(update(UserSession).values(expires_at=now() - timedelta(minutes=1)))
        db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401


def test_protected_routes_require_login(anonymous):
    for path in ("/auth/me", "/repositories", "/dashboard", "/settings"):
        assert anonymous.get(f"/api/v1{path}").status_code == 401, path


def test_requests_without_client_header_are_blocked(client):
    client.headers.pop(next(iter(HEADERS)))
    assert client.post("/api/v1/auth/logout").status_code == 403


def test_login_is_rate_limited(anonymous):
    data = {"email": "alvo@example.com", "password": "tentativa-errada"}
    codes = [anonymous.post(LOGIN, json=data).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


def test_oversized_json_is_refused(client):
    assert client.post(LOGIN, content=b"x" * 300_000).status_code == 413


def test_changing_the_password_ends_other_sessions(client, make_client):
    other = make_client(None)
    assert other.post(LOGIN, json={"email": "ana@example.com", "password": PASSWORD}).status_code == 200
    url, new = "/api/v1/auth/password", "outra-senha-bem-longa"

    wrong = client.post(url, json={"current_password": "errada-errada", "new_password": new})
    assert wrong.status_code == 400
    assert client.post(url, json={"current_password": PASSWORD, "new_password": "curta"}).status_code == 422
    assert other.get("/api/v1/auth/me").status_code == 200

    assert client.post(url, json={"current_password": PASSWORD, "new_password": new}).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
    assert other.post(LOGIN, json={"email": "ana@example.com", "password": PASSWORD}).status_code == 401
    assert other.post(LOGIN, json={"email": "ana@example.com", "password": new}).status_code == 200
