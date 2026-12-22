"""Fluxos completos pela API, com o motor real."""

from __future__ import annotations

import io
import json
import uuid

import pytest
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import CodeChunk

pytestmark = pytest.mark.usefixtures("fast_engine")


def get(client, path, **params):
    response = client.get(f"/api/v1{path}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_upload_produces_a_complete_analysis(client, upload):
    repository = upload(client, "cycles")
    latest = repository["latest"]
    assert latest["status"] == "completed"
    assert repository["current"] is None
    assert 0 <= latest["score"] <= 100
    detail = get(client, f"/analyses/{latest['id']}")
    assert detail["cycles"] == [["shop/cart.py", "shop/orders.py"]]
    assert {t["name"] for t in detail["tools"]} == {"Tree-sitter", "Radon", "Ruff", "Semgrep"}
    graph = get(client, f"/analyses/{latest['id']}/architecture")
    paths = {m["path"] for m in graph["modules"]}
    assert graph["edges"]
    assert all({e["source"], e["target"]} <= paths for e in graph["edges"])


def test_real_child_process_produces_the_same_result(client, upload, monkeypatch):
    from app.services import analysis
    from app.services.runner import run_engine

    monkeypatch.setattr(analysis, "run_engine", run_engine)
    repository = upload(client, "duplicated")
    assert repository["current"] is None, repository["current"]
    assert repository["latest"]["issue_count"] >= 1
    assert list(get_settings().workspaces_dir.iterdir()) == []


def test_engine_timeout_fails_cleanly(client, upload, monkeypatch):
    from app.services import analysis
    from app.services.runner import run_engine

    monkeypatch.setattr(analysis, "run_engine", run_engine)
    monkeypatch.setattr(get_settings(), "analysis_timeout", 0.05)
    repository = upload(client, "clean")
    assert repository["latest"] is None
    assert repository["current"]["status"] == "failed"
    assert "tempo limite" in repository["current"]["error"]


def test_issue_filters_and_facets(client, upload):
    analysis = upload(client, "lint")["latest"]["id"]
    everything = get(client, f"/analyses/{analysis}/issues", page_size=100)
    assert everything["total"] == len(everything["items"])
    naming = get(client, f"/analyses/{analysis}/issues", category="naming")
    assert {i["category"] for i in naming["items"]} == {"naming"}
    assert naming["facets"]["category"] == everything["facets"]["category"]
    assert sum(naming["facets"]["severity"].values()) == naming["total"]
    found = get(client, f"/analyses/{analysis}/issues", search="legacy.js")
    assert {i["path"] for i in found["items"]} == {"legacy.js"}
    assert get(client, f"/analyses/{analysis}/issues", search="100%_")["total"] == 0
    bad = client.get(f"/api/v1/analyses/{analysis}/issues", params={"severity": "enorme"})
    assert bad.status_code == 422


def test_second_analysis_reports_what_changed(client, upload):
    repository = upload(client, "lint")
    archive = next(iter(get_settings().uploads_dir.glob("*.zip")))
    from tests.conftest import zip_fixture

    for old in get_settings().uploads_dir.glob("*.zip"):
        old.write_bytes(zip_fixture("lint", {"extra.py": "import sys\n", "problems.py.txt": ""}))
    assert archive.exists()
    response = client.post(f"/api/v1/repositories/{repository['id']}/analyses")
    assert response.status_code == 202
    second = get(client, f"/repositories/{repository['id']}")["latest"]
    assert second["new_issue_count"] == 1
    assert second["resolved_issue_count"] == 0
    new = get(client, f"/analyses/{second['id']}/issues", only_new=True)
    assert [(i["path"], i["rule_id"]) for i in new["items"]] == [("extra.py", "ruff/F401")]
    assert len(get(client, f"/repositories/{repository['id']}/analyses")) == 2
    with SessionLocal() as db:
        owners = {c.analysis_id for c in db.query(CodeChunk)}
    assert owners == {uuid.UUID(second["id"])}  # só a análise atual mantém índice


def test_users_cannot_reach_each_other_data(make_client, upload):
    ana, bob = make_client("ana@example.com"), make_client("bob@example.com")
    repository = upload(ana, "clean")
    analysis = repository["latest"]["id"]
    conversation = ana.post(f"/api/v1/repositories/{repository['id']}/conversations", json={}).json()["id"]
    targets = [
        ("GET", f"/repositories/{repository['id']}"), ("DELETE", f"/repositories/{repository['id']}"),
        ("POST", f"/repositories/{repository['id']}/analyses"), ("GET", f"/repositories/{repository['id']}/analyses"),
        ("GET", f"/repositories/{repository['id']}/conversations"),
        ("POST", f"/repositories/{repository['id']}/conversations"), ("GET", f"/analyses/{analysis}"),
        ("GET", f"/analyses/{analysis}/issues"), ("GET", f"/analyses/{analysis}/files"),
        ("GET", f"/analyses/{analysis}/functions"), ("GET", f"/analyses/{analysis}/architecture"),
        ("GET", f"/analyses/{analysis}/review"), ("POST", f"/analyses/{analysis}/review"),
        ("GET", f"/analyses/{analysis}/report"), ("GET", f"/conversations/{conversation}"),
        ("DELETE", f"/conversations/{conversation}"),
    ]  # fmt: skip
    for method, path in targets:
        response = bob.request(method, f"/api/v1{path}", json={} if method == "POST" else None)
        assert response.status_code == 404, (method, path)
    sent = bob.post(f"/api/v1/conversations/{conversation}/messages", json={"content": "oi, tudo bem?"})
    assert sent.status_code == 404
    assert get(bob, "/dashboard")["repositories"] == []


def test_delete_removes_everything(client, upload):
    repository = upload(client, "clean")
    before = set(get_settings().uploads_dir.glob("*.zip"))
    assert client.delete(f"/api/v1/repositories/{repository['id']}").status_code == 204
    assert client.get(f"/api/v1/analyses/{repository['latest']['id']}").status_code == 404
    assert len(set(get_settings().uploads_dir.glob("*.zip"))) == len(before) - 1
    with SessionLocal() as db:
        assert db.query(CodeChunk).count() == 0


def test_dashboard_summarizes_real_data(client, upload):
    upload(client, "clean")
    upload(client, "security")
    data = get(client, "/dashboard")
    scores = [r["latest"]["score"] for r in data["repositories"]]
    assert data["average_score"] == pytest.approx(sum(scores) / 2, abs=0.1)
    assert data["critical_issues"]
    assert {i["repository_name"] for i in data["critical_issues"]} == {"security"}
    assert {a["kind"] for a in data["activities"]} == {"repository_added", "analysis_completed"}


def test_reports(client, upload):
    analysis = upload(client, "security")["latest"]
    data = json.loads(client.get(f"/api/v1/analyses/{analysis['id']}/report", params={"format": "json"}).content)
    assert len(data["deterministic_findings"]) == analysis["issue_count"]
    assert data["ai_recommendations"] is None
    assert data["analysis"]["quality"]["overall"] == analysis["score"]
    assert data["limitations"]
    pdf = client.get(f"/api/v1/analyses/{analysis['id']}/report")
    assert pdf.headers["content-type"] == "application/pdf"
    text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    for expected in ("Quality Score", "Composição da nota", "Achados da análise estática", "Limitações", "app.py"):
        assert expected in text


def test_invalid_uploads(client):
    url = "/api/v1/repositories/upload"
    assert client.post(url, files={"file": ("a.zip", b"nada", "application/zip")}).status_code == 400
    assert client.post(url).status_code == 422
    assert client.post("/api/v1/repositories", json={"source_type": "github", "url": "http://x"}).status_code == 400
    assert get(client, "/repositories") == []


def test_only_one_analysis_at_a_time(client, upload, monkeypatch):
    from app.api import repositories

    repository = upload(client, "clean")
    monkeypatch.setattr(repositories, "enqueue_analysis", lambda _id: None)
    url = f"/api/v1/repositories/{repository['id']}/analyses"
    assert client.post(url).status_code == 202
    assert client.post(url).status_code == 409
    state = get(client, f"/repositories/{repository['id']}")
    assert state["latest"]["status"] == "completed"
    assert state["current"]["status"] == "queued"


def test_health_and_meta(anonymous):
    assert anonymous.get("/api/health").json()["status"] == "ok"
    meta = get(anonymous, "/meta")
    assert sum(c["weight"] for c in meta["score_categories"]) == pytest.approx(1)
