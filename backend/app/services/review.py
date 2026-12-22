from __future__ import annotations

import uuid

import structlog
from sqlalchemy.orm import Session

from app.ai.factory import require_llm
from app.ai.review import generate_review, select_issues
from app.core.database import SessionLocal
from app.core.errors import AppError, Conflict
from app.models import Activity, AIReview, Analysis, now
from app.repositories import queries

log = structlog.get_logger()


def create_review(db: Session, user_id: uuid.UUID, analysis: Analysis) -> AIReview:
    provider = require_llm(queries.get_user_settings(db, user_id))
    latest = queries.latest_review(db, analysis.id)
    if latest and latest.status in queries.ACTIVE and (now() - latest.created_at).total_seconds() < 900:
        raise Conflict("Já existe uma revisão em andamento para esta análise.")
    if analysis.issue_count == 0:
        raise Conflict("Não há achados para revisar nesta análise.")
    review = AIReview(analysis_id=analysis.id, provider=provider.name, model=provider.model)
    db.add(review)
    db.commit()
    return review


def execute_review(review_id: uuid.UUID) -> None:
    with SessionLocal() as db:
        review = db.get(AIReview, review_id)
        if review is None or review.status != "queued":
            return
        analysis = db.get_one(Analysis, review.analysis_id)
        repository = analysis.repository
        review.status = "running"
        db.commit()
        try:
            provider = require_llm(queries.get_user_settings(db, repository.user_id))
            issues = select_issues(list(queries.list_issues(db, analysis.id)))
            if not issues:
                raise AppError("Só há achados informativos; não há o que revisar.")
            chunks = list(queries.list_chunks(db, analysis.id, with_embedding=False))
            result = generate_review(provider, analysis, issues, chunks, queries.known_paths(db, analysis.id))
            review.recommendations = result.recommendations
            review.summary, review.discarded, review.issues_sent = result.summary, result.discarded, len(issues)
            review.input_tokens, review.output_tokens = result.usage.input_tokens, result.usage.output_tokens
            review.status = "completed"
            db.add(
                Activity(
                    user_id=repository.user_id, repository_id=repository.id, kind="review_completed",
                    message=f"Revisão com IA de {repository.name}: {len(result.recommendations)} recomendações",
                )
            )  # fmt: skip
        except Exception as error:
            db.rollback()
            review = db.get_one(AIReview, review_id)
            review.status = "failed"
            review.error = error.message if isinstance(error, AppError) else "Erro interno durante a revisão."
            if not isinstance(error, AppError):
                log.exception("review_crashed", review_id=str(review_id))
        review.finished_at = now()
        db.commit()
