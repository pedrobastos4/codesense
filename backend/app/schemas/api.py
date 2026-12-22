"""Contratos da API. As respostas são montadas explicitamente a partir dos modelos."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]


class RegisterIn(BaseModel):
    name: Name
    email: EmailStr
    password: Password


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class PasswordIn(BaseModel):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    new_password: Password


class UserOut(Out):
    id: uuid.UUID
    name: str
    email: str
    created_at: datetime


class GithubIn(BaseModel):
    source_type: Literal["github"]
    url: Annotated[str, StringConstraints(max_length=500)]
    branch: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class LocalIn(BaseModel):
    source_type: Literal["local"]
    path: Annotated[str, StringConstraints(min_length=1, max_length=1000)]


RepositoryIn = Annotated[GithubIn | LocalIn, Field(discriminator="source_type")]


class AnalysisSummary(Out):
    id: uuid.UUID
    repository_id: uuid.UUID
    status: str
    stage: str
    progress: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    commit_sha: str | None
    branch: str | None
    score: float | None
    grade: str | None
    file_count: int
    dir_count: int
    size_bytes: int
    loc: int
    sloc: int
    issue_count: int
    new_issue_count: int | None
    resolved_issue_count: int | None
    languages: list[dict]
    severity: dict[str, int] = {}
    category_scores: dict[str, float | None] = {}

    @classmethod
    def build(cls, analysis) -> AnalysisSummary:
        summary = cls.model_validate(analysis)
        summary.severity = (analysis.metrics or {}).get("severity", {})
        summary.category_scores = {c["key"]: c["score"] for c in (analysis.quality or {}).get("categories", [])}
        return summary


class AnalysisDetail(AnalysisSummary):
    engine_version: str | None
    frameworks: list[dict]
    config_files: list[str]
    external_dependencies: list[dict]
    metrics: dict
    quality: dict | None
    cycles: list[list[str]]
    tools: list[dict]
    limitations: list[str]


class RepositoryOut(Out):
    id: uuid.UUID
    name: str
    source_type: str
    source_url: str | None = None
    branch: str | None
    created_at: datetime
    latest: AnalysisSummary | None = None  # última concluída
    current: AnalysisSummary | None = None  # em andamento, ou a falha mais recente


class IssueOut(Out):
    id: int
    tool: str
    rule_id: str
    category: str
    severity: str
    confidence: str
    path: str
    start_line: int | None
    end_line: int | None
    title: str
    message: str
    recommendation: str
    evidence: str
    cwe: str | None
    in_test: bool
    is_new: bool
    also_detected_by: list[str]


class IssuePage(BaseModel):
    items: list[IssueOut]
    total: int
    page: int
    page_size: int
    facets: dict[str, dict[str, int]]


class FileOut(Out):
    path: str
    language: str
    size_bytes: int
    loc: int
    sloc: int
    is_test: bool
    analyzed: bool
    function_count: int
    max_complexity: int
    avg_complexity: float
    maintainability_index: float | None
    duplicated_lines: int
    fan_in: int
    fan_out: int
    instability: float | None
    in_cycle: bool
    is_hub: bool
    issue_count: int
    worst_severity: str | None


class FunctionOut(Out):
    path: str
    name: str
    start_line: int
    end_line: int
    length: int
    complexity: int
    parameters: int
    nesting: int


class EdgeOut(Out):
    source: str
    target: str
    line: int
    statement: str
    type_only: bool
    deferred: bool


class ArchitectureOut(BaseModel):
    modules: list[FileOut]
    edges: list[EdgeOut]
    cycles: list[list[str]]


class RecommendationOut(Out):
    id: int
    priority: int
    title: str
    explanation: str
    consequence: str
    recommendation: str
    example: str
    confidence: str
    issue: IssueOut
    related_issue_ids: list[int]


class ReviewOut(Out):
    id: uuid.UUID
    status: str
    provider: str
    model: str
    summary: str
    error: str | None
    issues_sent: int
    discarded: int
    input_tokens: int
    output_tokens: int
    created_at: datetime
    finished_at: datetime | None
    recommendations: list[RecommendationOut]


class ReviewState(BaseModel):
    ai_available: bool
    review: ReviewOut | None


class ConversationIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] = "Nova conversa"


class QuestionIn(BaseModel):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=4000)]


class MessageOut(Out):
    id: int
    role: str
    content: str
    kind: str
    citations: list[dict]
    model: str | None
    created_at: datetime


class ConversationOut(Out):
    id: uuid.UUID
    repository_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class ActivityOut(Out):
    id: int
    kind: str
    message: str
    repository_id: uuid.UUID | None
    created_at: datetime


class CriticalIssue(IssueOut):
    repository_id: uuid.UUID
    repository_name: str


class DashboardOut(BaseModel):
    repositories: list[RepositoryOut]
    average_score: float | None
    severity: dict[str, int]
    critical_issues: list[CriticalIssue]
    recent_analyses: list[AnalysisSummary]
    activities: list[ActivityOut]


class SettingsIn(BaseModel):
    ai_provider: Literal["default", "none", "anthropic", "openai_compatible"]
    ai_model: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    ai_base_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    # None mantém a chave atual; texto vazio remove.
    ai_api_key: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    embedding_provider: Literal["local", "openai_compatible"] = "local"
    embedding_model: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    hide_info: bool = False


class SettingsOut(BaseModel):
    ai_provider: str
    ai_model: str
    ai_base_url: str
    has_api_key: bool
    embedding_provider: str
    embedding_model: str
    hide_info: bool
    ai_available: bool
    active_model: str | None
    installation_provider: str
    usage: dict


class MetaOut(BaseModel):
    version: str
    engine_version: str
    registration_enabled: bool
    local_import_enabled: bool
    max_upload_bytes: int
    score_categories: list[dict]
    severity_weights: dict[str, float]
    confidence_weights: dict[str, float]
    test_weight: float
    grades: list[dict]
