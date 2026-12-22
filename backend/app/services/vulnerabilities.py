"""Consulta opcional ao OSV.dev. Envia só nome e versão de pacotes públicos, nunca código."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import httpx
import structlog

from app.analyzers.scoring import compute_score
from app.analyzers.types import AnalysisResult, Category, Confidence, Finding, PinnedPackage, Severity, ToolRun
from app.core.config import get_settings

log = structlog.get_logger()
API = "https://api.osv.dev/v1/"
BATCH = 500
MAX_PACKAGES = 5000
MAX_ADVISORIES = 300
SEVERITY = {"CRITICAL": Severity.CRITICAL, "HIGH": Severity.HIGH, "MODERATE": Severity.MEDIUM, "LOW": Severity.LOW}
ORDER = list(Severity)


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version.split("+")[0].split("-")[0])[:4])


def _fixed_version(advisory: dict, package: PinnedPackage) -> str | None:
    """A menor versão corrigida acima da instalada."""
    fixes = {
        event["fixed"]
        for affected in advisory.get("affected", [])
        if affected.get("package", {}).get("name", "").lower() == package.name.lower()
        for item in affected.get("ranges", [])
        if item.get("type") != "GIT"
        for event in item.get("events", [])
        if "fixed" in event
    }
    later = [fix for fix in fixes if _numbers(fix) > _numbers(package.version)]
    return min(later, key=_numbers) if later else None


def _severity(advisory: dict) -> Severity | None:
    return SEVERITY.get(str((advisory.get("database_specific") or {}).get("severity", "")).upper())


def _unique(advisories: list[dict]) -> list[dict]:
    """O mesmo problema costuma ter registro no GitHub e no PyPI. Fica o que informa a severidade."""
    kept: list[dict] = []
    seen: set[str] = set()
    for advisory in sorted(advisories, key=lambda a: (_severity(a) is None, a["id"])):
        names = {advisory["id"], *advisory.get("aliases", [])}
        if not advisory.get("withdrawn") and not names & seen:
            kept.append(advisory)
        seen |= names
    return kept


def _finding(package: PinnedPackage, advisories: list[dict]) -> Finding:
    severity = min((_severity(a) or Severity.MEDIUM for a in advisories), key=ORDER.index)
    listed = "; ".join(f"{a['id']}: {str(a.get('summary') or 'sem resumo')[:160]}" for a in advisories[:5])
    more = f" E mais {len(advisories) - 5}." if len(advisories) > 5 else ""
    fixes = [_fixed_version(a, package) for a in advisories]
    known = [fix for fix in fixes if fix]
    if known and len(known) == len(fixes):
        advice = f"Atualize {package.name} para {max(known, key=_numbers)} ou superior."
    elif known:
        advice = (
            f"Atualize {package.name} para {max(known, key=_numbers)} ou superior; parte dos avisos segue sem correção."
        )
    else:
        advice = "Ainda não há versão corrigida registrada. Avalie se o trecho afetado é usado ou troque o pacote."
    finding = Finding(
        tool="osv", rule_id="dependency/vulnerable", category=Category.SECURITY, severity=severity,
        # O pacote está instalado, mas o motor não sabe se o trecho vulnerável é alcançado.
        confidence=Confidence.LOW if package.dev else Confidence.MEDIUM,
        path=package.path, start_line=package.line, end_line=package.line, cwe="CWE-1395",
        title=f"Dependência com falha conhecida: {package.name} {package.version}",
        message=listed + more, recommendation=advice, evidence=f"{package.name} {package.version}",
    )  # fmt: skip
    finding.fingerprint = finding.compute_fingerprint()
    return finding


def find_vulnerabilities(packages: list[PinnedPackage], transport: httpx.BaseTransport | None = None) -> list[Finding]:
    matches: dict[int, list[str]] = {}
    with httpx.Client(base_url=API, timeout=20, transport=transport) as client:
        for start in range(0, len(packages), BATCH):
            batch = packages[start : start + BATCH]
            queries = [{"package": {"ecosystem": p.ecosystem, "name": p.name}, "version": p.version} for p in batch]
            response = client.post("querybatch", json={"queries": queries})
            response.raise_for_status()
            for offset, row in enumerate(response.json()["results"]):
                if ids := [v["id"] for v in (row or {}).get("vulns", [])]:
                    matches[start + offset] = ids

        def fetch(identifier: str) -> dict:
            answer = client.get(f"vulns/{identifier}")
            answer.raise_for_status()
            return answer.json()

        ids = sorted({i for found in matches.values() for i in found})
        # Acima do limite, o aviso ainda aparece, só que sem resumo e severidade.
        details: dict[str, dict] = defaultdict(dict)
        with ThreadPoolExecutor(8) as pool:
            details.update(zip(ids[:MAX_ADVISORIES], pool.map(fetch, ids[:MAX_ADVISORIES]), strict=True))
    findings = []
    for position, found in matches.items():
        if advisories := _unique([details[i] or {"id": i} for i in found]):
            findings.append(_finding(packages[position], advisories))
    return findings


def add_vulnerabilities(result: AnalysisResult, transport: httpx.BaseTransport | None = None) -> None:
    """Acrescenta ao resultado do motor, que não acessa a rede, e refaz a nota."""
    packages = result.pinned_packages
    if not packages:
        return
    if not get_settings().vulnerability_check:
        result.tools.append(ToolRun(name="OSV", status="skipped", detail="verificação desativada nesta instalação"))
        return
    if len(packages) > MAX_PACKAGES:
        result.limitations.append(f"Vulnerabilidades verificadas em {MAX_PACKAGES} de {len(packages)} pacotes.")
    try:
        findings = find_vulnerabilities(packages[:MAX_PACKAGES], transport)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        log.warning("osv_failed", reason=type(error).__name__)
        result.tools.append(ToolRun(name="OSV", status="failed", detail="o serviço não respondeu como esperado"))
        result.limitations.append("As dependências não foram verificadas contra falhas conhecidas nesta análise.")
        return
    result.tools.append(ToolRun(name="OSV", status="ok", findings=len(findings)))
    if not findings:
        return
    result.findings = sorted([*result.findings, *findings], key=lambda f: ORDER.index(f.severity))
    for name, values in (
        ("severity", [f.severity.value for f in findings]),
        ("categories", ["security"] * len(findings)),
    ):
        result.metrics[name] = dict(Counter(result.metrics.get(name, {})) + Counter(values))
    if result.findings_truncated:
        result.limitations.append(
            "As falhas em dependências não entraram na nota, porque a lista de achados foi cortada."
        )
    else:
        result.score = compute_score(result)
