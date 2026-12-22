"""Normalização de texto e identificadores para busca."""

from __future__ import annotations

import re
import unicodedata

STOPWORDS = set(
    """a o as os um uma de da do das dos em no na nos nas por para com sem que qual quais quem onde como quando
    e ou se este esta esse essa isto isso aquele eu ele ela voce devo deve posso pode ser esta estao sao foi tem ter
    ao aos pelo pela sobre entre mais menos muito ja nao sim meu seu sua determinada determinado implementado
    implementada implementar funciona funcionam fazer feito novo nova codigo projeto sistema repositorio arquivo
    arquivos the is are of to in on and or for with this that it be as at by from how where what which does do""".split()
)
# Perguntas chegam em português e o código costuma estar em inglês.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "comando": ("command", "subprocess", "shell"), "executado": ("execute", "exec", "run"),
    "executada": ("execute", "exec", "run"), "executa": ("execute", "exec", "run"),
    "executar": ("execute", "exec", "run"), "processo": ("process", "subprocess"),
    "evento": ("event", "emit"),
    "validacao": ("validate", "validator", "schema"), "valida": ("validate", "validator"),
    "registro": ("log", "logger", "register"), "registrado": ("log", "register"),
    "autenticacao": ("auth", "authentication", "login", "session", "password", "token"),
    "autorizacao": ("authorization", "permission", "role", "owner"),
    "login": ("auth", "session", "signin"), "senha": ("password", "hash"), "sessao": ("session", "cookie"),
    "usuario": ("user", "account"), "cadastro": ("register", "signup", "create"),
    "banco": ("database", "db", "sql", "engine", "connection"), "dado": ("data", "database"),
    "conecta": ("connect", "connection", "engine", "client"), "conexao": ("connection", "connect", "engine"),
    "tabela": ("table", "model"), "modelo": ("model", "schema"), "migracao": ("migration", "alembic"),
    "servico": ("service",), "rota": ("route", "router", "endpoint"), "teste": ("test",),
    "erro": ("error", "exception"), "excecao": ("exception", "error"), "configuracao": ("config", "settings"),
    "ambiente": ("environment", "env"), "fila": ("queue", "worker", "task", "job"), "tarefa": ("task", "job"),
    "pagamento": ("payment", "billing", "charge"), "pedido": ("order",), "carrinho": ("cart",),
    "preco": ("price",), "desconto": ("discount",), "produto": ("product",), "cliente": ("client", "customer"),
    "relatorio": ("report",), "envio": ("send", "upload"), "importacao": ("import", "ingest"),
    "busca": ("search", "query", "find"), "analise": ("analysis", "analyze"), "calculo": ("compute", "calculate"),
    "nota": ("score", "grade"), "pontuacao": ("score",), "grafico": ("chart", "graph"), "tela": ("page", "view"),
    "pagina": ("page",), "botao": ("button",), "formulario": ("form",), "seguranca": ("security",),
    "dependencia": ("dependency", "import"), "duplicacao": ("duplication", "clone"), "cache": ("cache", "redis"),
    "limite": ("limit", "rate"), "requisicao": ("request",), "resposta": ("response",), "mensagem": ("message",),
    "arquitetura": ("architecture", "module"), "permissao": ("permission", "role"), "chave": ("key", "token"),
    "salva": ("save", "store", "persist"), "leitura": ("read", "load"), "email": ("mail", "smtp"),
}  # fmt: skip
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def _stem(word: str) -> str:
    for ending, replacement in (("coes", "cao"), ("soes", "sao"), ("oes", "ao"), ("ies", "y")):
        if word.endswith(ending) and len(word) > len(ending) + 2:
            return word[: -len(ending)] + replacement
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize(text: str) -> list[str]:
    """`getUserName` e `get_user_name` viram os mesmos termos."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return [_stem(part.lower()) for part in _CAMEL.findall(plain) if len(part) > 1]


def query_terms(question: str) -> list[str]:
    terms = [t for t in tokenize(question) if t not in STOPWORDS]
    expanded = list(terms)
    for term in terms:
        expanded += SYNONYMS.get(term, ())
    return list(dict.fromkeys(expanded))
