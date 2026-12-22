"""Provedores de LLM atrás de uma única interface: mensagens entram, um modelo Pydantic sai."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

import anthropic
import httpx
import structlog
from pydantic import BaseModel, ValidationError

from app.core.errors import AIFailure

log = structlog.get_logger()
Output = TypeVar("Output", bound=BaseModel)
DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-6"
MAX_TOKENS = 16_000


@dataclass(frozen=True)
class ChatTurn:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


class LLMProvider(Protocol):
    name: str
    model: str

    def generate(self, system: str, turns: list[ChatTurn], schema: type[Output]) -> tuple[Output, Usage]: ...


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str = "", timeout: int = 180, client: object | None = None) -> None:
        self.model = model or DEFAULT_ANTHROPIC_MODEL
        self._client = client or anthropic.Anthropic(api_key=api_key, timeout=timeout)

    def generate(self, system: str, turns: list[ChatTurn], schema: type[Output]) -> tuple[Output, Usage]:
        options: dict = {}
        # Se um filtro de segurança recusar o pedido, a própria API tenta outro modelo.
        if self.model.startswith(("claude-opus-5", "claude-sonnet-5-", "claude-fable-5")):
            options = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            response = self._client.beta.messages.parse(  # type: ignore[attr-defined]
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": t.role, "content": t.content} for t in turns],
                output_format=schema,
                **options,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            raise AIFailure("A Anthropic recusou a credencial. Confira a chave em Configurações.") from error
        except anthropic.NotFoundError as error:
            raise AIFailure(f"O modelo '{self.model}' não existe ou não está disponível para esta chave.") from error
        except anthropic.RateLimitError as error:
            raise AIFailure("Limite de uso da Anthropic atingido. Tente mais tarde.") from error
        except anthropic.APIStatusError as error:
            log.warning("ai_status_error", status=error.status_code, provider=self.name)
            raise AIFailure(f"A Anthropic respondeu com erro {error.status_code}.") from error
        except anthropic.APIConnectionError as error:
            raise AIFailure("Não foi possível conectar à Anthropic.") from error
        except ValueError as error:  # inclui ValidationError e JSON truncado
            raise AIFailure("A IA devolveu uma resposta fora do formato esperado.") from error
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise AIFailure(f"A IA não concluiu a resposta ({response.stop_reason}).")
        usage = Usage(response.usage.input_tokens, response.usage.output_tokens)
        return response.parsed_output, usage


class OpenAICompatibleProvider:
    """Qualquer servidor com /chat/completions: OpenAI, Ollama, vLLM, LM Studio…"""

    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 180,
                 transport: httpx.BaseTransport | None = None) -> None:  # fmt: skip
        self.model = model
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/", headers=headers, timeout=timeout,
            follow_redirects=False, transport=transport,
        )  # fmt: skip

    def _call(self, messages: list[dict], schema: type[BaseModel]) -> tuple[str, Usage]:
        body = {
            "model": self.model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            },
        }
        try:
            response = self._client.post("chat/completions", json=body)
            response.raise_for_status()
            data = response.json()
            usage = data.get("usage") or {}
            return data["choices"][0]["message"]["content"] or "", Usage(
                usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
            )
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            hint = " Confira a chave em Configurações." if status in {401, 403} else ""
            raise AIFailure(f"O provedor de IA respondeu com erro {status}.{hint}") from error
        except httpx.HTTPError as error:
            raise AIFailure("Não foi possível conectar ao provedor de IA.") from error
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise AIFailure("O provedor de IA devolveu uma resposta inesperada.") from error

    def generate(self, system: str, turns: list[ChatTurn], schema: type[Output]) -> tuple[Output, Usage]:
        # O schema vai também no texto: nem todo servidor compatível honra response_format.
        shape = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        messages: list[dict] = [
            {"role": "system", "content": f"{system}\n\nResponda só com JSON válido neste schema:\n{shape}"},
            *({"role": t.role, "content": t.content} for t in turns),
        ]
        spent = Usage()
        for attempt in range(2):
            text, usage = self._call(messages, schema)
            spent = Usage(spent.input_tokens + usage.input_tokens, spent.output_tokens + usage.output_tokens)
            try:
                return schema.model_validate_json(_extract_json(text)), spent
            except ValidationError as error:
                if attempt:
                    break
                problems = "; ".join(f"{e['loc']}: {e['msg']}" for e in error.errors()[:5])
                messages += [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": f"JSON inválido ({problems}). Envie apenas o JSON corrigido."},
                ]
        raise AIFailure("A IA devolveu uma resposta fora do formato esperado.")


def _extract_json(text: str) -> str:
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else text
