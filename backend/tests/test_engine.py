"""O motor contra repositórios com problemas conhecidos."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from app.analyzers.engine import analyze
from app.analyzers.source import Limits, discover
from app.analyzers.types import Category, Severity
from tests.conftest import FIXTURES, semgrep_works


def rules(result, path=None):
    return {f.rule_id for f in result.findings if path is None or f.path == path}


def find(result, rule, path=None):
    return [f for f in result.findings if f.rule_id == rule and (path is None or f.path == path)]


def test_clean_project_has_no_findings_and_top_grade(analyses):
    result = analyses("clean")
    assert result.findings == []
    assert result.score.overall == 100
    assert result.score.grade == "A"


def test_exact_duplication_points_to_both_places(analyses):
    result = analyses("duplicated")
    [finding] = find(result, "duplication/exact-block")
    assert {finding.path, finding.message.split("aos de ")[1].split(":")[0]} == {
        "src/orders.ts", "src/invoices.ts",
    }  # fmt: skip
    assert result.metrics["duplication_ratio"] > 0.5
    assert all(f.duplicated_lines >= 13 for f in result.files if f.path.startswith("src/"))
    duplication = next(c for c in result.score.categories if c.key == "duplication")
    assert duplication.score < 10


def test_python_complexity_matches_radon(analyses):
    from radon.complexity import cc_visit

    result = analyses("complex")
    text = (Path(__file__).parent / "fixtures/complex/router.py").read_text(encoding="utf-8")
    [function] = [f for f in result.functions if f.name == "route"]
    assert function.complexity == cc_visit(text)[0].complexity
    assert function.parameters == 7
    assert function.nesting == 6
    assert {"complexity/cyclomatic", "complexity/deep-nesting", "size/too-many-parameters"} <= rules(
        result, "router.py"
    )


def test_javascript_complexity_counts_each_decision(analyses):
    [function] = [f for f in analyses("complex").functions if f.name == "nextState"]
    # 1 + 6 cases + 2 ternários + && + || + ??
    assert function.complexity == 12


def test_lint_findings_have_exact_locations(analyses):
    result = analyses("lint")
    assert find(result, "ruff/F401", "problems.py")[0].start_line == 1
    assert find(result, "ruff/B006", "problems.py")[0].start_line == 5
    assert {"ruff/N802", "ruff/E722", "ruff/F841", "unused/unreferenced-definition"} <= rules(result, "problems.py")
    assert {"js/no-var", "js/loose-equality", "js/empty-catch", "js/no-debugger", "js/function-naming"} <= rules(
        result, "legacy.js"
    )
    [unused] = find(result, "unused/unreferenced-definition", "problems.py")
    assert "'_never_called'" in unused.title


def test_syntax_error_does_not_stop_the_analysis(analyses):
    result = analyses("lint")
    assert len(find(result, "ruff/invalid-syntax", "broken.py")) == 1


def test_python_cycle_ignores_type_checking_imports(analyses):
    result = analyses("cycles")
    assert result.cycles == [["shop/cart.py", "shop/orders.py"]]
    assert next(e for e in result.edges if e.source == "shop/money.py").type_only
    [finding] = find(result, "architecture/import-cycle")
    assert "shop/cart.py:1  from shop.orders import create_order" in finding.evidence


def test_typescript_aliases_and_dynamic_imports_are_resolved(analyses):
    edges = {(e.source, e.target): e for e in analyses("cycles").edges}
    assert ("web/src/app.ts", "web/src/lib/helper.ts") in edges
    assert edges[("web/src/app.ts", "web/src/lib/index.ts")].type_only
    assert edges[("web/src/lib/helper.ts", "web/src/lib/index.ts")].deferred


def test_every_finding_and_edge_points_to_real_code(analyses):
    for name in ("duplicated", "complex", "lint", "cycles", "security"):
        result = analyses(name)
        sizes = {f.path: f.loc for f in result.files}
        for finding in result.findings:
            if finding.start_line is not None:
                assert finding.path in sizes
                assert 1 <= finding.start_line <= finding.end_line <= sizes[finding.path] + 1
        for edge in result.edges:
            assert edge.source in sizes
            assert edge.target in sizes
        assert len({f.fingerprint for f in result.findings}) == len(result.findings)


def test_security_problems_found_by_ruff(analyses):
    result = analyses("security")
    assert find(result, "ruff/S602") or any("ruff/S602" in f.also_detected_by for f in result.findings)
    assert "CWE-502" in {f.cwe for f in result.findings}


@pytest.mark.skipif(not semgrep_works(), reason="Semgrep não executa neste sistema")
def test_security_problems_found_by_semgrep(analyses):
    result = analyses("security")
    found = {f.rule_id for f in result.findings} | {r for f in result.findings for r in f.also_detected_by}
    assert {
        "semgrep/py-sql-injection", "semgrep/py-subprocess-shell", "semgrep/py-jwt-no-verify",
        "semgrep/py-unsafe-yaml", "semgrep/js-inner-html", "semgrep/js-command-injection", "semgrep/js-eval",
    } <= found  # fmt: skip
    assert next(t for t in result.tools if t.name == "Semgrep").status == "ok"
    # Os equivalentes seguros não são reportados.
    security = [f for f in result.findings if f.category == Category.SECURITY]
    assert not [f for f in security if f.path == "app.py" and f.start_line >= 24]
    assert not [f for f in security if f.path == "page.js" and f.start_line in {5, 10}]


def test_same_problem_from_two_tools_is_reported_once(analyses):
    shell = [f for f in analyses("security").findings if f.path == "app.py" and f.cwe == "CWE-78"]
    assert len(shell) == 1


def test_failed_tool_becomes_a_limitation(tmp_path, monkeypatch):
    from app.analyzers import external

    monkeypatch.setattr(external, "tool_path", lambda name: None)
    (tmp_path / "a.py").write_text("x = 1\n")
    result = analyze(tmp_path)
    assert {t.name for t in result.tools if t.status == "unavailable"} == {"Ruff", "Semgrep"}
    assert any("Semgrep não produziu resultados" in note for note in result.limitations)


def test_secrets_are_reported_but_never_stored(tmp_path):
    aws = "AKIA" + "Q3EGRPX7LMZ2TBVN"
    generic = "p9Xk2vLq8Rt4Wz7Yb1Nc"
    (tmp_path / "settings.py").write_text(
        f'AWS = "{aws}"\ndb_password = "{generic}"\nplaceholder_password = "changeme-changeme1"\n'
    )
    result = analyze(tmp_path)
    assert {f.rule_id for f in result.findings if f.rule_id.startswith("secret/")} == {
        "secret/aws-access-key", "secret/generic-secret",
    }  # fmt: skip
    dump = result.model_dump_json()
    assert aws not in dump
    assert generic not in dump


def test_empty_project_has_no_invented_score(tmp_path):
    result = analyze(tmp_path)
    assert result.score.overall is None
    assert result.metrics["avg_complexity"] is None


def test_unsupported_language_is_declared(tmp_path):
    (tmp_path / "main.go").write_text("package main\nfunc main() {}\n")
    result = analyze(tmp_path)
    assert result.score.overall is None
    assert any(note.startswith("Go:") for note in result.limitations)


def test_symlinks_are_not_followed(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("password = 1\n")
    project = tmp_path / "project"
    project.mkdir()
    try:
        os.symlink(outside, project / "link", target_is_directory=True)
        os.symlink(outside / "secret.py", project / "file.py")
    except OSError:
        pytest.skip("criação de symlink exige privilégio neste sistema")
    found = discover(project, Limits())
    assert found.files == []
    assert found.skipped_symlinks == 2


def test_limits_are_enforced(tmp_path):
    for i in range(5):
        (tmp_path / f"f{i}.py").write_text("x = 1\n")
    (tmp_path / "big.py").write_text("#" * 2000)
    found = discover(tmp_path, Limits(max_file_bytes=1000))
    assert found.skipped_large == 1
    assert discover(tmp_path, Limits(max_files=3)).truncated


def test_deeply_nested_code_does_not_crash(tmp_path):
    (tmp_path / "deep.py").write_text("x = " + "(" * 3000 + "1" + ")" * 3000 + "\n")
    (tmp_path / "deep.js").write_text("a(" * 3000 + "1" + ")" * 3000 + "\n")
    assert analyze(tmp_path).file_count == 2


def test_score_falls_when_problems_are_added(tmp_path):
    (tmp_path / "a.py").write_text("def ok():\n    return 1\n\n\nok()\n")
    before = analyze(tmp_path).score.overall
    (tmp_path / "b.py").write_text((Path(__file__).parent / "fixtures/lint/problems.py").read_text())
    assert analyze(tmp_path).score.overall < before


def test_severity_order_puts_worst_first(analyses):
    order = list(Severity)
    ranks = [order.index(f.severity) for f in analyses("security").findings]
    assert ranks == sorted(ranks)


def test_chunks_follow_function_boundaries(analyses):
    chunks = [c for c in analyses("security").chunks if c.path == "app.py"]
    ping = next(c for c in chunks if c.symbol == "ping")
    assert ping.content.startswith("def ping")
    assert (ping.start_line, ping.kind) == (12, "function")


def test_comment_stays_with_the_function_it_describes(tmp_path):
    (tmp_path / "a.py").write_text(
        "import os\n\n# solto\n\n# explica f\n# em duas linhas\ndef f():\n    return os\n\n# fim\n"
    )
    chunks = [(c.symbol, c.start_line, c.end_line) for c in analyze(tmp_path).chunks]
    assert chunks == [("", 1, 3), ("f", 5, 8), ("", 10, 10)]


def test_example_credentials_in_documentation_weigh_less(tmp_path):
    line = 'SECRET_KEY = "192b9bdd22ab9ed4d12e236c78af"\n'
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "config.rst").write_text(line)
    (tmp_path / "settings.py").write_text(line)
    severity = {f.path: f.severity for f in analyze(tmp_path).findings if f.rule_id == "secret/generic-secret"}
    assert severity == {"docs/config.rst": Severity.LOW, "settings.py": Severity.HIGH}


def test_curried_function_is_reported_once_and_callbacks_are_named(tmp_path):
    body = "".join(f"  console.log(a, b, {i})\n" for i in range(90))
    (tmp_path / "a.js").write_text(
        f"export const outer = (a) => (b) => {{\n{body}}}\nstore.subscribe((a, b) => {{\n{body}}})\n"
    )
    titles = [f.title for f in analyze(tmp_path).findings if f.rule_id == "size/function-length"]
    assert titles == ["Função longa: outer (92 linhas)", "Função longa: callback de subscribe (92 linhas)"]


def test_noqa_lowers_confidence_without_hiding_the_finding(analyses):
    [finding] = find(analyses("lint"), "ruff/BLE001", "acknowledged.py")
    assert finding.confidence == "low"
    assert finding.title == "Captura genérica de Exception"


def test_merged_finding_keeps_the_explanation_of_our_rule():
    from app.analyzers.engine import _consolidate
    from app.analyzers.types import Category, Finding, Severity

    def finding(tool: str, title: str, recommendation: str) -> Finding:
        return Finding(
            tool=tool, rule_id=f"{tool}/x", category=Category.SECURITY, severity=Severity.HIGH, path="a.py",
            start_line=3, end_line=3, title=title, message=title, recommendation=recommendation, cwe="CWE-95",
        )  # fmt: skip

    ours = finding("semgrep", "Execução dinâmica de código", "Use ast.literal_eval.")
    for order in ([ours, finding("ruff", "Uso", "Consulte")], [finding("ruff", "Uso", "Consulte"), ours]):
        [merged] = _consolidate([f.model_copy(deep=True) for f in order])
        assert (merged.title, merged.recommendation) == ("Execução dinâmica de código", "Use ast.literal_eval.")
        assert len(merged.also_detected_by) == 1


def test_score_counts_findings_beyond_the_stored_limit(tmp_path, monkeypatch):
    from app.analyzers import engine

    shutil.copytree(FIXTURES / "complex", tmp_path / "p")
    complete = engine.analyze(tmp_path / "p")
    monkeypatch.setattr(engine, "MAX_FINDINGS", 1)
    limited = engine.analyze(tmp_path / "p")
    assert len(complete.findings) > 1
    assert len(limited.findings) == 1
    assert limited.score.overall == complete.score.overall
    assert any("A nota considera todos" in note for note in limited.limitations)
