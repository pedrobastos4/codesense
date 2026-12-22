"""Extração de funções e métricas por função (Tree-sitter)."""

from __future__ import annotations

from tree_sitter import Node

from app.analyzers.source import SourceFile, node_text, walk_tree
from app.analyzers.types import FunctionInfo

PY_FUNCTIONS = {"function_definition"}
JS_FUNCTIONS = {
    "function_declaration", "function_expression", "generator_function", "generator_function_declaration",
    "arrow_function", "method_definition",
}  # fmt: skip
PY_NESTING = {"if_statement", "for_statement", "while_statement", "try_statement", "with_statement",
              "match_statement"}  # fmt: skip
JS_NESTING = {"if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement",
              "try_statement", "switch_statement"}  # fmt: skip
PY_BRANCHES = {"if_statement", "elif_clause", "for_statement", "while_statement", "except_clause",
               "conditional_expression", "boolean_operator", "for_in_clause", "if_clause", "case_clause",
               "assert_statement"}  # fmt: skip
JS_BRANCHES = {"if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement",
               "switch_case", "catch_clause", "ternary_expression"}  # fmt: skip


def function_types(language: str) -> set[str]:
    return PY_FUNCTIONS if language == "Python" else JS_FUNCTIONS


def function_name(node: Node) -> str:
    name = node.child_by_field_name("name")
    if name is not None:
        return node_text(name)
    parent = node.parent
    if parent is None:
        return ""
    if parent.type in {"variable_declarator", "public_field_definition", "field_definition"}:
        return node_text(parent.child_by_field_name("name") or parent.child_by_field_name("property"))
    if parent.type == "pair":
        return node_text(parent.child_by_field_name("key"))
    if parent.type == "assignment_expression":
        return node_text(parent.child_by_field_name("left"))[-80:]
    return ""


def _anonymous_label(node: Node) -> str:
    """Função sem nome passada a outra: o nome de quem a recebe ajuda a localizá-la."""
    call = node.parent.parent if node.parent is not None and node.parent.type == "arguments" else None
    callee = call.child_by_field_name("function") if call is not None else None
    if callee is None:
        return "(anônima)"
    name = node_text(callee.child_by_field_name("property") or callee)
    return f"callback de {name}" if len(name) <= 60 and "\n" not in name else "(anônima)"


def qualified_name(node: Node) -> str:
    name = function_name(node)
    parent = node.parent
    while name and parent is not None:
        if parent.type in {"class_definition", "class_declaration", "class"}:
            owner = node_text(parent.child_by_field_name("name"))
            return f"{owner}.{name}" if owner else name
        if parent.type in PY_FUNCTIONS | JS_FUNCTIONS:
            break
        parent = parent.parent
    return name


def _count_parameters(node: Node, language: str) -> int:
    params = node.child_by_field_name("parameters")
    if params is None:
        return 1 if node.child_by_field_name("parameter") is not None else 0
    items = [
        child
        for child in params.named_children
        if child.type not in {"comment", "keyword_separator", "positional_separator"}
    ]
    if items and language == "Python" and node_text(items[0]).split(":")[0].strip() in {"self", "cls"}:
        items = items[1:]
    if items and node_text(items[0]).startswith("this:"):
        items = items[1:]
    return len(items)


def _is_else_if(node: Node) -> bool:
    return node.type == "if_statement" and node.parent is not None and node.parent.type == "else_clause"


def _measure_body(function: Node, language: str) -> tuple[int, int]:
    """Devolve (complexidade, aninhamento máximo) sem contar funções internas."""
    is_python = language == "Python"
    branches, nesting_types = (PY_BRANCHES, PY_NESTING) if is_python else (JS_BRANCHES, JS_NESTING)
    nested = function_types(language)
    complexity, deepest = 1, 0
    stack = [(child, 0) for child in function.children]
    while stack:
        node, depth = stack.pop()
        if node.type in nested:
            continue
        is_named = node.is_named
        if is_named and node.type in branches:
            complexity += 1
        elif node.type == "binary_expression" and not is_python:
            operator = node.child_by_field_name("operator")
            if operator is not None and operator.type in {"&&", "||", "??"}:
                complexity += 1
        if is_named and node.type in nesting_types and not _is_else_if(node):
            depth += 1
            deepest = max(deepest, depth)
        stack.extend((child, depth) for child in node.children)
    return complexity, deepest


def extract_functions(source: SourceFile) -> list[FunctionInfo]:
    kinds = function_types(source.language)
    result: list[FunctionInfo] = []
    for node in walk_tree(source.tree.root_node):
        if node.type not in kinds or not node.is_named:
            continue
        name = qualified_name(node)
        start, end = node.start_point[0] + 1, node.end_point[0] + 1
        complexity, nesting = _measure_body(node, source.language)
        result.append(
            FunctionInfo(
                path=source.path, name=name or _anonymous_label(node), start_line=start, end_line=end,
                length=end - start + 1, complexity=complexity, nesting=nesting,
                parameters=_count_parameters(node, source.language), anonymous=not name,
                in_test=source.is_test,
            )
        )  # fmt: skip
    return result


def count_lines(source: SourceFile) -> tuple[int, int, int]:
    """(linhas totais, linhas de código, linhas só de comentário)."""
    lines = source.lines[:-1] if source.lines and source.lines[-1] == "" else source.lines
    total = len(lines)
    filled = {i for i, line in enumerate(lines) if line.strip()}
    if not source.deep:
        return total, len(filled), 0
    code_rows: set[int] = set()
    comment_rows: set[int] = set()
    for node in walk_tree(source.tree.root_node):
        if node.type == "comment":
            comment_rows.update(range(node.start_point[0], node.end_point[0] + 1))
        elif not node.children and node.end_byte > node.start_byte:
            if node.type in {"\n", "newline"}:
                continue
            code_rows.update(range(node.start_point[0], node.end_point[0] + 1))
    comment_only = (comment_rows - code_rows) & filled
    return total, len(filled - comment_only), len(comment_only)
