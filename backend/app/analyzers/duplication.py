"""Detecção de código duplicado por sequências idênticas de tokens.

Comentários, espaços e imports são ignorados. Só são reportadas cópias exatas
de tokens (clones dos tipos 1); trechos parecidos com nomes trocados não são.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from app.analyzers.source import SourceFile
from app.analyzers.types import Category, Finding, Severity

MIN_TOKENS = 60
MIN_LINES = 6
SKIPPED = {
    "comment", "import_statement", "import_from_statement", "future_import_statement", "jsx_text",
}  # fmt: skip
MAX_TOKENS = 3_000_000


@dataclass(frozen=True)
class Clone:
    first: SourceFile
    first_start: int
    first_end: int
    second: SourceFile
    second_start: int
    second_end: int
    tokens: int


def _tokenize(source: SourceFile, vocabulary: dict[tuple[str, bytes], int]) -> list[tuple[int, int, int]]:
    tokens: list[tuple[int, int, int]] = []
    stack = [source.tree.root_node]
    while stack:
        node = stack.pop()
        if node.type in SKIPPED:
            continue
        if node.children:
            stack.extend(reversed(node.children))
        elif node.end_byte > node.start_byte and (node.text or b"").strip():
            key = (node.type, node.text or b"")
            token = vocabulary.setdefault(key, len(vocabulary))
            tokens.append((token, node.start_point[0] + 1, node.end_point[0] + 1))
    return tokens


def find_clones(sources: list[SourceFile]) -> tuple[list[Clone], bool]:
    """Devolve os clones e se a busca foi interrompida pelo limite de tokens."""
    vocabulary: dict[tuple[str, bytes], int] = {}
    streams: list[list[tuple[int, int, int]]] = []
    index: dict[tuple[str, int], tuple[int, int]] = {}
    clones: list[Clone] = []
    total = 0
    for number, source in enumerate(sources):
        family = "py" if source.language == "Python" else "js"
        stream = _tokenize(source, vocabulary)
        streams.append(stream)
        total += len(stream)
        if total > MAX_TOKENS:
            return clones, True
        ids = [token for token, _, _ in stream]
        hashes = _rolling_hashes(ids)
        position = 0
        while position < len(hashes):
            key = (family, hashes[position])
            origin = index.get(key)
            if origin is None:
                index[key] = (number, position)
                position += 1
                continue
            other, start = origin
            reference = streams[other]
            length = 0
            limit = min(len(ids) - position, len(reference) - start)
            if other == number:
                limit = min(limit, position - start)
            while length < limit and reference[start + length][0] == ids[position + length]:
                length += 1
            if length < MIN_TOKENS:
                position += 1
                continue
            clone = Clone(
                sources[other], reference[start][1], reference[start + length - 1][2],
                source, stream[position][1], stream[position + length - 1][2], length,
            )  # fmt: skip
            if min(clone.first_end - clone.first_start, clone.second_end - clone.second_start) + 1 >= MIN_LINES:
                clones.append(clone)
            position += length
    return clones, False


def _rolling_hashes(ids: list[int]) -> list[int]:
    if len(ids) < MIN_TOKENS:
        return []
    base, modulus = 1_000_003, (1 << 61) - 1
    power = pow(base, MIN_TOKENS - 1, modulus)
    value = 0
    for token in ids[:MIN_TOKENS]:
        value = (value * base + token + 1) % modulus
    hashes = [value]
    for i in range(MIN_TOKENS, len(ids)):
        value = ((value - (ids[i - MIN_TOKENS] + 1) * power) * base + ids[i] + 1) % modulus
        hashes.append(value)
    return hashes


def duplication_findings(clones: list[Clone]) -> tuple[list[Finding], dict[str, int]]:
    findings: list[Finding] = []
    rows: dict[str, set[int]] = defaultdict(set)
    for clone in clones:
        rows[clone.first.path].update(range(clone.first_start, clone.first_end + 1))
        rows[clone.second.path].update(range(clone.second_start, clone.second_end + 1))
        size = clone.second_end - clone.second_start + 1
        severity = Severity.HIGH if size > 80 else Severity.MEDIUM if size > 25 else Severity.LOW
        origin = f"{clone.first.path}:{clone.first_start}-{clone.first_end}"
        findings.append(
            Finding(
                tool="codesense", rule_id="duplication/exact-block", category=Category.DUPLICATION,
                severity=severity, path=clone.second.path, start_line=clone.second_start,
                end_line=clone.second_end, title=f"Bloco duplicado de {size} linhas",
                message=f"{clone.tokens} tokens idênticos aos de {origin}.",
                recommendation="Extraia o trecho comum para uma função ou módulo compartilhado.",
                evidence=clone.second.snippet(clone.second_start, clone.second_end),
                in_test=clone.second.is_test and clone.first.is_test,
            )
        )  # fmt: skip
    return findings, {path: len(numbers) for path, numbers in rows.items()}
