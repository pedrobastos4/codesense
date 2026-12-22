"""Perguntas sobre o repositório, respondidas apenas com fontes recuperadas."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from pydantic import BaseModel, Field

from app.ai.prompts import CHAT_SYSTEM, Fence, unknown_paths
from app.ai.providers import ChatTurn, LLMProvider, Usage
from app.ai.retrieval import Hit
from app.ai.text import query_terms
from app.models import Analysis, Dependency

ARCHITECTURE_TERMS = {
    "arquitetura", "arquitetural", "arquiteturais", "dependencia", "depende", "dependem", "importa", "importam",
    "modulo", "acoplamento", "ciclo", "circular", "problema", "qualidade", "nota", "score", "divida",
    "complexidade", "seguranca", "vulnerabilidade", "metrica", "estrutura", "organizacao",
}  # fmt: skip

SEVERITY_LABEL = {"critical": "crítica", "high": "alta", "medium": "média", "low": "baixa", "info": "informativa"}


class ChatOutput(BaseModel):
    answer: str = Field(description="Resposta em Markdown com citações [S1]")
    source_ids: list[str]
    sufficient: bool


@dataclass(frozen=True)
class Source:
    id: str
    kind: str  # code | graph | metrics
    label: str
    content: str
    path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    symbol: str = ""


@dataclass(frozen=True)
class ChatResult:
    kind: str
    content: str
    citations: list[dict]
    usage: Usage = field(default_factory=Usage)


def metrics_source(analysis: Analysis) -> str:
    metrics, quality = analysis.metrics or {}, analysis.quality or {}
    lines = [
        f"Quality Score: {analysis.score} (conceito {analysis.grade})",
        *(f"- {c['label']}: {c['score']}" for c in quality.get("categories", []) if c["score"] is not None),
        f"Arquivos: {analysis.file_count}; linhas de código: {analysis.sloc}; funções: {metrics.get('function_count')}",
        "Achados por severidade: "
        + ", ".join(f"{SEVERITY_LABEL[k]} {v}" for k, v in (metrics.get("severity") or {}).items()),
        f"Duplicação: {(metrics.get('duplication_ratio') or 0) * 100:.1f}% das linhas; "
        f"dependências circulares: {metrics.get('cycle_count')}",
        "Regras que mais pesam: "
        + "; ".join(f"{d['label']} ({d['count']})" for d in quality.get("debt_by_rule", [])[:6]),
        "Arquivos que mais pesam: "
        + "; ".join(f"{d['key']} ({d['count']})" for d in quality.get("debt_by_file", [])[:6]),
        *(f"Ciclo: {' → '.join(cycle)}" for cycle in (analysis.cycles or [])[:5]),
    ]
    return "\n".join(lines)


def _list(paths: list[str]) -> str:
    shown = ", ".join(paths[:25]) or "nenhum"
    return shown + (f" e mais {len(paths) - 25}" if len(paths) > 25 else "")


def graph_source(path: str, edges: list[Dependency]) -> str:
    outgoing = sorted(e.target for e in edges if e.source == path)
    incoming = sorted(e.source for e in edges if e.target == path)
    return f"{path}\nImporta ({len(outgoing)}): {_list(outgoing)}\nÉ importado por ({len(incoming)}): {_list(incoming)}"


def build_sources(question: str, analysis: Analysis, hits: list[Hit], edges: list[Dependency],
                  paths: set[str]) -> list[Source]:  # fmt: skip
    sources: list[Source] = []

    def add(**fields) -> None:
        sources.append(Source(id=f"S{len(sources) + 1}", **fields))

    for hit in hits:
        chunk = hit.chunk
        add(kind="code", label=f"{chunk.path}:{chunk.start_line}-{chunk.end_line}", content=chunk.content,
            path=chunk.path, start_line=chunk.start_line, end_line=chunk.end_line, symbol=chunk.symbol)  # fmt: skip
    structural = bool(ARCHITECTURE_TERMS & set(query_terms(question)))
    lowered = question.lower()
    mentioned = [p for p in sorted(paths) if p.lower() in lowered or p.rsplit("/", 1)[-1].lower() in lowered]
    if structural or mentioned:
        ranked = mentioned[:4] or list(dict.fromkeys(h.chunk.path for h in hits))[:4]
        for path in ranked:
            if any(path in {e.source, e.target} for e in edges):
                add(kind="graph", label=f"Dependências de {path}", content=graph_source(path, edges), path=path)
    if structural:
        add(kind="metrics", label="Métricas da análise", content=metrics_source(analysis))
    return sources


def _citation(source: Source) -> dict:
    data = asdict(source)
    data["content"] = source.content[:1500]
    return data


def answer_question(provider: LLMProvider | None, question: str, history: list[ChatTurn],
                    sources: list[Source], known_paths: set[str]) -> ChatResult:  # fmt: skip
    if not sources:
        return ChatResult(
            "insufficient",
            "Não encontrei no repositório nada que sustente uma resposta. Tente citar um arquivo, uma função "
            "ou um termo que apareça no código.",
            [],
        )
    if provider is None:
        text = "Sem um provedor de IA configurado, mostro só o que a busca encontrou no código, sem interpretação."
        return ChatResult("retrieval", text, [_citation(s) for s in sources])
    fence = Fence()
    context = "\n\n".join(f"[{s.id}] {s.kind}\n{fence.wrap(f'{s.label}\n{s.content}')}" for s in sources)
    output, usage = provider.generate(
        CHAT_SYSTEM.format(rules=fence.rules),
        [*history, ChatTurn("user", f"Fontes:\n\n{context}\n\nPergunta: {question}")],
        ChatOutput,
    )
    by_id = {s.id: s for s in sources}
    inline = re.findall(r"\bS\d+\b", " ".join(re.findall(r"\[([^\]]*)\]", output.answer)))
    used = list(dict.fromkeys(i for i in [*inline, *(s.strip("[] ") for s in output.source_ids)] if i in by_id))
    # Citações para fontes inexistentes são removidas do texto.
    answer = re.sub(r"\s*\[(S\d+)\]", lambda m: m[0] if m[1] in by_id else "", output.answer)
    if not output.sufficient or not used:
        note = "" if not output.sufficient else (
            "Não consegui ligar esta resposta a nenhum trecho do repositório, então ela foi descartada."
        )  # fmt: skip
        return ChatResult("insufficient", note or answer, [_citation(by_id[i]) for i in used], usage)
    if missing := unknown_paths(answer, known_paths):
        answer += (
            "\n\n> **Atenção:** a resposta cita caminhos que não existem no repositório: "
            + ", ".join(f"`{p}`" for p in missing) + "."
        )  # fmt: skip
    return ChatResult("answer", answer, [_citation(by_id[i]) for i in used], usage)
