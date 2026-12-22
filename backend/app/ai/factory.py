"""Escolhe provedores a partir das configurações do usuário e da instalação."""

from __future__ import annotations

from app.ai.embeddings import Embedder, LocalEmbedder, OpenAICompatibleEmbedder
from app.ai.net import user_transport, validate_ai_url
from app.ai.providers import AnthropicProvider, LLMProvider, OpenAICompatibleProvider
from app.core.config import get_settings
from app.core.errors import AIUnavailable
from app.core.security import decrypt
from app.models import UserSettings


def _user_key(settings: UserSettings) -> str:
    if not settings.ai_key_encrypted:
        return ""
    key = decrypt(settings.ai_key_encrypted)
    if key is None:
        raise AIUnavailable("A chave salva não pode mais ser lida. Informe-a de novo em Configurações.")
    return key


def get_llm(user: UserSettings | None) -> LLMProvider | None:
    config = get_settings()
    choice = user.ai_provider if user else "default"
    if choice == "none":
        return None
    if user is None or choice == "default":
        key = config.ai_api_key.get_secret_value()
        if config.ai_provider == "anthropic" and key:
            return AnthropicProvider(key, config.ai_model, config.ai_timeout)
        if config.ai_provider == "openai_compatible" and config.ai_base_url and config.ai_model:
            return OpenAICompatibleProvider(config.ai_base_url, key, config.ai_model, config.ai_timeout)
        return None
    key = _user_key(user)
    if choice == "anthropic":
        return AnthropicProvider(key, user.ai_model, config.ai_timeout) if key else None
    if not user.ai_base_url or not user.ai_model:
        return None
    return OpenAICompatibleProvider(
        validate_ai_url(user.ai_base_url), key, user.ai_model, config.ai_timeout, transport=user_transport()
    )


def require_llm(user: UserSettings | None) -> LLMProvider:
    provider = get_llm(user)
    if provider is None:
        raise AIUnavailable("Nenhum provedor de IA configurado. Escolha um em Configurações.")
    return provider


def get_embedder(user: UserSettings | None) -> Embedder:
    if user and user.embedding_provider == "openai_compatible" and user.ai_base_url and user.embedding_model:
        return OpenAICompatibleEmbedder(
            validate_ai_url(user.ai_base_url), _user_key(user), user.embedding_model, transport=user_transport()
        )
    return LocalEmbedder()
