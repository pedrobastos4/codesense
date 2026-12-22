from __future__ import annotations

import json

import httpx
import pytest

from app.analyzers.engine import analyze
from app.analyzers.locks import read_pinned_packages
from app.core.config import get_settings
from app.services.vulnerabilities import add_vulnerabilities

NPM = "https://registry.npmjs.org/"
ADVISORIES = {
    "GHSA-1": {
        "id": "GHSA-1", "aliases": ["CVE-1"], "summary": "Poluição de protótipo",
        "database_specific": {"severity": "HIGH"},
        "affected": [{"package": {"name": "lodash"}, "ranges": [
            {"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "4.17.21"}]}]}],
    },
    "CVE-1": {"id": "CVE-1", "aliases": ["GHSA-1"], "summary": "Repetido"},
}  # fmt: skip


@pytest.fixture
def project(tmp_path):
    lock = {
        "packages": {
            "": {"name": "app"},
            "node_modules/lodash": {"version": "4.17.15", "resolved": NPM + "lodash.tgz"},
            "node_modules/@empresa/interno": {"version": "1.0.0", "resolved": "https://npm.empresa.example/i.tgz"},
            "node_modules/a/node_modules/ms": {"version": "2.0.0", "resolved": NPM + "ms.tgz", "dev": True},
        }
    }
    (tmp_path / "package-lock.json").write_text(json.dumps(lock, indent=2))
    (tmp_path / "requirements.txt").write_text("flask==2.0.1  # web\nrequests>=2\nuvicorn[standard]==0.30.0\n")
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "httpx"\nversion = "0.27.0"\nsource = { registry = "https://pypi.org/simple" }\n\n'
        '[[package]]\nname = "segredo"\nversion = "1.0"\nsource = { registry = "https://pypi.empresa.example/" }\n'
    )
    (tmp_path / "app.py").write_text("def main():\n    return 1\n")
    return tmp_path


def test_only_exact_versions_from_public_registries_are_read(project):
    paths = {p.name for p in project.iterdir()}
    found = {p.name: p for p in read_pinned_packages(project, paths)}
    assert set(found) == {"lodash", "ms", "flask", "uvicorn", "httpx"}
    assert found["ms"].dev
    assert found["httpx"].line == 2
    line = (project / "package-lock.json").read_text().splitlines()[found["lodash"].line - 1]
    assert "lodash" in line


def test_private_index_and_broken_locks_are_ignored(tmp_path):
    (tmp_path / "requirements.txt").write_text("--extra-index-url https://pypi.empresa.example\ninterno==1.0\n")
    (tmp_path / "package-lock.json").write_text("{quebrado")
    (tmp_path / "poetry.lock").write_text("tambem [[ quebrado")
    assert read_pinned_packages(tmp_path, {"requirements.txt", "package-lock.json", "poetry.lock"}) == []


def test_nothing_is_sent_unless_enabled(project):
    def refuse(_request):
        raise AssertionError("não deveria acessar a rede")

    result = analyze(project)
    add_vulnerabilities(result, httpx.MockTransport(refuse))
    assert result.tools[-1].status == "skipped"


def test_known_flaws_become_findings_and_affect_the_score(project, monkeypatch):
    monkeypatch.setattr(get_settings(), "vulnerability_check", True)
    sent = []

    def answer(request):
        if request.url.path.endswith("querybatch"):
            queries = json.loads(request.content)["queries"]
            sent.extend(queries)
            found = {"vulns": [{"id": "CVE-1"}, {"id": "GHSA-1"}]}
            return httpx.Response(
                200, json={"results": [found if q["package"]["name"] == "lodash" else {} for q in queries]}
            )
        return httpx.Response(200, json=ADVISORIES[request.url.path.rsplit("/", 1)[-1]])

    result = analyze(project)
    before = result.score.overall
    add_vulnerabilities(result, httpx.MockTransport(answer))
    [finding] = [f for f in result.findings if f.tool == "osv"]
    assert finding.severity == "high"
    assert "GHSA-1" in finding.message and "Repetido" not in finding.message
    assert "4.17.21" in finding.recommendation
    assert result.score.overall < before
    assert result.metrics["severity"]["high"] >= 1
    assert all(set(q) == {"package", "version"} for q in sent)
    assert "@empresa/interno" not in json.dumps(sent)


def test_service_failure_does_not_break_the_analysis(project, monkeypatch):
    monkeypatch.setattr(get_settings(), "vulnerability_check", True)
    result = analyze(project)
    before = result.score.overall
    add_vulnerabilities(result, httpx.MockTransport(lambda _r: httpx.Response(503)))
    assert result.tools[-1].status == "failed"
    assert result.score.overall == before
    assert any("não foram verificadas" in note for note in result.limitations)
