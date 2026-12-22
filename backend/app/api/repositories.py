from __future__ import annotations

import re
import uuid
import zipfile

from fastapi import APIRouter, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, Db
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, TooLarge
from app.core.rate_limit import check_rate
from app.models import Activity, Analysis, Repository, User
from app.repositories import queries
from app.schemas.api import AnalysisSummary, GithubIn, RepositoryIn, RepositoryOut
from app.services import ingest
from app.services.analysis import create_analysis
from app.workers.tasks import enqueue_analysis

router = APIRouter(prefix="/repositories", tags=["repositórios"])


def present(db: Db, repositories: list[Repository]) -> list[RepositoryOut]:
    ids = [r.id for r in repositories]
    completed = queries.latest_analyses(db, ids, completed=True)
    newest = queries.latest_analyses(db, ids, completed=False)
    result = []
    for repository in repositories:
        item = RepositoryOut.model_validate(repository)
        item.source_url = repository.source_ref if repository.source_type == "github" else None
        if repository.id in completed:
            item.latest = AnalysisSummary.build(completed[repository.id])
        current = newest.get(repository.id)
        if current is not None and current.status != "completed":
            item.current = AnalysisSummary.build(current)
        result.append(item)
    return result


def _limit_analyses(user: User) -> None:
    check_rate("analysis", str(user.id), get_settings().analyses_per_hour, 3600)


def _create(db: Db, user: User, repository: Repository) -> RepositoryOut:
    total = db.scalar(select(func.count(Repository.id)).where(Repository.user_id == user.id)) or 0
    if total >= get_settings().max_repositories_per_user:
        raise Conflict("Você atingiu o limite de repositórios. Exclua um para adicionar outro.")
    db.add(repository)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise Conflict("Este repositório já está cadastrado.") from error
    db.add(
        Activity(
            user_id=user.id, repository_id=repository.id, kind="repository_added",
            message=f"{repository.name} adicionado",
        )
    )  # fmt: skip
    analysis = create_analysis(db, repository)
    enqueue_analysis(analysis.id)
    db.expire_all()
    return present(db, [repository])[0]


@router.get("", response_model=list[RepositoryOut])
def list_repositories(user: CurrentUser, db: Db) -> list[RepositoryOut]:
    rows = db.scalars(select(Repository).where(Repository.user_id == user.id).order_by(Repository.created_at.desc()))
    return present(db, list(rows))


@router.post("", response_model=RepositoryOut, status_code=201)
def add_repository(data: RepositoryIn, user: CurrentUser, db: Db) -> RepositoryOut:
    _limit_analyses(user)
    if isinstance(data, GithubIn):
        url, name, branch = ingest.parse_github_url(data.url)
        if data.branch:
            branch = ingest.validate_branch(data.branch)
        repository = Repository(user_id=user.id, name=name, source_type="github", source_ref=url, branch=branch)
    else:
        path = ingest.resolve_local_path(data.path)
        repository = Repository(user_id=user.id, name=path.name, source_type="local", source_ref=str(path))
    return _create(db, user, repository)


@router.post("/upload", response_model=RepositoryOut, status_code=201)
def upload_repository(file: UploadFile, user: CurrentUser, db: Db) -> RepositoryOut:
    _limit_analyses(user)
    settings = get_settings()
    name = re.sub(r"[^\w .()-]", "_", (file.filename or "projeto.zip").rsplit(".", 1)[0])[:120].strip() or "projeto"
    if not zipfile.is_zipfile(file.file):
        raise AppError("Envie o projeto em um arquivo .zip válido.")
    file.file.seek(0)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    stored = settings.uploads_dir / f"{uuid.uuid4().hex}.zip"
    try:
        written = 0
        with stored.open("wb") as target:
            while block := file.file.read(1024 * 1024):
                written += len(block)
                if written > settings.max_upload_bytes:
                    raise TooLarge("O arquivo passa do tamanho máximo permitido.")
                target.write(block)
        return _create(db, user, Repository(user_id=user.id, name=name, source_type="upload", source_ref=stored.name))
    except Exception:
        stored.unlink(missing_ok=True)
        raise


@router.get("/{repository_id}", response_model=RepositoryOut)
def get_repository(repository_id: uuid.UUID, user: CurrentUser, db: Db) -> RepositoryOut:
    return present(db, [queries.get_repository(db, user.id, repository_id)])[0]


@router.delete("/{repository_id}", status_code=204)
def delete_repository(repository_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    repository = queries.get_repository(db, user.id, repository_id)
    archive = get_settings().uploads_dir / repository.source_ref if repository.source_type == "upload" else None
    db.add(Activity(user_id=user.id, kind="repository_removed", message=f"{repository.name} removido"))
    db.delete(repository)
    db.commit()
    if archive is not None:
        archive.unlink(missing_ok=True)


@router.post("/{repository_id}/analyses", response_model=AnalysisSummary, status_code=202)
def start_analysis(repository_id: uuid.UUID, user: CurrentUser, db: Db) -> AnalysisSummary:
    repository = queries.get_repository(db, user.id, repository_id)
    _limit_analyses(user)
    analysis = create_analysis(db, repository)
    enqueue_analysis(analysis.id)
    db.refresh(analysis)
    return AnalysisSummary.build(analysis)


@router.get("/{repository_id}/analyses", response_model=list[AnalysisSummary])
def list_analyses(repository_id: uuid.UUID, user: CurrentUser, db: Db) -> list[AnalysisSummary]:
    repository = queries.get_repository(db, user.id, repository_id)
    rows = db.scalars(
        select(Analysis).where(Analysis.repository_id == repository.id).order_by(Analysis.created_at.desc()).limit(50)
    )
    return [AnalysisSummary.build(row) for row in rows]
