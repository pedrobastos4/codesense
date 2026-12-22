"""Detecção e mascaramento de credenciais.

O mascaramento roda sobre tudo que sai do motor (evidências e blocos do RAG),
para que um segredo versionado não seja persistido nem enviado a um provedor de IA.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from app.analyzers.types import Category, Confidence, Finding, Severity

PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("aws-access-key", "Chave de acesso AWS", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", "Token do GitHub",
     re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})\b")),
    ("slack-token", "Token do Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{20,}\b")),
    ("google-api-key", "Chave de API Google", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("llm-api-key", "Chave de provedor de IA", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{24,}\b")),
    ("stripe-key", "Chave secreta Stripe", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}\b")),
    ("private-key", "Chave privada", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
]  # fmt: skip
PRIVATE_KEY_BLOCK = re.compile(
    r"(-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----)[\s\S]*?(?:(-----END (?:[A-Z]+ )*PRIVATE KEY-----)|\Z)"
)
DOCUMENTATION = re.compile(r"(?i)(^|/)(docs?|examples?|samples?)/|\.(md|mdx|rst|adoc|txt)$")
GENERIC = re.compile(
    r"""(?i)\b([\w-]*(?:api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token)[\w-]*)"""
    r"""["']?\s*[:=]\s*(["'])([^"'\s]{12,200})\2"""
)
PLACEHOLDER = re.compile(
    r"(?i)example|changeme|change-me|placeholder|your[_-]|xxxx|dummy|fake|sample|\$\{|\{\{|<[^>]+>|process\.env|test"
)


def _entropy(value: str) -> float:
    total = len(value)
    return -sum(n / total * math.log2(n / total) for n in Counter(value).values())


def _mask(value: str) -> str:
    return f"{value[:4]}…[mascarado]"


def _is_generic_secret(value: str) -> bool:
    return not PLACEHOLDER.search(value) and _entropy(value) >= 3.3 and bool(re.search(r"\d", value))


def redact(text: str) -> str:
    text = PRIVATE_KEY_BLOCK.sub(lambda m: f"{m[1]}\n[mascarado]\n{m[2] or ''}", text)
    for rule, _, pattern in PATTERNS:
        if rule != "private-key":
            text = pattern.sub(lambda m: _mask(m[0]), text)

    def generic(match: re.Match[str]) -> str:
        value = match[3]
        return match[0].replace(value, _mask(value)) if _is_generic_secret(value) else match[0]

    return GENERIC.sub(generic, text)


def scan_secrets(path: str, lines: list[str], in_test: bool) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(lines, 1):
        if len(line) > 2000:
            continue
        hit: tuple[str, str, Severity, Confidence] | None = None
        for rule, label, pattern in PATTERNS:
            if pattern.search(line):
                hit = (rule, label, Severity.CRITICAL, Confidence.HIGH)
                break
        if hit is None:
            match = GENERIC.search(line)
            if match and _is_generic_secret(match[3]):
                # Em documentação e exemplos o valor costuma ser ilustrativo: continua listado, mas pesa pouco.
                level = (Severity.LOW, Confidence.LOW) if DOCUMENTATION.search(path) else (
                    Severity.HIGH, Confidence.MEDIUM)  # fmt: skip
                hit = ("generic-secret", f"Possível credencial em '{match[1]}'", *level)
        if hit:
            rule, label, severity, confidence = hit
            findings.append(
                Finding(
                    tool="codesense", rule_id=f"secret/{rule}", category=Category.SECURITY,
                    severity=severity, confidence=confidence, path=path, start_line=number, end_line=number,
                    title=f"{label} no código-fonte",
                    message="Um valor com formato de credencial está versionado. Quem tem acesso ao repositório "
                    "(ou ao histórico) consegue lê-lo. O CodeSense não testa se a credencial está ativa.",
                    recommendation="Revogue e gere outra credencial, carregue-a por variável de ambiente ou cofre "
                    "de segredos e remova o valor do histórico do Git.",
                    evidence=redact(line.strip()), cwe="CWE-798", in_test=in_test,
                )
            )  # fmt: skip
    return findings
