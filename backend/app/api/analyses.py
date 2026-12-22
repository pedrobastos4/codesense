from __future__ import annotations

import re
import uuid
from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, or_, select

from app.ai.factory import get_llm
from app.analyzers.types import Category, Confidence, Severity
from app.api.deps import CurrentUser, Db
from app.core.config import get_settings
from app.core.rate_limit import check_rate
from app.models import AnalyzedFile, FunctionMetric, Issue
from app.repositories import queries
from app.schemas.api import (
    AnalysisDetail,
    AnalysisSummary,
    ArchitectureOut,
    EdgeOut,
    FileOut,
    FunctionOut,
    IssueOut,
    IssuePage,
    ReviewOut,
    ReviewState,
)
from app.services import reports
from app.services.review import create_review
from app.workers.tasks import enqueue_review

router = APIRouter(prefix="/analyses", tags=["análises"])


@router.get("/{analysis_id}", response_model=AnalysisDetail)
def get_analysis(analysis_id: uuid.UUID, user: CurrentUser, db: Db) -> AnalysisSummary:
    return AnalysisDetail.build(queries.get_analysis(db, user.id, analysis_id))


@router.get("/{analysis_id}/issues", response_model=IssuePage)
def list_issues(
    analysis_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    severity: Annotated[list[Severity] | None, Query()] = None,
    category: Annotated[list[Category] | None, Query()] = None,
    confidence: Annotated[list[Confidence] | None, Query()] = None,
    tool: Annotated[str | None, Query(max_length=40)] = None,
    rule: Annotated[str | None, Query(max_length=120)] = None,
    path: Annotated[str | None, Query(max_length=1000)] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    only_new: bool = False,
    hide_tests: bool = False,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> IssuePage:
    analysis = queries.get_completed_analysis(db, user.id, analysis_id)
    base = [Issue.analysis_id == analysis.id]
    if tool:
        base.append(Issue.tool == tool)
    if rule:
        base.append(Issue.rule_id == rule)
    if path:
        base.append(Issue.path == path)
    if search:
        base.append(or_(*(c.icontains(search, autoescape=True) for c in (Issue.title, Issue.path, Issue.rule_id))))
    if only_new:
        base.append(Issue.is_new.is_(True))
    if hide_tests:
        base.append(Issue.in_test.is_(False))
    chosen = {
        "severity": (Issue.severity, [s.value for s in severity or []]),
        "category": (Issue.category, [c.value for c in category or []]),
        "confidence": (Issue.confidence, [c.value for c in confidence or []]),
    }
    selected = [column.in_(values) for column, values in chosen.values() if values]
    # Cada contagem aplica os outros filtros, mas não o próprio, para mostrar as alternativas.
    facets = {}
    for name, (column, _) in chosen.items():
        others = [c.in_(v) for key, (c, v) in chosen.items() if key != name and v]
        facets[name] = dict(db.execute(select(column, func.count()).where(*base, *others).group_by(column)).all())
    filters = [*base, *selected]
    total = db.scalar(select(func.count(Issue.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Issue)
        .where(*filters)
        .order_by(Issue.severity_rank, Issue.path, Issue.start_line, Issue.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [IssueOut.model_validate(row) for row in rows]
    return IssuePage(items=items, total=total, page=page, page_size=page_size, facets=facets)


@router.get("/{analysis_id}/files", response_model=list[FileOut])
def list_files(analysis_id: uuid.UUID, user: CurrentUser, db: Db):
    return queries.list_files(db, queries.get_completed_analysis(db, user.id, analysis_id).id)


@router.get("/{analysis_id}/functions", response_model=list[FunctionOut])
def list_functions(
    analysis_id: uuid.UUID, user: CurrentUser, db: Db,
    order: Literal["complexity", "length", "nesting"] = "complexity",
    path: Annotated[str | None, Query(max_length=1000)] = None,
    hide_tests: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
):  # fmt: skip
    analysis = queries.get_completed_analysis(db, user.id, analysis_id)
    query = select(FunctionMetric).where(FunctionMetric.analysis_id == analysis.id)
    if path:
        query = query.where(FunctionMetric.path == path)
    if hide_tests:
        tests = select(AnalyzedFile.path).where(AnalyzedFile.analysis_id == analysis.id, AnalyzedFile.is_test)
        query = query.where(FunctionMetric.path.not_in(tests))
    return db.scalars(query.order_by(getattr(FunctionMetric, order).desc(), FunctionMetric.id).limit(limit)).all()


@router.get("/{analysis_id}/architecture", response_model=ArchitectureOut)
def get_architecture(analysis_id: uuid.UUID, user: CurrentUser, db: Db) -> ArchitectureOut:
    analysis = queries.get_completed_analysis(db, user.id, analysis_id)
    return ArchitectureOut(
        modules=[FileOut.model_validate(f) for f in queries.list_files(db, analysis.id) if f.analyzed],
        edges=[EdgeOut.model_validate(e) for e in queries.list_edges(db, analysis.id)],
        cycles=analysis.cycles,
    )


@router.get("/{analysis_id}/review", response_model=ReviewState)
def get_review(analysis_id: uuid.UUID, user: CurrentUser, db: Db) -> ReviewState:
    analysis = queries.get_completed_analysis(db, user.id, analysis_id)
    review = queries.latest_review(db, analysis.id)
    return ReviewState(
        ai_available=get_llm(queries.get_user_settings(db, user.id)) is not None,
        review=ReviewOut.model_validate(review) if review else None,
    )


@router.post("/{analysis_id}/review", response_model=ReviewOut, status_code=202)
def start_review(analysis_id: uuid.UUID, user: CurrentUser, db: Db):
    analysis = queries.get_completed_analysis(db, user.id, analysis_id)
    check_rate("ai", str(user.id), get_settings().ai_requests_per_hour, 3600)
    review = create_review(db, user.id, analysis)
    enqueue_review(review.id)
    db.expire_all()
    return review


@router.get("/{analysis_id}/report")
def get_report(
    analysis_id: uuid.UUID, user: CurrentUser, db: Db, response: Response, format: Literal["pdf", "json"] = "pdf"
):
    analysis = queries.get_completed_analysis(db, user.id, analysis_id)
    check_rate("report", str(user.id), 60, 3600)
    repository = analysis.repository
    review = queries.latest_review(db, analysis.id)
    data = (
        repository, analysis, queries.list_issues(db, analysis.id), queries.list_files(db, analysis.id),
        queries.list_edges(db, analysis.id), review if review and review.status == "completed" else None,
    )  # fmt: skip
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", repository.name).strip("-") or "projeto"
    disposition = f'attachment; filename="codesense-{name}-{analysis.created_at:%Y%m%d}.{format}"'
    if format == "json":
        response.headers["Content-Disposition"] = disposition
        return reports.build_json(*data)
    return Response(
        reports.build_pdf(*data), media_type="application/pdf", headers={"Content-Disposition": disposition}
    )


def severity_totals(analyses) -> dict[str, int]:
    total: Counter[str] = Counter()
    for analysis in analyses:
        total.update((analysis.metrics or {}).get("severity", {}))
    return dict(total)
