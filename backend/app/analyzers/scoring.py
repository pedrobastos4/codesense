"""Quality Score: determinístico, com pesos públicos. A IA não participa.

Cada categoria produz uma densidade x >= 0 e a nota é 100 * exp(-k * x).
Categorias sem dados são excluídas e os pesos restantes, renormalizados.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict

from app.analyzers.types import (
    AnalysisResult,
    Category,
    CategoryScore,
    Confidence,
    DebtSource,
    Finding,
    QualityScore,
    Severity,
)

SEVERITY_WEIGHT = {
    Severity.CRITICAL: 20.0, Severity.HIGH: 8.0, Severity.MEDIUM: 3.0, Severity.LOW: 1.0, Severity.INFO: 0.2,
}  # fmt: skip
CONFIDENCE_WEIGHT = {Confidence.HIGH: 1.0, Confidence.MEDIUM: 0.6, Confidence.LOW: 0.3}
TEST_WEIGHT = 0.25

# chave: (rótulo, peso, k, categorias de achado, o que é medido)
CATEGORIES: dict[str, tuple[str, float, float, set[Category], str]] = {
    "complexity": ("Complexidade", 0.22, 1.25, {Category.COMPLEXITY},
                   "Achados de complexidade e aninhamento, ponderados, por função"),
    "duplication": ("Duplicação", 0.14, 6.0, {Category.DUPLICATION},
                    "Fração das linhas analisadas que pertence a blocos duplicados"),
    "static": ("Problemas estáticos", 0.18, 0.045, {Category.LINT, Category.BAD_PRACTICE},
               "Achados de lint e más práticas por mil linhas de código"),
    "maintainability": ("Manutenibilidade", 0.16, 0.05,
                        {Category.SIZE, Category.NAMING, Category.UNUSED, Category.ORGANIZATION},
                        "Achados de tamanho, nomenclatura, código sem uso e organização por mil linhas"),
    "architecture": ("Arquitetura", 0.12, 4.0, {Category.ARCHITECTURE},
                     "Fração dos módulos em ciclos, mais módulos com acoplamento excessivo"),
    "security": ("Segurança", 0.18, 0.02, {Category.SECURITY},
                 "Soma ponderada dos achados de segurança, sem diluir pelo tamanho do projeto"),
}  # fmt: skip
GRADES = [(90, "A"), (80, "B"), (65, "C"), (50, "D"), (0, "E")]
MIN_KLOC = 0.2  # evita que um projeto minúsculo tenha densidade explosiva


def penalty(finding: Finding) -> float:
    weight = SEVERITY_WEIGHT[finding.severity] * CONFIDENCE_WEIGHT[finding.confidence]
    return weight * (TEST_WEIGHT if finding.in_test else 1.0)


def grade(score: float) -> str:
    return next(letter for floor, letter in GRADES if score >= floor)


def _densities(result: AnalysisResult) -> dict[str, float | None]:
    groups: dict[str, float] = defaultdict(float)
    for finding in result.findings:
        for key, (_, _, _, categories, _) in CATEGORIES.items():
            if finding.category in categories:
                groups[key] += penalty(finding)
    analyzed = [f for f in result.files if f.analyzed]
    if not analyzed:
        return dict.fromkeys(CATEGORIES)
    sloc = sum(f.sloc for f in analyzed)
    lines = sum(f.loc for f in analyzed)
    kloc = max(sloc / 1000, MIN_KLOC)
    in_cycle = sum(1 for f in analyzed if f.in_cycle)
    coupled = sum(1 for f in analyzed if f.is_hub or f.fan_out > 20)
    return {
        "complexity": groups["complexity"] / len(result.functions) if result.functions else None,
        "duplication": sum(f.duplicated_lines for f in analyzed) / lines if lines else None,
        "static": groups["static"] / kloc,
        "maintainability": groups["maintainability"] / kloc,
        "architecture": (in_cycle + 0.5 * coupled) / len(analyzed) if len(analyzed) > 1 else None,
        "security": groups["security"],
    }


def compute_score(result: AnalysisResult) -> QualityScore:
    densities = _densities(result)
    active = sum(CATEGORIES[key][1] for key, value in densities.items() if value is not None)
    categories: list[CategoryScore] = []
    overall = 0.0
    for key, (label, weight, k, _, measure) in CATEGORIES.items():
        density = densities[key]
        score = None if density is None else round(100 * math.exp(-k * density), 1)
        effective = weight / active if active and score is not None else 0.0
        if score is not None:
            overall += score * effective
        categories.append(
            CategoryScore(
                key=key, label=label, weight=round(effective, 4), score=score, measure=measure,
                lost_points=round((100 - score) * effective, 1) if score is not None else 0.0,
            )
        )  # fmt: skip
    total = round(overall, 1) if active else None
    by_rule, by_file = _debt(result.findings)
    return QualityScore(
        overall=total, grade=grade(total) if total is not None else None, categories=categories,
        debt_by_rule=by_rule, debt_by_file=by_file,
    )  # fmt: skip


def _debt(findings: list[Finding]) -> tuple[list[DebtSource], list[DebtSource]]:
    """Participação de cada regra e arquivo na penalidade total."""
    rules: Counter[str] = Counter()
    files: Counter[str] = Counter()
    rule_count: Counter[str] = Counter()
    file_count: Counter[str] = Counter()
    labels: dict[str, str] = {}
    for finding in findings:
        value = penalty(finding)
        rules[finding.rule_id] += value  # type: ignore[assignment]
        files[finding.path] += value  # type: ignore[assignment]
        rule_count[finding.rule_id] += 1
        file_count[finding.path] += 1
        labels.setdefault(finding.rule_id, RULE_LABELS.get(finding.rule_id, finding.title))
    total = sum(rules.values()) or 1.0

    def top(kind: str, values: Counter[str], counts: Counter[str]) -> list[DebtSource]:
        return [
            DebtSource(
                kind=kind, key=key, label=labels.get(key, key) if kind == "rule" else key,
                count=counts[key], share=round(value / total, 4),
            )
            for key, value in values.most_common(10)
        ]  # fmt: skip

    return top("rule", rules, rule_count), top("file", files, file_count)


# Regras cujo título inclui dados da ocorrência precisam de um rótulo genérico.
RULE_LABELS = {
    "dependency/vulnerable": "Dependências com falha conhecida",
    "complexity/cyclomatic": "Complexidade ciclomática alta",
    "complexity/deep-nesting": "Aninhamento excessivo",
    "size/function-length": "Funções longas",
    "size/file-length": "Arquivos grandes",
    "size/too-many-parameters": "Excesso de parâmetros",
    "duplication/exact-block": "Blocos duplicados",
    "unused/unreferenced-definition": "Definições sem referência",
    "architecture/import-cycle": "Dependências circulares",
    "architecture/high-fan-out": "Módulos com muitas dependências",
    "secret/generic-secret": "Possíveis credenciais no código",
    "js/loose-equality": "Comparações frouxas",
    "js/class-naming": "Nomes de classe fora do padrão",
    "js/function-naming": "Nomes de função fora do padrão",
    "organization/crowded-directory": "Diretórios com arquivos demais",
}
