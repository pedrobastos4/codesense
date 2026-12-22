"""Divide o código em blocos que respeitam funções e classes, para o RAG."""

from __future__ import annotations

from tree_sitter import Node

from app.analyzers.functions import function_name, function_types
from app.analyzers.secrets import redact
from app.analyzers.source import SourceFile, node_text
from app.analyzers.types import CodeChunk

MAX_LINES = 90
OVERLAP = 8
MAX_CHARS = 6000
CLASSES = {"class_definition", "class_declaration", "abstract_class_declaration"}
WRAPPERS = {"decorated_definition", "export_statement", "lexical_declaration", "variable_declaration"}
TEXT_LANGUAGES = {"Markdown", "reStructuredText", "TOML", "YAML", "Dockerfile", "SQL", "HTML", "Shell"}


def _unwrap(node: Node, language: str) -> Node:
    """Alcança a função ou classe dentro de decorator, export ou const."""
    for _ in range(4):
        if node.type in CLASSES or node.type in function_types(language):
            return node
        inner = node.child_by_field_name("definition") or node.child_by_field_name("declaration")
        if inner is None and node.type in {"lexical_declaration", "variable_declaration"}:
            declarator = next((c for c in node.named_children if c.type == "variable_declarator"), None)
            inner = declarator.child_by_field_name("value") if declarator is not None else None
        if inner is None:
            return node
        node = inner
    return node


def _windows(source: SourceFile, start: int, end: int, symbol: str, kind: str) -> list[CodeChunk]:
    chunks: list[CodeChunk] = []
    line = start
    while line <= end:
        stop = min(end, line + MAX_LINES - 1)
        content = "\n".join(source.lines[line - 1 : stop])[:MAX_CHARS]
        if content.strip():
            chunks.append(
                CodeChunk(
                    path=source.path, language=source.language, start_line=line, end_line=stop,
                    symbol=symbol, kind=kind, content=redact(content),
                )
            )  # fmt: skip
        if stop == end:
            break
        line = stop - OVERLAP + 1
    return chunks


def chunk_source(source: SourceFile) -> list[CodeChunk]:
    total = len(source.lines)
    if not source.deep:
        return _windows(source, 1, total, "", "document") if source.language in TEXT_LANGUAGES else []
    chunks: list[CodeChunk] = []
    pending: tuple[int, int] | None = None

    def flush() -> None:
        nonlocal pending
        if pending:
            chunks.extend(_windows(source, *pending, "", "module"))
            pending = None

    comment: tuple[int, int] | None = None
    for node in source.tree.root_node.named_children:
        start, end = node.start_point[0] + 1, node.end_point[0] + 1
        if node.type == "comment":
            adjacent = comment is not None and start == comment[1] + 1
            if comment and not adjacent:
                pending = (pending[0] if pending else comment[0], comment[1])
            comment = (comment[0], end) if comment and adjacent else (start, end)
            continue
        if comment:
            # Um comentário colado à definição a explica e fica no mesmo bloco.
            if start == comment[1] + 1:
                start = comment[0]
            else:
                pending = (pending[0] if pending else comment[0], comment[1])
            comment = None
        inner = _unwrap(node, source.language)
        if inner.type in CLASSES:
            flush()
            name = node_text(inner.child_by_field_name("name"))
            if end - start < MAX_LINES:
                chunks.extend(_windows(source, start, end, name, "class"))
            else:
                chunks.extend(_split_class(source, inner, name, start, end))
        elif inner.type in function_types(source.language):
            flush()
            chunks.extend(_windows(source, start, end, function_name(inner), "function"))
        else:
            pending = (pending[0], end) if pending else (start, end)
    if comment:
        pending = (pending[0] if pending else comment[0], comment[1])
    flush()
    return chunks


def _split_class(source: SourceFile, node: Node, name: str, start: int, end: int) -> list[CodeChunk]:
    body = node.child_by_field_name("body")
    chunks: list[CodeChunk] = []
    header_end = start
    for member in body.named_children if body is not None else []:
        inner = _unwrap(member, source.language)
        first, last = member.start_point[0] + 1, member.end_point[0] + 1
        if inner.type in function_types(source.language):
            chunks.extend(_windows(source, first, last, f"{name}.{function_name(inner)}", "method"))
        elif not chunks:
            header_end = last
    if not chunks:
        return _windows(source, start, end, name, "class")
    return _windows(source, start, header_end, name, "class") + chunks
