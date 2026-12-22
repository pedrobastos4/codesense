from __future__ import annotations

import uuid

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser, Db
from app.core.config import get_settings
from app.core.rate_limit import check_rate
from app.models import Conversation
from app.repositories import queries
from app.schemas.api import ConversationDetail, ConversationIn, ConversationOut, MessageOut, QuestionIn
from app.services.chat import ask

router = APIRouter(tags=["chat"])


@router.get("/repositories/{repository_id}/conversations", response_model=list[ConversationOut])
def list_conversations(repository_id: uuid.UUID, user: CurrentUser, db: Db):
    repository = queries.get_repository(db, user.id, repository_id)
    return db.scalars(
        select(Conversation)
        .where(Conversation.repository_id == repository.id)
        .order_by(Conversation.updated_at.desc())
        .limit(100)
    ).all()


@router.post("/repositories/{repository_id}/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(repository_id: uuid.UUID, data: ConversationIn, user: CurrentUser, db: Db):
    repository = queries.get_repository(db, user.id, repository_id)
    conversation = Conversation(repository_id=repository.id, title=data.title)
    db.add(conversation)
    db.commit()
    return conversation


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: Db):
    return queries.get_conversation(db, user.id, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    db.delete(queries.get_conversation(db, user.id, conversation_id))
    db.commit()


@router.post("/conversations/{conversation_id}/messages", response_model=list[MessageOut], status_code=201)
def send_message(conversation_id: uuid.UUID, data: QuestionIn, user: CurrentUser, db: Db):
    conversation = queries.get_conversation(db, user.id, conversation_id)
    check_rate("ai", str(user.id), get_settings().ai_requests_per_hour, 3600)
    return ask(db, user.id, conversation, data.content)
