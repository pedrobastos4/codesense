"""Consultas ao banco. Toda leitura por id exige o dono: um id alheio é "não encontrado"."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from app.core.errors import NotFound
from app.models import (
    AIReview,
    Analysis,
    AnalyzedFile,
    CodeChunk,
    Conversation,
    Dependency,
    Issue,
    Message,
    Repository,
    UserSettings,
)

ACTIVE = ("queued", "running")


def get_repository(db: Session, user_id: uuid.UUID, repository_id: uuid.UUID) -> Repository:
    found = db.scalar(select(Repository).where(Repository.id == repository_id, Repository.user_id == user_id))
    if found is None:
        raise NotFound("Repositório não encontrado.")
    return found


def get_analysis(db: Session, user_id: uuid.UUID, analysis_id: uuid.UUID) -> Analysis:
    found = db.scalar(
        select(Analysis).join(Repository).where(Analysis.id == analysis_id, Repository.user_id == user_id)
    )
    if found is None:
        raise NotFound("Análise não encontrada.")
    return found


def get_completed_analysis(db: Session, user_id: uuid.UUID, analysis_id: uuid.UUID) -> Analysis:
    analysis = get_analysis(db, user_id, analysis_id)
    if analysis.status != "completed":
        raise NotFound("Esta análise ainda não tem resultados.")
    return analysis


def get_conversation(db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation:
    found = db.scalar(
        select(Conversation).join(Repository).where(Conversation.id == conversation_id, Repository.user_id == user_id)
    )
    if found is None:
        raise NotFound("Conversa não encontrada.")
    return found


def latest_analyses(db: Session, repository_ids: Sequence[uuid.UUID], completed: bool) -> dict[uuid.UUID, Analysis]:
    """A análise mais recente de cada repositório, em uma única consulta."""
    if not repository_ids:
        return {}
    ranked = select(
        Analysis.id,
        func.row_number().over(partition_by=Analysis.repository_id, order_by=Analysis.created_at.desc()).label("rank"),
    ).where(Analysis.repository_id.in_(repository_ids))
    if completed:
        ranked = ranked.where(Analysis.status == "completed")
    ids = ranked.subquery()
    rows = db.scalars(select(Analysis).join(ids, ids.c.id == Analysis.id).where(ids.c.rank == 1))
    return {row.repository_id: row for row in rows}


def previous_completed(db: Session, analysis: Analysis) -> Analysis | None:
    return db.scalar(
        select(Analysis)
        .where(
            Analysis.repository_id == analysis.repository_id,
            Analysis.status == "completed",
            Analysis.id != analysis.id,
            Analysis.created_at <= analysis.created_at,
        )
        .order_by(Analysis.created_at.desc())
        .limit(1)
    )


def list_issues(db: Session, analysis_id: uuid.UUID) -> Sequence[Issue]:
    return db.scalars(
        select(Issue).where(Issue.analysis_id == analysis_id).order_by(Issue.severity_rank, Issue.path, Issue.id)
    ).all()


def list_files(db: Session, analysis_id: uuid.UUID) -> Sequence[AnalyzedFile]:
    return db.scalars(
        select(AnalyzedFile).where(AnalyzedFile.analysis_id == analysis_id).order_by(AnalyzedFile.path)
    ).all()


def list_edges(db: Session, analysis_id: uuid.UUID) -> Sequence[Dependency]:
    return db.scalars(
        select(Dependency).where(Dependency.analysis_id == analysis_id).order_by(Dependency.source, Dependency.target)
    ).all()


def list_chunks(db: Session, analysis_id: uuid.UUID, with_embedding: bool = True) -> Sequence[CodeChunk]:
    query = select(CodeChunk).where(CodeChunk.analysis_id == analysis_id).order_by(CodeChunk.id)
    return db.scalars(query if with_embedding else query.options(defer(CodeChunk.embedding))).all()


def known_paths(db: Session, analysis_id: uuid.UUID) -> set[str]:
    return set(db.scalars(select(AnalyzedFile.path).where(AnalyzedFile.analysis_id == analysis_id)))


def latest_review(db: Session, analysis_id: uuid.UUID) -> AIReview | None:
    return db.scalar(
        select(AIReview).where(AIReview.analysis_id == analysis_id).order_by(AIReview.created_at.desc()).limit(1)
    )


def get_user_settings(db: Session, user_id: uuid.UUID) -> UserSettings | None:
    return db.get(UserSettings, user_id)


def ai_usage(db: Session, user_id: uuid.UUID) -> dict:
    reviews = db.execute(
        select(func.count(AIReview.id), func.sum(AIReview.input_tokens), func.sum(AIReview.output_tokens))
        .join(Analysis)
        .join(Repository)
        .where(Repository.user_id == user_id, AIReview.status == "completed")
    ).one()
    messages = db.execute(
        select(func.count(Message.id), func.sum(Message.input_tokens), func.sum(Message.output_tokens))
        .join(Conversation)
        .join(Repository)
        .where(Repository.user_id == user_id, Message.role == "assistant", Message.model.is_not(None))
    ).one()
    return {
        "reviews": reviews[0],
        "chat_answers": messages[0],
        "input_tokens": (reviews[1] or 0) + (messages[1] or 0),
        "output_tokens": (reviews[2] or 0) + (messages[2] or 0),
    }
