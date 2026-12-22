"""Dashboard, configurações e metadados públicos."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app import __version__
from app.ai.factory import get_llm, require_llm
from app.ai.net import validate_ai_url
from app.ai.providers import ChatTurn
from app.analyzers.scoring import CATEGORIES, CONFIDENCE_WEIGHT, GRADES, SEVERITY_WEIGHT, TEST_WEIGHT
from app.analyzers.types import ENGINE_VERSION
from app.api.analyses import severity_totals
from app.api.deps import CurrentUser, Db
from app.api.repositories import present
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import check_rate
from app.core.security import encrypt
from app.models import Activity, Analysis, Issue, Repository, UserSettings
from app.repositories import queries
from app.schemas.api import (
    ActivityOut,
    AnalysisSummary,
    CriticalIssue,
    DashboardOut,
    IssueOut,
    MetaOut,
    SettingsIn,
    SettingsOut,
)

router = APIRouter()


@router.get("/dashboard", response_model=DashboardOut, tags=["dashboard"])
def dashboard(user: CurrentUser, db: Db) -> DashboardOut:
    repositories = list(
        db.scalars(select(Repository).where(Repository.user_id == user.id).order_by(Repository.created_at.desc()))
    )
    names = {r.id: r.name for r in repositories}
    latest = queries.latest_analyses(db, list(names), completed=True)
    owners = {a.id: a.repository_id for a in latest.values()}
    critical = db.scalars(
        select(Issue)
        .where(Issue.analysis_id.in_(owners), Issue.severity.in_(["critical", "high"]), Issue.in_test.is_(False))
        .order_by(Issue.severity_rank, Issue.id)
        .limit(8)
    )
    recent = db.scalars(
        select(Analysis).join(Repository).where(Repository.user_id == user.id)
        .order_by(Analysis.created_at.desc()).limit(8)
    )  # fmt: skip
    activities = db.scalars(
        select(Activity).where(Activity.user_id == user.id).order_by(Activity.created_at.desc()).limit(10)
    )
    scores = [a.score for a in latest.values() if a.score is not None]
    return DashboardOut(
        repositories=present(db, repositories),
        average_score=round(sum(scores) / len(scores), 1) if scores else None,
        severity=severity_totals(latest.values()),
        critical_issues=[
            CriticalIssue(
                **IssueOut.model_validate(i).model_dump(), repository_id=owners[i.analysis_id],
                repository_name=names[owners[i.analysis_id]],
            )
            for i in critical
        ],
        recent_analyses=[AnalysisSummary.build(a) for a in recent],
        activities=[ActivityOut.model_validate(a) for a in activities],
    )  # fmt: skip


def _present_settings(db: Db, user: CurrentUser) -> SettingsOut:
    row = queries.get_user_settings(db, user.id) or UserSettings(
        ai_provider="default", ai_model="", ai_base_url="", embedding_provider="local", embedding_model="",
        hide_info=False,
    )  # fmt: skip
    try:
        provider = get_llm(row)
    except AppError:
        provider = None
    return SettingsOut(
        ai_provider=row.ai_provider, ai_model=row.ai_model, ai_base_url=row.ai_base_url,
        has_api_key=bool(row.ai_key_encrypted), embedding_provider=row.embedding_provider,
        embedding_model=row.embedding_model, hide_info=row.hide_info, ai_available=provider is not None,
        active_model=provider.model if provider else None, installation_provider=get_settings().ai_provider,
        usage=queries.ai_usage(db, user.id),
    )  # fmt: skip


@router.get("/settings", response_model=SettingsOut, tags=["configurações"])
def read_settings(user: CurrentUser, db: Db) -> SettingsOut:
    return _present_settings(db, user)


@router.put("/settings", response_model=SettingsOut, tags=["configurações"])
def update_settings(data: SettingsIn, user: CurrentUser, db: Db) -> SettingsOut:
    needs_url = data.ai_provider == "openai_compatible" or data.embedding_provider == "openai_compatible"
    if needs_url:
        validate_ai_url(data.ai_base_url)
    if data.ai_provider == "openai_compatible" and not data.ai_model:
        raise AppError("Informe o nome do modelo.")
    if data.embedding_provider == "openai_compatible" and not data.embedding_model:
        raise AppError("Informe o nome do modelo de embeddings.")
    row = queries.get_user_settings(db, user.id)
    if row is None:
        row = UserSettings(user_id=user.id)
        db.add(row)
    elif row.ai_key_encrypted and data.ai_api_key is None and (
        row.ai_base_url != data.ai_base_url or row.ai_provider != data.ai_provider
    ):  # fmt: skip
        # A chave pertence ao destino em que foi cadastrada; outro destino não a recebe.
        row.ai_key_encrypted = None
    for name in ("ai_provider", "ai_model", "ai_base_url", "embedding_provider", "embedding_model", "hide_info"):
        setattr(row, name, getattr(data, name))
    if data.ai_api_key is not None:
        row.ai_key_encrypted = encrypt(data.ai_api_key) if data.ai_api_key else None
    db.commit()
    return _present_settings(db, user)


class _Ping(BaseModel):
    ok: bool


@router.post("/settings/test-ai", tags=["configurações"])
def test_ai(user: CurrentUser, db: Db) -> dict:
    check_rate("ai", str(user.id), get_settings().ai_requests_per_hour, 3600)
    provider = require_llm(queries.get_user_settings(db, user.id))
    provider.generate("Responda ao teste de conexão.", [ChatTurn("user", "Devolva ok como true.")], _Ping)
    return {"provider": provider.name, "model": provider.model}


@router.get("/meta", response_model=MetaOut, tags=["sistema"])
def meta() -> MetaOut:
    settings = get_settings()
    return MetaOut(
        version=__version__,
        engine_version=ENGINE_VERSION,
        registration_enabled=settings.registration_enabled,
        local_import_enabled=bool(settings.local_roots),
        max_upload_bytes=settings.max_upload_bytes,
        score_categories=[
            {"key": key, "label": label, "weight": weight, "decay": decay, "measure": measure}
            for key, (label, weight, decay, _, measure) in CATEGORIES.items()
        ],
        severity_weights={k.value: v for k, v in SEVERITY_WEIGHT.items()},
        confidence_weights={k.value: v for k, v in CONFIDENCE_WEIGHT.items()},
        test_weight=TEST_WEIGHT,
        grades=[{"minimum": floor, "grade": letter} for floor, letter in GRADES],
    )
