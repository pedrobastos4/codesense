"""Barreira contra SSRF para endereços de IA informados por usuários."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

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
    public_address(parts.hostname, parts.port or 443)
    return url.strip()


def public_address(host: str, port: int) -> str:
    """Resolve o nome e exige que todos os endereços sejam públicos."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as error:
        raise AppError("Não foi possível resolver o endereço do provedor.") from error
    addresses = [str(item[4][0]).split("%")[0] for item in found]
    if not addresses or not all(ipaddress.ip_address(address).is_global for address in addresses):
        raise AppError("Endereços internos não são permitidos nesta instalação.")
    return next((address for address in addresses if ":" not in address), addresses[0])


class PinnedTransport(httpx.HTTPTransport):
    """Conecta ao mesmo IP que foi validado, para que o DNS não possa mudar de resposta no meio.

    O certificado continua sendo conferido contra o nome original.
    """

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        address = public_address(host, request.url.port or 443)
        request.extensions = {**request.extensions, "sni_hostname": host}
        request.url = request.url.copy_with(host=address)
        return super().handle_request(request)


def user_transport() -> httpx.BaseTransport | None:
    return None if get_settings().ai_allow_private_endpoints else PinnedTransport()
