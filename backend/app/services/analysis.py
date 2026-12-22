"""Ciclo de vida de uma análise: criar, executar, persistir e comparar com a anterior."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import structlog
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.ai.embeddings import Embedder, LocalEmbedder
from app.ai.factory import get_embedder
from app.analyzers.types import AnalysisResult, Severity
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError, Conflict
from app.models import (
    Activity,
    Analysis,
    AnalyzedFile,
    CodeChunk,
    Dependency,
    FunctionMetric,
    Issue,
    Repository,
    now,
)
from app.repositories import queries
from app.services import ingest
from app.services.runner import run_engine
from app.services.vulnerabilities import add_vulnerabilities

log = structlog.get_logger()
RANK = {severity.value: rank for rank, severity in enumerate(Severity)}
MAX_FUNCTIONS = 5000


def create_analysis(db: Session, repository: Repository) -> Analysis:
    # Trava a linha do repositório para que dois cliques não iniciem duas análises.
    db.scalar(select(Repository.id).where(Repository.id == repository.id).with_for_update())
    limit = now() - timedelta(seconds=get_settings().analysis_timeout + 600)
    active = db.scalars(
        select(Analysis).where(Analysis.repository_id == repository.id, Analysis.status.in_(queries.ACTIVE))
    ).all()
    for analysis in active:
        if (analysis.started_at or analysis.created_at) > limit:
            raise Conflict("Já existe uma análise em andamento para este repositório.")
        analysis.status, analysis.error = "failed", "A análise foi interrompida antes de terminar."
        analysis.finished_at = now()
    analysis = Analysis(repository_id=repository.id)
    db.add(analysis)
    db.commit()
    return analysis


def fail_interrupted(db: Session) -> int:
    """Usado na partida quando as tarefas viviam no processo que caiu."""
    rows = db.scalars(select(Analysis).where(Analysis.status.in_(queries.ACTIVE))).all()
    for analysis in rows:
        analysis.status, analysis.error = "failed", "O servidor reiniciou durante a análise."
        analysis.finished_at = now()
    db.commit()
    return len(rows)


def execute_analysis(analysis_id: uuid.UUID) -> None:
    settings = get_settings()
    workspace = (settings.workspaces_dir / analysis_id.hex[:16]).resolve()
    with SessionLocal() as db:
        analysis = db.get(Analysis, analysis_id)
        if analysis is None or analysis.status != "queued":
            return  # excluída enquanto esperava, ou entregue duas vezes pela fila
        repository = analysis.repository
        analysis.status, analysis.started_at = "running", now()
        db.commit()
        logger = log.bind(analysis_id=str(analysis_id), repository_id=str(repository.id))

        def progress(stage: str, percent: int) -> None:
            analysis.stage, analysis.progress = stage, percent
            db.commit()

        try:
            progress("Obtendo o código", 5)
            workspace.mkdir(parents=True, exist_ok=True)
            checkout = _fetch(repository, workspace)
            analysis.commit_sha, analysis.branch = checkout.commit_sha, checkout.branch
            result = run_engine(checkout.path, workspace / "result.json", progress)
            add_vulnerabilities(result)
            progress("Gravando resultados", 95)
            embedder = get_embedder(queries.get_user_settings(db, repository.user_id))
            _persist(db, analysis, repository, result, embedder)
            logger.info("analysis_completed", score=analysis.score, issues=analysis.issue_count)
        except AppError as error:
            _fail(db, analysis_id, error.message)
            logger.warning("analysis_failed", reason=error.message)
        except Exception:
            _fail(db, analysis_id, "Erro interno durante a análise.")
            logger.exception("analysis_crashed")
        finally:
            ingest.remove_tree(workspace)


def _fetch(repository: Repository, workspace: Path) -> ingest.Checkout:
    if repository.source_type == "github":
        return ingest.clone_github(repository.source_ref, repository.branch, workspace / "src")
    if repository.source_type == "upload":
        archive = get_settings().uploads_dir / repository.source_ref
        if not archive.is_file():
            raise AppError("O arquivo enviado não está mais disponível. Importe o projeto novamente.")
        return ingest.Checkout(ingest.extract_zip(archive, workspace / "src"))
    return ingest.describe_checkout(ingest.resolve_local_path(repository.source_ref))


def _fail(db: Session, analysis_id: uuid.UUID, message: str) -> None:
    db.rollback()
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return
    analysis.status, analysis.error, analysis.finished_at = "failed", message, now()
    repository = analysis.repository
    db.add(
        Activity(
            user_id=repository.user_id, repository_id=repository.id, kind="analysis_failed",
            message=f"A análise de {repository.name} falhou",
        )
    )  # fmt: skip
    db.commit()


def _bulk(db: Session, model: type, rows: list[dict]) -> None:
    for start in range(0, len(rows), 500):
        db.execute(insert(model), rows[start : start + 500])


def _embed(result: AnalysisResult, embedder: Embedder) -> tuple[list[bytes], str]:
    texts = [f"{c.path} {c.symbol}\n{c.content}" for c in result.chunks]
    try:
        matrix, space = embedder.embed_documents(texts), embedder.space
    except AppError as error:
        result.limitations.append(f"{error.message} O índice do chat usou os embeddings locais.")
        local = LocalEmbedder()
        matrix, space = local.embed_documents(texts), local.space
    return [row.tobytes() for row in matrix], space


def _persist(
    db: Session, analysis: Analysis, repository: Repository, result: AnalysisResult, embedder: Embedder
) -> None:
    owner = {"analysis_id": analysis.id}
    vectors, analysis.embedding_space = _embed(result, embedder)
    previous = queries.previous_completed(db, analysis)
    known: set[str] | None = None
    if previous is not None:
        known = set(db.scalars(select(Issue.fingerprint).where(Issue.analysis_id == previous.id)))
    current = {f.fingerprint for f in result.findings}

    per_file: dict[str, list[str]] = defaultdict(list)
    for finding in result.findings:
        per_file[finding.path].append(finding.severity.value)
    _bulk(db, AnalyzedFile, [
        owner | info.model_dump(exclude={"comment_lines"}) | {
            "issue_count": len(per_file[info.path]),
            "worst_severity": min(per_file[info.path], key=RANK.__getitem__, default=None),
        }
        for info in result.files
    ])  # fmt: skip
    functions = sorted(result.functions, key=lambda f: -f.complexity)[:MAX_FUNCTIONS]
    _bulk(db, FunctionMetric, [owner | f.model_dump(exclude={"anonymous", "in_test"}) for f in functions])
    _bulk(db, Issue, [
        owner | f.model_dump(mode="json") | {
            "severity_rank": RANK[f.severity.value],
            "is_new": known is not None and f.fingerprint not in known,
        }
        for f in result.findings
    ])  # fmt: skip
    _bulk(db, Dependency, [owner | e.model_dump() for e in result.edges])
    _bulk(db, CodeChunk, [
        owner | c.model_dump() | {"embedding": vector} for c, vector in zip(result.chunks, vectors, strict=True)
    ])  # fmt: skip

    for name in ("engine_version", "file_count", "dir_count", "size_bytes", "loc", "sloc", "languages", "frameworks",
                 "config_files", "external_dependencies", "metrics", "cycles", "limitations"):  # fmt: skip
        setattr(analysis, name, getattr(result, name))
    analysis.tools = [tool.model_dump() for tool in result.tools]
    if result.score is not None:
        analysis.quality = result.score.model_dump()
        analysis.score, analysis.grade = result.score.overall, result.score.grade
    analysis.issue_count = len(result.findings)
    if known is not None:
        analysis.new_issue_count = len(current - known)
        analysis.resolved_issue_count = len(known - current)
    analysis.status, analysis.stage, analysis.progress = "completed", "Concluída", 100
    analysis.finished_at = now()
    score = "sem nota" if analysis.score is None else f"nota {analysis.score:.0f}"
    db.add(
        Activity(
            user_id=repository.user_id, repository_id=repository.id, kind="analysis_completed",
            message=f"{repository.name} analisado: {score}, {analysis.issue_count} achados",
        )
    )  # fmt: skip
    _prune(db, analysis)
    db.commit()


def _prune(db: Session, current: Analysis) -> None:
    """O índice do chat fica só na análise mais recente; as muito antigas são removidas."""
    others = db.scalars(
        select(Analysis.id)
        .where(Analysis.repository_id == current.repository_id, Analysis.id != current.id)
        .order_by(Analysis.created_at.desc())
    ).all()
    if others:
        db.execute(delete(CodeChunk).where(CodeChunk.analysis_id.in_(others)))
        excess = others[get_settings().analyses_kept_per_repository - 1 :]
        if excess:
            db.execute(delete(Analysis).where(Analysis.id.in_(excess)))
