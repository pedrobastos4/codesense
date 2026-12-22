"""Integração com Ruff e Semgrep. Nenhuma ferramenta executa o código analisado."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from app.analyzers.source import SourceFile
from app.analyzers.types import Category, Confidence, Finding, Severity, ToolRun

RULES_DIR = Path(__file__).parent / "rules"
RUFF_SELECT = "E7,E9,F,B,N8,S,PLE,PLW,ASYNC,BLE,C4,T10"
# S101 assert; S311 só importa em criptografia; S404/S603/S607 sinalizam qualquer uso de subprocess.
RUFF_IGNORE = "S101,S311,S404,S603,S607,B008,PLW2901,PLW0603"

NOQA = re.compile(r"#\s*(noqa|nosec)\b", re.IGNORECASE)
HIGH, MEDIUM, LOW = Severity.HIGH, Severity.MEDIUM, Severity.LOW
SECURITY_RULES: dict[str, tuple[Severity, Confidence, str]] = {
    "S102": (HIGH, Confidence.MEDIUM, "CWE-95"), "S307": (HIGH, Confidence.MEDIUM, "CWE-95"),
    "S301": (MEDIUM, Confidence.MEDIUM, "CWE-502"), "S302": (MEDIUM, Confidence.MEDIUM, "CWE-502"),
    "S324": (MEDIUM, Confidence.MEDIUM, "CWE-327"), "S501": (HIGH, Confidence.HIGH, "CWE-295"),
    "S506": (HIGH, Confidence.HIGH, "CWE-502"), "S602": (HIGH, Confidence.HIGH, "CWE-78"),
    "S605": (HIGH, Confidence.MEDIUM, "CWE-78"), "S608": (HIGH, Confidence.LOW, "CWE-89"),
    "S105": (MEDIUM, Confidence.LOW, "CWE-798"), "S106": (MEDIUM, Confidence.LOW, "CWE-798"),
    "S107": (MEDIUM, Confidence.LOW, "CWE-798"), "S104": (LOW, Confidence.MEDIUM, "CWE-605"),
    "S113": (LOW, Confidence.HIGH, "CWE-400"), "S201": (HIGH, Confidence.HIGH, "CWE-489"),
    "S701": (HIGH, Confidence.MEDIUM, "CWE-79"), "S202": (HIGH, Confidence.MEDIUM, "CWE-22"),
}  # fmt: skip
TITLES = {
    "F401": "Import não utilizado", "F841": "Variável local não utilizada", "F811": "Redefinição sem uso",
    "F821": "Nome não definido", "E722": "'except' sem tipo de exceção", "BLE001": "Captura genérica de Exception",
    "B006": "Argumento padrão mutável", "B904": "'raise' sem 'from' dentro de except",
    "E711": "Comparação com None usando ==", "E712": "Comparação com True/False usando ==",
    "E701": "Várias instruções na mesma linha", "E731": "lambda atribuída a um nome", "E741": "Nome ambíguo",
    "S110": "Exceção silenciada com 'pass'", "S112": "Exceção silenciada com 'continue'",
    "S602": "subprocess com shell=True", "S605": "Processo iniciado com shell", "S608": "SQL montado com texto",
    "S307": "Uso de eval()", "S102": "Uso de exec()", "S301": "Desserialização com pickle",
    "S324": "Função de hash insegura", "S501": "Verificação de certificado TLS desativada",
    "S506": "yaml.load sem SafeLoader", "S105": "Possível senha fixa no código",
    "S106": "Possível senha fixa em argumento", "S107": "Possível senha fixa em valor padrão",
    "S113": "Requisição sem timeout", "S104": "Servidor aberto em todas as interfaces",
    "S201": "Flask com debug=True", "S701": "Jinja2 sem autoescape", "S202": "Extração de tar sem validação",
    "N801": "Nome de classe fora de CapWords", "N802": "Nome de função fora de snake_case",
    "N803": "Nome de argumento fora de snake_case", "N806": "Variável local fora de snake_case",
    "N804": "Primeiro argumento de método de classe deveria ser 'cls'", "N805": "Primeiro argumento deveria ser 'self'",
    "N812": "Import renomeado muda a convenção do nome", "N813": "Import renomeado muda a convenção do nome",
    "N814": "Import renomeado muda a convenção do nome", "N815": "Atributo de classe em camelCase",
    "N816": "Variável global em camelCase", "N817": "Classe importada como sigla", "N818": "Exceção sem o sufixo Error",
    "B007": "Variável de laço não utilizada", "B009": "getattr com nome constante", "B010": "setattr com nome constante",
    "B015": "Comparação sem efeito", "B017": "Teste aceita qualquer exceção", "B018": "Expressão sem efeito",
    "B019": "Cache em método retém a instância", "B020": "Laço sobrescreve o próprio iterável",
    "B023": "Função captura variável do laço", "B024": "Classe abstrata sem método abstrato",
    "B026": "Desempacotamento após argumento nomeado", "B027": "Método vazio em classe abstrata",
    "B028": "warnings.warn sem stacklevel", "B905": "zip() sem strict", "B011": "assert False some com python -O",
    "F403": "Import com asterisco", "F405": "Nome pode vir de import com asterisco", "F541": "f-string sem variáveis",
    "F601": "Chave repetida em dicionário", "F632": "'is' usado com literal", "F822": "Nome inexistente em __all__",
    "E702": "Várias instruções na mesma linha", "E703": "Ponto e vírgula desnecessário",
    "E713": "Use 'not in'", "E714": "Use 'is not'", "E721": "Comparação direta de tipos",
    "PLE0704": "'raise' vazio fora de um except", "PLE0604": "__all__ com item que não é texto",
    "PLW0127": "Variável atribuída a ela mesma", "PLW0602": "'global' sem atribuição", "PLW1508": "Padrão de getenv não é texto",
    "PLW1510": "subprocess.run sem check", "PLW0120": "'else' de laço sem break", "PLW0406": "Módulo importa a si mesmo",
    "PLW0642": "self ou cls reatribuído", "PLW0129": "assert que nunca falha", "PLW0131": "Expressão nomeada sem contexto",
    "ASYNC210": "Requisição HTTP bloqueante em função async", "ASYNC230": "Arquivo aberto de forma bloqueante em função async",
    "ASYNC251": "time.sleep em função async", "T100": "Depurador esquecido no código",
    "C400": "Gerador desnecessário", "C401": "Gerador desnecessário", "C402": "Gerador desnecessário",
    "C403": "Lista intermediária desnecessária", "C404": "Lista intermediária desnecessária",
    "C405": "Literal intermediário desnecessário", "C408": "Chamada no lugar de literal", "C416": "Compreensão desnecessária",
    "C414": "Conversão desnecessária", "C417": "map() com lambda", "C419": "Compreensão impede parada antecipada",
}  # fmt: skip


def tool_path(name: str) -> str | None:
    """Prefere o executável instalado junto do interpretador em uso."""
    return shutil.which(name, path=str(Path(sys.executable).parent)) or shutil.which(name)


def clean_environment() -> dict[str, str]:
    """Ambiente mínimo: as credenciais do CodeSense não chegam às ferramentas."""
    keep = {
        "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE",
        "APPDATA", "LOCALAPPDATA", "PATHEXT", "COMSPEC", "LANG", "LC_ALL", "NUMBER_OF_PROCESSORS",
    }  # fmt: skip
    env = {key: value for key, value in os.environ.items() if key.upper() in keep}
    scripts = str(Path(sys.executable).parent)
    return env | {
        "PATH": scripts + os.pathsep + env.get("PATH", ""),
        "PYTHONUTF8": "1", "SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0",
    }  # fmt: skip


def _version(executable: str) -> str:
    try:
        done = subprocess.run(
            [executable, "--version"], capture_output=True, text=True, timeout=60, env=clean_environment()
        )
        found = re.search(r"\d+\.\d+[\w.]*", done.stdout)
        return found.group(0) if found else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _ruff_category(code: str) -> tuple[Category, Severity, Confidence, str | None]:
    if code in SECURITY_RULES:
        severity, confidence, cwe = SECURITY_RULES[code]
        return Category.SECURITY, severity, confidence, cwe
    if code in {"S110", "S112", "E722"} or code.startswith("BLE"):
        return Category.BAD_PRACTICE, MEDIUM if code == "E722" else LOW, Confidence.HIGH, None
    if code.startswith("S"):
        return Category.SECURITY, LOW, Confidence.LOW, None
    if code.startswith("N"):
        return Category.NAMING, LOW, Confidence.HIGH, None
    if code in {"F401", "F811", "F841"}:
        return Category.UNUSED, LOW, Confidence.HIGH, None
    if code == "PLE0704":  # válido quando a função só é chamada de dentro de um except, o que o Ruff não vê
        return Category.LINT, MEDIUM, Confidence.LOW, None
    if code in {"F821", "F823"} or code.startswith("PLE"):
        return Category.LINT, HIGH, Confidence.MEDIUM, None
    if code.startswith(("B", "ASYNC")):
        return Category.BAD_PRACTICE, MEDIUM if code in {"B006", "B023"} else LOW, Confidence.HIGH, None
    return Category.LINT, LOW, Confidence.HIGH, None


def run_ruff(root: Path, sources: dict[str, SourceFile], timeout: int) -> tuple[list[Finding], ToolRun]:
    executable = tool_path("ruff")
    if executable is None:
        return [], ToolRun(name="Ruff", status="unavailable", detail="executável não encontrado")
    if not any(s.language == "Python" for s in sources.values()):
        return [], ToolRun(name="Ruff", status="skipped", detail="sem arquivos Python")
    version = _version(executable)
    command = [
        executable, "check", "--isolated", "--no-cache", "--no-fix", "--exit-zero", "--quiet",
        "--ignore-noqa", "--output-format", "json", "--select", RUFF_SELECT, "--ignore", RUFF_IGNORE, ".",
    ]  # fmt: skip
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, timeout=timeout, env=clean_environment())
        rows = json.loads(done.stdout or b"[]")
    except subprocess.TimeoutExpired:
        return [], ToolRun(name="Ruff", version=version, status="failed", detail="tempo esgotado")
    except (OSError, ValueError) as error:
        return [], ToolRun(name="Ruff", version=version, status="failed", detail=str(error)[:200])
    findings: list[Finding] = []
    for row in rows:
        path = _relative(root, row.get("filename", ""))
        source = sources.get(path)
        if source is None:
            continue
        code = row.get("code") or "invalid-syntax"
        start, end = row["location"]["row"], row["end_location"]["row"]
        if code == "invalid-syntax":
            category, severity, confidence, cwe = Category.LINT, HIGH, Confidence.HIGH, None
        else:
            category, severity, confidence, cwe = _ruff_category(code)
        # `noqa` não esconde o achado, mas indica uma exceção deliberada: ele aparece com confiança baixa.
        if NOQA.search(source.snippet(end, end, 1)):
            confidence = Confidence.LOW
        fix = (row.get("fix") or {}).get("message") or ""
        findings.append(
            Finding(
                tool="ruff", rule_id=f"ruff/{code}", category=category, severity=severity,
                confidence=confidence, path=path, start_line=start, end_line=max(start, end),
                title=TITLES.get(code) or ("Erro de sintaxe" if code == "invalid-syntax" else f"Regra {code} do Ruff"),
                message=row.get("message", ""), cwe=cwe, in_test=source.is_test,
                recommendation=f"Correção sugerida pelo Ruff: {fix}" if fix else f"Consulte {row.get('url')}"
                if row.get("url") else "", evidence=source.snippet(start, end, 6),
            )
        )  # fmt: skip
    # Uma quebra de sintaxe gera erros em cascata; o primeiro por arquivo basta.
    seen: set[str] = set()
    unique = []
    for finding in findings:
        if finding.rule_id == "ruff/invalid-syntax":
            if finding.path in seen:
                continue
            seen.add(finding.path)
        unique.append(finding)
    return unique, ToolRun(name="Ruff", version=version, status="ok", findings=len(unique))


def _relative(root: Path, value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        try:
            path = path.resolve().relative_to(root.resolve())
        except ValueError:
            return ""
    return path.as_posix().removeprefix("./")


def run_semgrep(root: Path, sources: dict[str, SourceFile], timeout: int) -> tuple[list[Finding], ToolRun]:
    executable = tool_path("semgrep")
    if executable is None:
        return [], ToolRun(name="Semgrep", status="unavailable", detail="executável não encontrado")
    if not any(s.deep for s in sources.values()):
        return [], ToolRun(name="Semgrep", status="skipped", detail="sem Python, JavaScript ou TypeScript")
    version = _version(executable)
    command = [
        executable, "scan", "--config", str(RULES_DIR), "--json", "--quiet", "--metrics=off",
        "--disable-version-check", "--disable-nosem", "--no-git-ignore", "--timeout", "10",
        "--max-target-bytes", "1000000", "--jobs", "2", ".",
    ]  # fmt: skip
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, timeout=timeout, env=clean_environment())
        data = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        return [], ToolRun(name="Semgrep", version=version, status="failed", detail="tempo esgotado")
    except (OSError, ValueError):
        return [], ToolRun(name="Semgrep", version=version, status="failed", detail="saída não interpretável")
    findings: list[Finding] = []
    for row in data.get("results", []):
        path = _relative(root, row["path"])
        source = sources.get(path)
        if source is None:
            continue
        extra = row["extra"]
        meta = extra.get("metadata", {})
        start, end = row["start"]["line"], row["end"]["line"]
        findings.append(
            Finding(
                tool="semgrep", rule_id=f"semgrep/{row['check_id'].split('.')[-1]}", category=Category.SECURITY,
                severity=Severity(meta["severity"]), confidence=Confidence(meta["confidence"]), path=path,
                start_line=start, end_line=end, title=meta["title"], message=extra["message"].strip(),
                recommendation=meta["fix"], cwe=meta["cwe"], in_test=source.is_test,
                evidence=source.snippet(start, end, 8),
            )
        )  # fmt: skip
    detail = f"{len(data['errors'])} avisos de parsing" if data.get("errors") else ""
    return findings, ToolRun(name="Semgrep", version=version, status="ok", detail=detail, findings=len(findings))
