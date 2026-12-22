from __future__ import annotations

import uuid

import structlog
from sqlalchemy.orm import Session

from app.ai.chat import answer_question, build_sources
from app.ai.factory import get_embedder, get_llm
from app.ai.providers import ChatTurn
from app.ai.retrieval import search
from app.core.errors import AppError, Conflict
from app.models import Conversation, Message, now
from app.repositories import queries

log = structlog.get_logger()
HISTORY = 6


def ask(db: Session, user_id: uuid.UUID, conversation: Conversation, question: str) -> tuple[Message, Message]:
    analysis = queries.latest_analyses(db, [conversation.repository_id], completed=True).get(conversation.repository_id)
    if analysis is None:
        raise Conflict("Analise o repositório antes de conversar sobre ele.")
    settings = queries.get_user_settings(db, user_id)
    provider = get_llm(settings)
    embedder = get_embedder(settings)
    # O provedor de embeddings pode ter mudado depois da indexação; aí só a busca por termos vale.
    usable = embedder if embedder.space == analysis.embedding_space else None
    chunks = list(queries.list_chunks(db, analysis.id))
    try:
        hits = search(chunks, question, usable)
    except AppError as error:
        log.warning("semantic_search_unavailable", reason=error.message)
        hits = search(chunks, question, None)
    paths = queries.known_paths(db, analysis.id)
    sources = build_sources(question, analysis, hits, list(queries.list_edges(db, analysis.id)), paths)
    history = [
        ChatTurn("assistant" if m.role == "assistant" else "user", m.content[:4000])
        for m in conversation.messages[-HISTORY:]
    ]
    result = answer_question(provider, question, history, sources, paths)
    asked = Message(conversation_id=conversation.id, role="user", content=question)
    db.add(asked)
    db.flush()
    used_model = provider is not None and result.usage.output_tokens > 0
    answered = Message(
        conversation_id=conversation.id, role="assistant", content=result.content, kind=result.kind,
        citations=result.citations, model=f"{provider.name}/{provider.model}" if provider and used_model else None,
        input_tokens=result.usage.input_tokens, output_tokens=result.usage.output_tokens,
    )  # fmt: skip
    db.add(answered)
    conversation.updated_at = now()
    db.commit()
    return asked, answered
