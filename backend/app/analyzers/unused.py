"""Definições de topo que não aparecem em nenhum outro lugar do repositório.

É uma heurística por nome: reflexão, plugins e consumidores externos não são vistos.
"""

from __future__ import annotations

import re
from collections import Counter

from tree_sitter import Node

from app.analyzers.source import SourceFile, node_text, walk_tree
from app.analyzers.types import Category, Confidence, Finding, Severity

WORD = re.compile(r"[A-Za-z_$][\w$]*")
ENTRY_NAMES = {"main", "handler", "setup", "teardown", "upgrade", "downgrade", "default", "App",
               "middleware", "loader", "action", "metadata", "getServerSideProps", "getStaticProps",
               "getStaticPaths", "generateMetadata", "GET", "POST", "PUT", "PATCH", "DELETE"}  # fmt: skip
CONVENTION_FILE = re.compile(r"(^|/)(conftest|setup|index|__init__|manage|settings)\.\w+$|\.config\.\w+$")


def _python_definitions(root: Node) -> list[tuple[str, Node, bool]]:
    return [
        (node_text(node.child_by_field_name("name")), node, True)
        for node in root.named_children
        if node.type in {"function_definition", "class_definition"}
    ]


def _javascript_definitions(root: Node) -> list[tuple[str, Node, bool]]:
    result: list[tuple[str, Node, bool]] = []
    for item in root.named_children:
        exported = item.type == "export_statement"
        if exported and any(child.type == "default" for child in item.children):
            continue
        node = item.child_by_field_name("declaration") if exported else item
        if node is None:
            continue
        if node.type in {"function_declaration", "class_declaration"}:
            result.append((node_text(node.child_by_field_name("name")), node, exported))
        elif node.type == "lexical_declaration":
            for declarator in node.named_children:
                value = declarator.child_by_field_name("value")
                if value is not None and value.type in {"arrow_function", "function_expression"}:
                    result.append((node_text(declarator.child_by_field_name("name")), node, exported))
    return result


def unused_findings(sources: list[SourceFile]) -> list[Finding]:
    usage: Counter[str] = Counter()
    for source in sources:
        if not source.deep:
            usage.update(WORD.findall(source.text))
            continue
        for node in walk_tree(source.tree.root_node):
            # Strings contam como uso: rotas, __all__ e registros por nome são comuns.
            if not node.children and node.type != "comment":
                usage.update(WORD.findall(node_text(node)))
    findings: list[Finding] = []
    for source in sources:
        if not source.deep or source.is_test or CONVENTION_FILE.search(source.path):
            continue
        root = source.tree.root_node
        definitions = _python_definitions(root) if source.language == "Python" else _javascript_definitions(root)
        for name, node, public in definitions:
            if not name or name in ENTRY_NAMES or name.startswith("__") or usage[name] > 1:
                continue
            private = name.startswith("_") or not public
            start, end = node.start_point[0] + 1, node.end_point[0] + 1
            findings.append(
                Finding(
                    tool="codesense", rule_id="unused/unreferenced-definition", category=Category.UNUSED,
                    severity=Severity.LOW, confidence=Confidence.MEDIUM if private else Confidence.LOW,
                    path=source.path, start_line=start, end_line=end,
                    title=f"'{name}' aparentemente não é usado",
                    message="O nome só aparece na própria definição em todo o repositório."
                    + ("" if private else " Como é público, pode ser usado por código externo."),
                    recommendation="Confirme que não há uso dinâmico ou externo e remova.",
                    evidence=source.snippet(start, end, 6),
                )
            )  # fmt: skip
    return findings
