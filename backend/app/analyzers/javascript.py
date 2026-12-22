"""Regras próprias para JavaScript/TypeScript sobre a árvore do Tree-sitter."""

from __future__ import annotations

import re

from tree_sitter import Node

from app.analyzers.source import SourceFile, node_text, walk_tree
from app.analyzers.types import Category, Confidence, Finding, Severity

CAMEL_OR_PASCAL = re.compile(r"^[_$]*[A-Za-z][A-Za-z0-9]*\$?$|^[_$]+$|^[A-Z][A-Z0-9_]*$")
PASCAL = re.compile(r"^_?[A-Z][A-Za-z0-9]*$")


def javascript_findings(source: SourceFile) -> list[Finding]:
    findings: list[Finding] = []

    def add(node: Node, rule: str, category: Category, severity: Severity, title: str, message: str,
            recommendation: str, confidence: Confidence = Confidence.HIGH) -> None:  # fmt: skip
        start, end = node.start_point[0] + 1, node.end_point[0] + 1
        findings.append(
            Finding(
                tool="tree-sitter", rule_id=rule, category=category, severity=severity, confidence=confidence,
                path=source.path, start_line=start, end_line=end, title=title, message=message,
                recommendation=recommendation, evidence=source.snippet(start, end, 6), in_test=source.is_test,
            )
        )  # fmt: skip

    for node in walk_tree(source.tree.root_node):
        match node.type:
            case "binary_expression":
                operator = node.child_by_field_name("operator")
                if operator is not None and operator.type in {"==", "!="}:
                    sides = (node.child_by_field_name("left"), node.child_by_field_name("right"))
                    if not any(side is not None and side.type == "null" for side in sides):
                        add(node, "js/loose-equality", Category.BAD_PRACTICE, Severity.LOW,
                            f"Comparação com '{operator.type}'",
                            "A comparação frouxa converte tipos antes de comparar; '0 == \"\"' é verdadeiro.",
                            f"Use '{operator.type}='.")  # fmt: skip
            case "variable_declaration":
                add(node, "js/no-var", Category.BAD_PRACTICE, Severity.LOW, "Declaração com 'var'",
                    "'var' tem escopo de função e sofre hoisting, o que permite uso antes da atribuição.",
                    "Use 'const' ou 'let'.")  # fmt: skip
            case "debugger_statement":
                add(node, "js/no-debugger", Category.LINT, Severity.MEDIUM, "'debugger' esquecido no código",
                    "A execução para neste ponto quando as ferramentas do navegador estão abertas.",
                    "Remova a instrução.")  # fmt: skip
            case "catch_clause":
                body = node.child_by_field_name("body")
                if body is not None and body.named_child_count == 0:
                    add(node, "js/empty-catch", Category.BAD_PRACTICE, Severity.MEDIUM, "Bloco catch vazio",
                        "O erro é descartado sem registro, e a falha fica invisível.",
                        "Trate, registre ou relance o erro; se for intencional, explique em um comentário.")  # fmt: skip
            case "call_expression" if not source.is_test:
                if re.match(r"console\.(log|debug)$", node_text(node.child_by_field_name("function"))):
                    add(node, "js/console-log", Category.LINT, Severity.INFO, "console.log no código",
                        "Saída de depuração misturada ao código da aplicação.",
                        "Remova ou use um logger com níveis.", Confidence.MEDIUM)  # fmt: skip
            case "predefined_type" if node_text(node) == "any":
                add(node, "ts/explicit-any", Category.BAD_PRACTICE, Severity.INFO, "Tipo 'any' explícito",
                    "'any' desliga a verificação de tipos para tudo que deriva deste valor.",
                    "Use 'unknown' com verificação ou descreva o tipo real.")  # fmt: skip
            case "ternary_expression":
                nested = any(child.type == "ternary_expression" for child in node.named_children)
                in_ternary = node.parent is not None and node.parent.type == "ternary_expression"
                if nested and not in_ternary:
                    add(node, "js/nested-ternary", Category.BAD_PRACTICE, Severity.INFO, "Ternários aninhados",
                        "Expressões condicionais encadeadas são difíceis de ler e de alterar.",
                        "Use if/else ou uma função auxiliar.")  # fmt: skip
            case "class_declaration":
                name = node_text(node.child_by_field_name("name"))
                if name and not PASCAL.match(name):
                    add(node, "js/class-naming", Category.NAMING, Severity.LOW,
                        f"Classe '{name}' fora de PascalCase",
                        "Classes em JavaScript usam PascalCase por convenção.", "Renomeie a classe.")  # fmt: skip
            case "function_declaration":
                name = node_text(node.child_by_field_name("name"))
                if name and not CAMEL_OR_PASCAL.match(name):
                    add(node, "js/function-naming", Category.NAMING, Severity.LOW,
                        f"Função '{name}' fora de camelCase",
                        "Funções em JavaScript usam camelCase por convenção.", "Renomeie a função.")  # fmt: skip
    if source.tree.root_node.has_error:
        broken = next((n for n in walk_tree(source.tree.root_node) if n.type == "ERROR" or n.is_missing), None)
        if broken is not None:
            add(broken, "js/syntax-error", Category.LINT, Severity.MEDIUM, "Trecho não reconhecido pelo parser",
                "O Tree-sitter não conseguiu interpretar este ponto. Pode ser erro de sintaxe ou uma sintaxe "
                "que a gramática ainda não cobre.", "Confira o trecho com o compilador do projeto.",
                Confidence.LOW)  # fmt: skip
    return findings
