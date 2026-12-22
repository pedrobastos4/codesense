from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

Json = JSON().with_variant(JSONB(), "postgresql")


class UtcDateTime(TypeDecorator):
    """Datas sempre com fuso UTC, inclusive no SQLite, que descarta o fuso."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


def now() -> datetime:
    return datetime.now(UTC)


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _parent(target: str, index: bool = True) -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey(f"{target}.id", ondelete="CASCADE"), index=index)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _id()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)


class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _parent("users")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, index=True)
    user: Mapped[User] = relationship()


class UserSettings(Base):
    __tablename__ = "user_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    ai_provider: Mapped[str] = mapped_column(String(32), default="default")
    ai_model: Mapped[str] = mapped_column(String(120), default="")
    ai_base_url: Mapped[str] = mapped_column(String(500), default="")
    ai_key_encrypted: Mapped[str | None] = mapped_column(Text)
    embedding_provider: Mapped[str] = mapped_column(String(32), default="local")
    embedding_model: Mapped[str] = mapped_column(String(120), default="")
    hide_info: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now, onupdate=now)


class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (
        UniqueConstraint("user_id", "source_type", "source_ref"),
        CheckConstraint("source_type IN ('github', 'upload', 'local')", name="ck_repository_source"),
    )
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _parent("users")
    name: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(16))
    # github: URL canônica; upload: nome do arquivo em uploads/; local: caminho absoluto.
    source_ref: Mapped[str] = mapped_column(String(1000))
    branch: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    analyses: Mapped[list[Analysis]] = relationship(back_populates="repository", passive_deletes=True)


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (Index("ix_analyses_repository_created", "repository_id", "created_at"),)
    id: Mapped[uuid.UUID] = _id()
    repository_id: Mapped[uuid.UUID] = _parent("repositories", index=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(120), default="Na fila")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    branch: Mapped[str | None] = mapped_column(String(200))
    engine_version: Mapped[str | None] = mapped_column(String(20))
    score: Mapped[float | None] = mapped_column(Float)
    grade: Mapped[str | None] = mapped_column(String(2))
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    dir_count: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    loc: Mapped[int] = mapped_column(Integer, default=0)
    sloc: Mapped[int] = mapped_column(Integer, default=0)
    issue_count: Mapped[int] = mapped_column(Integer, default=0)
    new_issue_count: Mapped[int | None] = mapped_column(Integer)
    resolved_issue_count: Mapped[int | None] = mapped_column(Integer)
    languages: Mapped[list] = mapped_column(Json, default=list)
    frameworks: Mapped[list] = mapped_column(Json, default=list)
    config_files: Mapped[list] = mapped_column(Json, default=list)
    external_dependencies: Mapped[list] = mapped_column(Json, default=list)
    metrics: Mapped[dict] = mapped_column(Json, default=dict)
    quality: Mapped[dict | None] = mapped_column(Json)
    cycles: Mapped[list] = mapped_column(Json, default=list)
    tools: Mapped[list] = mapped_column(Json, default=list)
    limitations: Mapped[list] = mapped_column(Json, default=list)
    embedding_space: Mapped[str | None] = mapped_column(String(200))
    repository: Mapped[Repository] = relationship(back_populates="analyses")


class AnalyzedFile(Base):
    __tablename__ = "analyzed_files"
    __table_args__ = (UniqueConstraint("analysis_id", "path"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[uuid.UUID] = _parent("analyses", index=False)
    path: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    loc: Mapped[int] = mapped_column(Integer)
    sloc: Mapped[int] = mapped_column(Integer)
    is_test: Mapped[bool] = mapped_column(Boolean)
    analyzed: Mapped[bool] = mapped_column(Boolean)
    function_count: Mapped[int] = mapped_column(Integer)
    max_complexity: Mapped[int] = mapped_column(Integer)
    avg_complexity: Mapped[float] = mapped_column(Float)
    maintainability_index: Mapped[float | None] = mapped_column(Float)
    duplicated_lines: Mapped[int] = mapped_column(Integer)
    fan_in: Mapped[int] = mapped_column(Integer)
    fan_out: Mapped[int] = mapped_column(Integer)
    instability: Mapped[float | None] = mapped_column(Float)
    in_cycle: Mapped[bool] = mapped_column(Boolean)
    is_hub: Mapped[bool] = mapped_column(Boolean)
    issue_count: Mapped[int] = mapped_column(Integer, default=0)
    worst_severity: Mapped[str | None] = mapped_column(String(16))


class FunctionMetric(Base):
    __tablename__ = "function_metrics"
    __table_args__ = (Index("ix_function_metrics_rank", "analysis_id", "complexity"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[uuid.UUID] = _parent("analyses", index=False)
    path: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    start_line: Mapped[int] = mapped_column(Integer)
    end_line: Mapped[int] = mapped_column(Integer)
    length: Mapped[int] = mapped_column(Integer)
    complexity: Mapped[int] = mapped_column(Integer)
    parameters: Mapped[int] = mapped_column(Integer)
    nesting: Mapped[int] = mapped_column(Integer)


class Issue(Base):
    __tablename__ = "issues"
    __table_args__ = (
        Index("ix_issues_filter", "analysis_id", "severity_rank", "category"),
        Index("ix_issues_fingerprint", "analysis_id", "fingerprint"),
    )
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[uuid.UUID] = _parent("analyses", index=False)
    fingerprint: Mapped[str] = mapped_column(String(40))
    tool: Mapped[str] = mapped_column(String(40))
    rule_id: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))
    severity_rank: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[str] = mapped_column(String(16))
    path: Mapped[str] = mapped_column(Text)
    start_line: Mapped[int | None] = mapped_column(Integer)
    end_line: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[str] = mapped_column(Text, default="")
    cwe: Mapped[str | None] = mapped_column(String(20))
    in_test: Mapped[bool] = mapped_column(Boolean, default=False)
    is_new: Mapped[bool] = mapped_column(Boolean, default=False)
    also_detected_by: Mapped[list] = mapped_column(Json, default=list)


class Dependency(Base):
    __tablename__ = "dependencies"
    __table_args__ = (UniqueConstraint("analysis_id", "source", "target"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[uuid.UUID] = _parent("analyses", index=False)
    source: Mapped[str] = mapped_column(Text)
    target: Mapped[str] = mapped_column(Text)
    line: Mapped[int] = mapped_column(Integer)
    statement: Mapped[str] = mapped_column(Text)
    type_only: Mapped[bool] = mapped_column(Boolean)
    deferred: Mapped[bool] = mapped_column(Boolean)


class CodeChunk(Base):
    __tablename__ = "code_chunks"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[uuid.UUID] = _parent("analyses")
    path: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(40))
    start_line: Mapped[int] = mapped_column(Integer)
    end_line: Mapped[int] = mapped_column(Integer)
    symbol: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)


class AIReview(Base):
    __tablename__ = "ai_reviews"
    id: Mapped[uuid.UUID] = _id()
    analysis_id: Mapped[uuid.UUID] = _parent("analyses")
    status: Mapped[str] = mapped_column(String(16), default="queued")
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str | None] = mapped_column(Text)
    issues_sent: Mapped[int] = mapped_column(Integer, default=0)
    discarded: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    recommendations: Mapped[list[AIRecommendation]] = relationship(
        order_by="AIRecommendation.priority", passive_deletes=True
    )


class AIRecommendation(Base):
    __tablename__ = "ai_recommendations"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    review_id: Mapped[uuid.UUID] = _parent("ai_reviews")
    # Arquivo, linhas, categoria, severidade e evidência vêm do achado, nunca do modelo.
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id", ondelete="CASCADE"), index=True)
    related_issue_ids: Mapped[list] = mapped_column(Json, default=list)
    priority: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    consequence: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    example: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[str] = mapped_column(String(16))
    issue: Mapped[Issue] = relationship()


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[uuid.UUID] = _id()
    repository_id: Mapped[uuid.UUID] = _parent("repositories")
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    messages: Mapped[list[Message]] = relationship(order_by="Message.id", passive_deletes=True)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[uuid.UUID] = _parent("conversations")
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    # answer | insufficient | retrieval (sem IA: só os trechos encontrados)
    kind: Mapped[str] = mapped_column(String(16), default="answer")
    citations: Mapped[list] = mapped_column(Json, default=list)
    model: Mapped[str | None] = mapped_column(String(160))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (Index("ix_activities_user_created", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = _parent("users", index=False)
    repository_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
