"""Achados derivados de métricas: complexidade, tamanho, parâmetros e aninhamento."""

from __future__ import annotations

from radon.complexity import cc_visit
from radon.metrics import mi_visit

from app.analyzers.source import SourceFile
from app.analyzers.types import Category, FileInfo, Finding, FunctionInfo, Severity

# (limite exclusivo, severidade) — do mais grave para o mais brando.
Threshold = list[tuple[int, Severity]]
COMPLEXITY: Threshold = [(25, Severity.HIGH), (15, Severity.MEDIUM), (10, Severity.LOW)]
FUNCTION_LENGTH: Threshold = [(200, Severity.HIGH), (100, Severity.MEDIUM), (60, Severity.LOW)]
FILE_LENGTH: Threshold = [(2000, Severity.HIGH), (1000, Severity.MEDIUM), (500, Severity.LOW)]
PARAMETERS: Threshold = [(10, Severity.MEDIUM), (6, Severity.LOW)]
NESTING: Threshold = [(7, Severity.HIGH), (5, Severity.MEDIUM), (4, Severity.LOW)]


def classify(value: int, threshold: Threshold) -> tuple[int, Severity] | None:
    return next(((limit, severity) for limit, severity in threshold if value > limit), None)


def apply_radon(source: SourceFile, functions: list[FunctionInfo]) -> float | None:
    """Substitui a complexidade pelo valor do Radon e devolve o Maintainability Index.

    Radon exige AST válida; se falhar, permanecem os valores do Tree-sitter.
    """
    try:
        blocks = list(cc_visit(source.text))
        index = float(mi_visit(source.text, multi=True))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    by_line: dict[int, int] = {}
    while blocks:
        block = blocks.pop()
        blocks.extend(getattr(block, "methods", []))
        blocks.extend(getattr(block, "inner_classes", []))
        blocks.extend(getattr(block, "closures", []))
        if not hasattr(block, "methods"):
            by_line[block.lineno] = block.complexity
    for function in functions:
        function.complexity = by_line.get(function.start_line, function.complexity)
    return round(index, 1)


def function_findings(source: SourceFile, functions: list[FunctionInfo]) -> list[Finding]:
    findings: list[Finding] = []
    tool = "radon" if source.language == "Python" else "tree-sitter"

    def add(function: FunctionInfo, rule: str, category: Category, severity: Severity, title: str,
            message: str, recommendation: str, by: str = "tree-sitter") -> None:  # fmt: skip
        findings.append(
            Finding(
                tool=by, rule_id=rule, category=category, severity=severity, path=source.path,
                start_line=function.start_line, end_line=function.end_line, title=title, message=message,
                recommendation=recommendation, in_test=source.is_test,
                evidence=source.snippet(function.start_line, function.end_line),
            )
        )  # fmt: skip

    def is_body_of_another(inner: FunctionInfo) -> bool:
        """`a => b => {...}`: a interna é o corpo da externa, e contá-la de novo dobraria a penalidade."""
        return any(
            outer is not inner and outer.start_line <= inner.start_line and outer.end_line >= inner.end_line
            and inner.length >= outer.length * 0.9 and (outer.length > inner.length or not outer.anonymous)
            for outer in functions
        )  # fmt: skip

    for function in functions:
        if hit := classify(function.complexity, COMPLEXITY):
            add(function, "complexity/cyclomatic", Category.COMPLEXITY, hit[1],
                f"Complexidade ciclomática {function.complexity} em {function.name}",
                f"A função tem {function.complexity} caminhos independentes (limite: {hit[0]}). "
                "Cada caminho precisa de ao menos um teste.",
                "Extraia blocos condicionais para funções nomeadas, use retornos antecipados ou troque "
                "cadeias de if por uma tabela de despacho.", tool)  # fmt: skip
        # Callbacks anônimos em testes (describe/it) são contêineres, não unidades de lógica.
        hit = classify(function.length, FUNCTION_LENGTH)
        if hit and not (function.anonymous and (source.is_test or is_body_of_another(function))):
            add(function, "size/function-length", Category.SIZE, hit[1],
                f"Função longa: {function.name} ({function.length} linhas)",
                f"A função ocupa {function.length} linhas (limite: {hit[0]}).",
                "Separe as responsabilidades em funções menores com nomes que descrevam cada passo.")  # fmt: skip
        if hit := classify(function.parameters, PARAMETERS):
            add(function, "size/too-many-parameters", Category.SIZE, hit[1],
                f"{function.parameters} parâmetros em {function.name}",
                f"A função recebe {function.parameters} parâmetros (limite: {hit[0]}), o que facilita trocar "
                "argumentos por engano.",
                "Agrupe parâmetros relacionados em um objeto ou modelo.")  # fmt: skip
        if hit := classify(function.nesting, NESTING):
            add(function, "complexity/deep-nesting", Category.COMPLEXITY, hit[1],
                f"Aninhamento de {function.nesting} níveis em {function.name}",
                f"Há {function.nesting} blocos de controle aninhados (limite: {hit[0]}).",
                "Inverta condições com retornos antecipados ou extraia o bloco interno.")  # fmt: skip
    return findings


def file_findings(source: SourceFile, info: FileInfo) -> list[Finding]:
    hit = classify(info.sloc, FILE_LENGTH)
    if not hit:
        return []
    return [
        Finding(
            tool="tree-sitter", rule_id="size/file-length", category=Category.SIZE, severity=hit[1],
            path=source.path, start_line=1, end_line=info.loc,
            title=f"Arquivo grande ({info.sloc} linhas de código)",
            message=f"O arquivo tem {info.sloc} linhas de código, sem comentários nem linhas em branco "
            f"(limite: {hit[0]}).",
            recommendation="Divida o arquivo por responsabilidade.", in_test=source.is_test,
        )
    ]  # fmt: skip
