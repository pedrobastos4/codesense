"""Revisão com IA sobre achados já comprovados pelo motor."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.prompts import REVIEW_SYSTEM, Fence, unknown_paths
from app.ai.providers import ChatTurn, LLMProvider, Usage
from app.models import AIRecommendation, Analysis, CodeChunk, Issue

MAX_ISSUES = 24
MAX_PER_RULE = 4
MAX_CONTEXT_LINES = 60


class ReviewItem(BaseModel):
    issue_ids: list[str] = Field(description="Identificadores dos achados, o principal primeiro")
    priority: int
    title: str
    explanation: str
    consequence: str
    recommendation: str
    example: str
    confidence: Literal["high", "medium", "low"]


class ReviewOutput(BaseModel):
    summary: str
    items: list[ReviewItem]


@dataclass(frozen=True)
class ReviewResult:
    summary: str
    recommendations: list[AIRecommendation]
    discarded: int
    usage: Usage


def select_issues(issues: list[Issue]) -> list[Issue]:
    """Os mais graves, sem deixar uma única regra ocupar a revisão inteira."""
    confidence = {"high": 0, "medium": 1, "low": 2}
    ranked = sorted(issues, key=lambda i: (i.in_test, i.severity_rank, confidence[i.confidence], i.path))
    per_rule: Counter[str] = Counter()
    chosen = []
    for issue in ranked:
        if issue.severity == "info" or per_rule[issue.rule_id] >= MAX_PER_RULE:
            continue
        per_rule[issue.rule_id] += 1
        chosen.append(issue)
        if len(chosen) == MAX_ISSUES:
            break
    return chosen


def _context(issue: Issue, chunks: list[CodeChunk]) -> str:
    """O bloco que contém o achado; na falta dele, a própria evidência."""
    line = issue.start_line
    if line is None:
        return issue.evidence
    around = [c for c in chunks if c.path == issue.path and c.start_line <= line <= c.end_line]
    if not around:
        return issue.evidence
    chunk = min(around, key=lambda c: c.end_line - c.start_line)
    lines = chunk.content.split("\n")
    first = max(0, min(line - chunk.start_line - 10, len(lines) - MAX_CONTEXT_LINES))
    window = lines[first : first + MAX_CONTEXT_LINES]
    return "\n".join(f"{chunk.start_line + first + i:>5} | {text}" for i, text in enumerate(window))


def _prompt(analysis: Analysis, labels: dict[str, Issue], chunks: list[CodeChunk], fence: Fence) -> str:
    counts = (analysis.metrics or {}).get("severity", {})
    parts = [
        f"Quality Score: {analysis.score}. Achados por severidade: {counts}. "
        f"Funções: {(analysis.metrics or {}).get('function_count')}. Linhas de código: {analysis.sloc}.",
        "Achados:",
    ]
    for label, issue in labels.items():
        body = (
            f"arquivo: {issue.path}\nlinhas: {issue.start_line}-{issue.end_line}\ntítulo: {issue.title}\n"
            f"detalhe: {issue.message}\n\n{_context(issue, chunks)}"
        )
        parts.append(
            f"[{label}] regra={issue.rule_id} categoria={issue.category} severidade={issue.severity} "
            f"confiança={issue.confidence}\n{fence.wrap(body)}"
        )
    return "\n\n".join(parts)


def generate_review(
    provider: LLMProvider, analysis: Analysis, issues: list[Issue], chunks: list[CodeChunk], known_paths: set[str]
) -> ReviewResult:
    labels = {f"A{number}": issue for number, issue in enumerate(issues, 1)}
    fence = Fence()
    output, usage = provider.generate(
        REVIEW_SYSTEM.format(rules=fence.rules),
        [ChatTurn("user", _prompt(analysis, labels, chunks, fence))],
        ReviewOutput,
    )
    recommendations: list[AIRecommendation] = []
    discarded = 0
    for item in sorted(output.items, key=lambda i: i.priority):
        cited = [labels[i.strip("[] ")] for i in item.issue_ids if i.strip("[] ") in labels]
        invented = unknown_paths(f"{item.title} {item.explanation} {item.consequence}", known_paths)
        if not cited or invented:
            discarded += 1
            continue
        recommendations.append(
            AIRecommendation(
                issue_id=cited[0].id, related_issue_ids=[i.id for i in cited[1:]],
                priority=len(recommendations) + 1, title=item.title, explanation=item.explanation,
                consequence=item.consequence, recommendation=item.recommendation, example=item.example,
                confidence=item.confidence,
            )
        )  # fmt: skip
    return ReviewResult(output.summary, recommendations, discarded, usage)
