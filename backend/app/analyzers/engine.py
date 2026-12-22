"""Orquestra os analisadores e consolida o resultado. Não acessa rede nem banco."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

from app.analyzers.architecture import analyze_architecture, architecture_findings, organization_findings
from app.analyzers.chunking import chunk_source
from app.analyzers.duplication import duplication_findings, find_clones
from app.analyzers.external import run_ruff, run_semgrep
from app.analyzers.functions import count_lines, extract_functions
from app.analyzers.javascript import javascript_findings
from app.analyzers.languages import DATA_LANGUAGES, detect_frameworks, is_config, parse_manifest
from app.analyzers.locks import read_pinned_packages
from app.analyzers.metrics import apply_radon, file_findings, function_findings
from app.analyzers.scoring import compute_score
from app.analyzers.secrets import redact, scan_secrets
from app.analyzers.source import Discovery, Limits, SourceFile, discover
from app.analyzers.types import (
    AnalysisResult,
    Confidence,
    FileInfo,
    Finding,
    FunctionInfo,
    Severity,
    ToolRun,
)
from app.analyzers.unused import unused_findings

Progress = Callable[[str, int], None]
MAX_FINDINGS = 5000
MAX_CHUNKS = 6000
SEVERITY_ORDER = list(Severity)


def analyze(
    root: Path, limits: Limits | None = None, tool_timeout: int = 300, progress: Progress = lambda *_: None
) -> AnalysisResult:
    result = AnalysisResult()
    progress("Mapeando arquivos", 10)
    found = discover(root, limits or Limits())
    sources = {source.path: source for source in found.files}
    result.file_count, result.dir_count, result.size_bytes = found.file_count, found.dir_count, found.size_bytes

    progress("Medindo funções e arquivos", 20)
    files, findings = _analyze_files(found.files, result)

    progress("Procurando duplicação", 40)
    deep = [s for s in found.files if s.deep]
    clones, interrupted = find_clones(deep)
    duplicated, rows = duplication_findings(clones)
    findings += duplicated
    for path, count in rows.items():
        files[path].duplicated_lines = count
    if interrupted:
        result.limitations.append("A busca por duplicação parou no limite de 3 milhões de tokens.")

    progress("Extraindo dependências", 50)
    architecture = analyze_architecture(found.files, found.all_paths)
    result.edges = [e for e in architecture.edges if e.source in files and e.target in files]
    architecture.edges = result.edges
    result.cycles = architecture.cycles
    findings += architecture_findings(architecture, files)
    findings += organization_findings(files, found.all_paths)
    findings += unused_findings(found.files)

    progress("Executando Ruff", 60)
    ruff, ruff_run = run_ruff(root, sources, tool_timeout)
    progress("Executando Semgrep", 70)
    semgrep, semgrep_run = run_semgrep(root, sources, tool_timeout)
    findings += ruff + semgrep

    progress("Consolidando resultados", 85)
    manifests = [d for s in found.files for d in parse_manifest(s.path, s.text)]
    imported = {name.lower().replace("_", "-"): count for name, count in architecture.external.items()}
    result.external_dependencies = [
        d | {"import_count": imported.get(d["name"], 0)} for d in {(m["ecosystem"], m["name"]): m for m in manifests}.values()
    ]  # fmt: skip
    result.pinned_packages = read_pinned_packages(root, found.all_paths)
    result.frameworks = detect_frameworks(manifests, found.all_paths)
    result.config_files = sorted(p for p in found.all_paths if is_config(p))
    result.files = sorted(files.values(), key=lambda f: f.path)
    result.languages = _languages(result.files)
    result.loc, result.sloc = sum(f.loc for f in result.files), sum(f.sloc for f in result.files)
    result.findings = _consolidate(findings)
    result.score = compute_score(result)  # antes do corte, para a nota considerar todos os achados
    if len(result.findings) > MAX_FINDINGS:
        result.limitations.append(
            f"Foram mantidos {MAX_FINDINGS} de {len(result.findings)} achados, os mais graves primeiro. "
            "A nota considera todos."
        )
        result.findings, result.findings_truncated = result.findings[:MAX_FINDINGS], True
    result.metrics = _metrics(result)
    result.tools = _tools(deep, ruff_run, semgrep_run)

    progress("Preparando índice de busca", 90)
    chunks = [chunk for source in found.files for chunk in chunk_source(source)]
    if len(chunks) > MAX_CHUNKS:
        result.limitations.append(f"O índice do chat cobre {MAX_CHUNKS} de {len(chunks)} blocos.")
    result.chunks = chunks[:MAX_CHUNKS]
    result.limitations += _limitations(found, result, architecture.unresolved_relative)
    return result


def _analyze_files(sources: list[SourceFile], result: AnalysisResult) -> tuple[dict[str, FileInfo], list[Finding]]:
    files: dict[str, FileInfo] = {}
    findings: list[Finding] = []
    for source in sources:
        loc, sloc, comments = count_lines(source)
        info = FileInfo(
            path=source.path, language=source.language, size_bytes=len(source.raw), loc=loc, sloc=sloc,
            comment_lines=comments, is_test=source.is_test, analyzed=source.deep,
        )  # fmt: skip
        files[source.path] = info
        findings += scan_secrets(source.path, source.lines, source.is_test)
        if not source.deep:
            continue
        functions: list[FunctionInfo] = extract_functions(source)
        if source.language == "Python":
            info.maintainability_index = apply_radon(source, functions)
        else:
            findings += javascript_findings(source)
        info.function_count = len(functions)
        if functions:
            info.max_complexity = max(f.complexity for f in functions)
            info.avg_complexity = round(sum(f.complexity for f in functions) / len(functions), 2)
        result.functions += functions
        findings += function_findings(source, functions) + file_findings(source, info)
    return files, findings


def _consolidate(findings: list[Finding]) -> list[Finding]:
    """Une o mesmo problema visto por ferramentas diferentes, mascara segredos e ordena."""
    confidence = list(Confidence)
    findings.sort(key=lambda f: (SEVERITY_ORDER.index(f.severity), confidence.index(f.confidence)))
    merged: dict[tuple, Finding] = {}
    for finding in findings:
        same = finding.cwe or finding.rule_id
        key = (finding.path, finding.start_line, same, "" if finding.cwe else finding.title)
        kept = merged.get(key)
        if kept is None:
            merged[key] = finding
        elif finding.rule_id != kept.rule_id and finding.rule_id not in kept.also_detected_by:
            kept.also_detected_by.append(finding.rule_id)
            if finding.tool == "semgrep" and kept.tool == "ruff":
                # As regras próprias explicam a falha e a correção em português; as do Ruff só apontam a página.
                kept.title, kept.message = finding.title, finding.message
                kept.recommendation = finding.recommendation or kept.recommendation
    unique = list(merged.values())
    unique.sort(key=lambda f: (SEVERITY_ORDER.index(f.severity), f.path, f.start_line or 0))
    seen: Counter[str] = Counter()
    for finding in unique:
        finding.evidence = redact(finding.evidence)
        base = finding.compute_fingerprint()
        seen[base] += 1
        finding.fingerprint = base if seen[base] == 1 else f"{base[:28]}-{seen[base]}"
    return unique


def _languages(files: list[FileInfo]) -> list[dict]:
    totals: dict[str, dict] = defaultdict(lambda: {"files": 0, "sloc": 0})
    for info in files:
        totals[info.language]["files"] += 1
        totals[info.language]["sloc"] += info.sloc
    code = sum(v["sloc"] for k, v in totals.items() if k not in DATA_LANGUAGES) or 1
    rows = [
        {"name": name, **values, "is_code": name not in DATA_LANGUAGES,
         "share": round(values["sloc"] / code, 4) if name not in DATA_LANGUAGES else 0}
        for name, values in totals.items()
    ]  # fmt: skip
    return sorted(rows, key=lambda row: (-row["share"], -row["sloc"]))


def _metrics(result: AnalysisResult) -> dict:
    analyzed = [f for f in result.files if f.analyzed]
    functions = result.functions
    lines = sum(f.loc for f in analyzed)
    duplicated = sum(f.duplicated_lines for f in analyzed)
    indexes = [f.maintainability_index for f in analyzed if f.maintainability_index is not None]
    buckets = [("1–5", 1, 5), ("6–10", 6, 10), ("11–15", 11, 15), ("16–25", 16, 25), ("26+", 26, 10**9)]
    return {
        "analyzed_files": len(analyzed),
        "test_files": sum(1 for f in analyzed if f.is_test),
        "function_count": len(functions),
        "avg_complexity": round(sum(f.complexity for f in functions) / len(functions), 2) if functions else None,
        "max_complexity": max((f.complexity for f in functions), default=None),
        "avg_function_length": round(sum(f.length for f in functions) / len(functions), 1) if functions else None,
        "complexity_distribution": [
            {"range": label, "count": sum(1 for f in functions if low <= f.complexity <= high)}
            for label, low, high in buckets
        ],
        "duplicated_lines": duplicated,
        "duplication_ratio": round(duplicated / lines, 4) if lines else None,
        "maintainability_index": round(sum(indexes) / len(indexes), 1) if indexes else None,
        "comment_ratio": round(sum(f.comment_lines for f in analyzed) / lines, 4) if lines else None,
        "dependency_count": len(result.edges),
        "cycle_count": len(result.cycles),
        "hub_count": sum(1 for f in analyzed if f.is_hub),
        "severity": dict(Counter(f.severity.value for f in result.findings)),
        "categories": dict(Counter(f.category.value for f in result.findings)),
    }  # fmt: skip


def _tools(deep: list[SourceFile], ruff: ToolRun, semgrep: ToolRun) -> list[ToolRun]:
    has_python = any(s.language == "Python" for s in deep)
    status = "ok" if deep else "skipped"
    return [
        ToolRun(name="Tree-sitter", version=version("tree-sitter"), status=status,
                detail="" if deep else "sem Python, JavaScript ou TypeScript"),
        ToolRun(name="Radon", version=version("radon"), status="ok" if has_python else "skipped",
                detail="" if has_python else "sem arquivos Python"),
        ruff, semgrep,
    ]  # fmt: skip


def _limitations(found: Discovery, result: AnalysisResult, unresolved: int) -> list[str]:
    notes: list[str] = []
    shallow = sorted(
        {row["name"] for row in result.languages if row["is_code"]} - {"Python", "JavaScript", "TypeScript"}
    )
    if shallow:
        notes.append(
            f"{', '.join(shallow)}: apenas contagem de linhas e busca por credenciais. Complexidade, duplicação "
            "e dependências cobrem Python, JavaScript e TypeScript."
        )
    for run in result.tools:
        if run.status in {"failed", "unavailable"}:
            notes.append(
                f"{run.name} não produziu resultados ({run.detail}). A nota não reflete o que ele encontraria."
            )
    if found.truncated:
        notes.append("O projeto excede os limites de tamanho e foi analisado parcialmente.")
    for count, text in (
        (found.skipped_large, "arquivos ignorados por exceder o tamanho máximo"),
        (found.skipped_symlinks, "links simbólicos ignorados por segurança"),
        (found.skipped_generated, "arquivos gerados ou minificados ignorados"),
    ):
        if count:
            notes.append(f"{count} {text}.")
    if unresolved:
        notes.append(f"{unresolved} imports relativos não correspondem a nenhum arquivo do repositório.")
    notes.append(
        "Análise estática não observa a execução: imports dinâmicos, injeção de dependência e reflexão não "
        "aparecem no grafo, e achados de segurança precisam de confirmação humana."
    )
    return notes
