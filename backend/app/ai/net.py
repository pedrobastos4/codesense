"""Barreira contra SSRF para endereços de IA informados por usuários."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

from app.core.config import get_settings
from app.core.errors import AppError


def validate_ai_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.query:
        raise AppError("Informe uma URL http(s) sem credenciais, como https://api.exemplo.com/v1.")
    if get_settings().ai_allow_private_endpoints:
        return url.strip()
    if parts.scheme != "https":
        raise AppError("O endereço do provedor precisa usar https.")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as error:
        raise AppError("Não foi possível resolver o endereço do provedor.") from error
    if not all(ipaddress.ip_address(str(item[4][0]).split("%")[0]).is_global for item in found):
        raise AppError("Endereços internos não são permitidos nesta instalação.")
    return url.strip()
