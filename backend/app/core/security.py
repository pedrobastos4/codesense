from __future__ import annotations

import base64
import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_hasher = PasswordHasher()
# Verificado quando o e-mail não existe, para que o tempo de resposta não revele contas.
_DUMMY_HASH = _hasher.hash("codesense-dummy-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_session_token() -> tuple[str, str]:
    """(token enviado no cookie, hash guardado no banco)."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _cipher() -> Fernet:
    secret = get_settings().secret_key.get_secret_value().encode()
    key = hashlib.scrypt(secret, salt=b"codesense/ai-credentials", n=2**14, r=8, p=1, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _cipher().encrypt(value.encode()).decode()


def decrypt(value: str) -> str | None:
    """None quando a chave da instalação mudou e o valor não pode mais ser lido."""
    try:
        return _cipher().decrypt(value.encode()).decode()
    except InvalidToken:
        return None
