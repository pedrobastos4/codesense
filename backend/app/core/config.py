"""Configuração lida do ambiente (prefixo CODESENSE_)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_SECRET = "development-only-secret-change-me"  # noqa: S105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CODESENSE_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./data/codesense.db"
    redis_url: str = ""
    task_mode: Literal["celery", "thread", "eager"] = "thread"
    data_dir: Path = Path("data")

    # Deriva a chave que cifra as credenciais de IA dos usuários.
    secret_key: SecretStr = SecretStr(INSECURE_SECRET)
    session_hours: int = 24 * 7
    cookie_secure: bool = False
    registration_enabled: bool = True

    # Importação
    local_roots: list[Path] = Field(default_factory=list)
    max_upload_bytes: int = 50 * 1024 * 1024
    max_repository_bytes: int = 300 * 1024 * 1024
    max_file_bytes: int = 1024 * 1024
    max_files: int = 20_000
    max_repositories_per_user: int = 50
    clone_timeout: int = 180

    # Análise
    analysis_timeout: int = 900
    tool_timeout: int = 300
    analyses_kept_per_repository: int = 30

    # Envia nome e versão das dependências públicas ao OSV.dev. Desligado: nada sai sem decisão de quem instala.
    vulnerability_check: bool = False

    # Limites de uso
    rate_limit_enabled: bool = True
    login_limit_per_minute: int = 10
    analyses_per_hour: int = 30
    ai_requests_per_hour: int = 60

    # IA padrão da instalação; cada usuário pode definir a sua em Configurações.
    ai_provider: Literal["none", "anthropic", "openai_compatible"] = "none"
    ai_model: str = ""
    ai_base_url: str = ""
    ai_api_key: SecretStr = SecretStr("")
    ai_timeout: int = 180
    ai_allow_private_endpoints: bool = False

    @model_validator(mode="after")
    def _production_requirements(self) -> Settings:
        if self.environment == "production":
            secret = self.secret_key.get_secret_value()
            if secret == INSECURE_SECRET or len(secret) < 32:
                raise ValueError("CODESENSE_SECRET_KEY precisa ter ao menos 32 caracteres em produção")
        return self

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def workspaces_dir(self) -> Path:
        return self.data_dir / "workspaces"


@lru_cache
def get_settings() -> Settings:
    return Settings()
