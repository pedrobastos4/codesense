"""Grafo de dependências entre arquivos, extraído dos imports reais."""

from __future__ import annotations

import json
import posixpath
import re
import sys
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from tree_sitter import Node

from app.analyzers.source import SourceFile, node_text, walk_tree
from app.analyzers.types import Category, Confidence, DependencyEdge, FileInfo, Finding, Severity

JS_SUFFIXES = (
    "", ".ts", ".tsx", ".d.ts", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts",
    "/index.ts", "/index.tsx", "/index.js", "/index.jsx",
)  # fmt: skip
HUB_MIN_TOTAL, HUB_MIN_SIDE = 15, 4
HIGH_FAN_OUT = 20


@dataclass
class ImportRef:
    module: str
    names: list[str]
    line: int
    statement: str
    type_only: bool = False
    deferred: bool = False


@dataclass
class Architecture:
    edges: list[DependencyEdge] = field(default_factory=list)
    cycles: list[list[str]] = field(default_factory=list)
    external: Counter[str] = field(default_factory=Counter)
    unresolved_relative: int = 0


def _inside(node: Node, types: set[str]) -> Node | None:
    parent = node.parent
    while parent is not None:
        if parent.type in types:
            return parent
        parent = parent.parent
    return None


def _is_type_checking(node: Node) -> bool:
    guard = _inside(node, {"if_statement"})
    return guard is not None and node_text(guard.child_by_field_name("condition")).endswith("TYPE_CHECKING")


def python_imports(source: SourceFile) -> list[ImportRef]:
    refs: list[ImportRef] = []
    for node in walk_tree(source.tree.root_node):
        if node.type not in {"import_statement", "import_from_statement"}:
            continue
        common: dict[str, Any] = {
            "line": node.start_point[0] + 1,
            "statement": node_text(node)[:200],
            "type_only": _is_type_checking(node),
            "deferred": _inside(node, {"function_definition"}) is not None,
        }
        names = []
        for child in node.children_by_field_name("name"):
            target = child.child_by_field_name("name") if child.type == "aliased_import" else child
            names.append(node_text(target))
        if node.type == "import_statement":
            refs.extend(ImportRef(module=name, names=[], **common) for name in names)
        else:
            module = node_text(node.child_by_field_name("module_name"))
            refs.append(ImportRef(module=module, names=names, **common))
    return refs


def javascript_imports(source: SourceFile) -> list[ImportRef]:
    refs: list[ImportRef] = []
    functions = {"function_declaration", "arrow_function", "method_definition", "function_expression"}
    for node in walk_tree(source.tree.root_node):
        target: Node | None = None
        type_only = False
        if node.type in {"import_statement", "export_statement"}:
            target = node.child_by_field_name("source")
            type_only = any(child.type == "type" for child in node.children)
        elif node.type == "call_expression":
            function = node.child_by_field_name("function")
            arguments = node.child_by_field_name("arguments")
            if (
                function is not None
                and arguments is not None
                and (function.type == "import" or node_text(function) == "require")
            ):
                target = next((a for a in arguments.named_children[:1] if a.type == "string"), None)
        if target is None:
            continue
        refs.append(
            ImportRef(
                module=node_text(target).strip("'\"`"), names=[], line=node.start_point[0] + 1,
                statement=node_text(node)[:200], type_only=type_only,
                deferred=node.type == "call_expression" and _inside(node, functions) is not None,
            )
        )  # fmt: skip
    return refs


class PythonResolver:
    def __init__(self, paths: set[str]) -> None:
        self.paths = {p for p in paths if p.endswith(".py")}
        packages = {posixpath.dirname(p) for p in self.paths if p.endswith("__init__.py")}
        roots = {"", "src"}
        for path in self.paths:
            directory = posixpath.dirname(path)
            while directory in packages:
                directory = posixpath.dirname(directory)
            roots.add(directory)
        self.modules: dict[str, str] = {}
        for root in sorted(roots, key=len):
            prefix = f"{root}/" if root else ""
            for path in self.paths:
                if path.startswith(prefix):
                    name = path[len(prefix) : -3].removesuffix("/__init__").replace("/", ".")
                    self.modules.setdefault(name, path)

    def _relative(self, base: str, dotted: str) -> str | None:
        joined = posixpath.join(base, *dotted.split(".")) if dotted else base
        for candidate in (f"{joined}.py", f"{joined}/__init__.py"):
            if candidate in self.paths:
                return candidate
        return None

    def resolve(self, source: str, ref: ImportRef) -> tuple[set[str], str | None]:
        """Devolve (arquivos internos, pacote externo)."""
        targets: set[str] = set()
        if ref.module.startswith("."):
            dots = len(ref.module) - len(ref.module.lstrip("."))
            base = posixpath.dirname(source)
            for _ in range(dots - 1):
                base = posixpath.dirname(base)
            dotted = ref.module.lstrip(".")
            for name in ref.names:
                found = self._relative(base, f"{dotted}.{name}" if dotted else name)
                if found:
                    targets.add(found)
            if len(targets) < len(ref.names) or not ref.names:
                own = self._relative(base, dotted)
                if own:
                    targets.add(own)
            return targets - {source}, None
        misses = 0
        for name in ref.names:
            found = self.modules.get(f"{ref.module}.{name}")
            if found:
                targets.add(found)
            else:
                misses += 1
        if misses or not ref.names:
            parts = ref.module.split(".")
            for size in range(len(parts), 0, -1):
                found = self.modules.get(".".join(parts[:size]))
                if found:
                    targets.add(found)
                    break
        if targets:
            return targets - {source}, None
        return set(), ref.module.split(".")[0]


def _strip_json_comments(text: str) -> str:
    without = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*[\s\S]*?\*/', lambda m: m[1] or "", text)
    return re.sub(r",(\s*[}\]])", r"\1", without)


class JavaScriptResolver:
    def __init__(self, sources: list[SourceFile], paths: set[str]) -> None:
        self.paths = paths
        self.aliases: list[tuple[str, str, str]] = []  # (diretório do tsconfig, prefixo, destino)
        for source in sources:
            if not re.search(r"(^|/)(ts|js)config(\.\w+)?\.json$", source.path):
                continue
            try:
                options = json.loads(_strip_json_comments(source.text)).get("compilerOptions") or {}
                base = posixpath.join(posixpath.dirname(source.path), options.get("baseUrl") or ".")
                for pattern, destinations in (options.get("paths") or {}).items():
                    for destination in destinations:
                        self.aliases.append(
                            (
                                posixpath.dirname(source.path),
                                pattern.rstrip("*"),
                                posixpath.normpath(posixpath.join(base, destination.rstrip("*"))),
                            )
                        )
            except (ValueError, AttributeError, TypeError, RecursionError):
                continue

    def _probe(self, base: str) -> str | None:
        base = posixpath.normpath(base)
        for suffix in JS_SUFFIXES:
            if base + suffix in self.paths:
                return base + suffix
        # TypeScript em modo ESM importa "./x.js" para o arquivo x.ts
        stem = re.sub(r"\.([cm]?)jsx?$", "", base)
        if stem != base:
            return next((stem + s for s in (".ts", ".tsx", ".mts") if stem + s in self.paths), None)
        return None

    def resolve(self, source: str, ref: ImportRef) -> tuple[set[str], str | None]:
        if ref.module.startswith("."):
            found = self._probe(posixpath.join(posixpath.dirname(source), ref.module))
            return ({found} - {source} if found else set()), None
        for directory, prefix, destination in self.aliases:
            if ref.module.startswith(prefix) and prefix and (not directory or source.startswith(directory + "/")):
                found = self._probe(posixpath.join(destination, ref.module[len(prefix) :]))
                if found:
                    return {found} - {source}, None
        parts = ref.module.split("/")
        package = "/".join(parts[:2]) if ref.module.startswith("@") else parts[0]
        return set(), None if package.startswith("node:") else package


def strongly_connected(graph: dict[str, set[str]]) -> list[list[str]]:
    """Tarjan iterativo; devolve só componentes com mais de um nó."""
    order: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    components: list[list[str]] = []
    for start in sorted(graph):
        if start in order:
            continue
        work = [(start, iter(sorted(graph[start])))]
        order[start] = low[start] = len(order)
        stack.append(start)
        on_stack.add(start)
        while work:
            node, neighbors = work[-1]
            advanced = False
            for neighbor in neighbors:
                if neighbor not in order:
                    order[neighbor] = low[neighbor] = len(order)
                    stack.append(neighbor)
                    on_stack.add(neighbor)
                    work.append((neighbor, iter(sorted(graph.get(neighbor, set())))))
                    advanced = True
                    break
                if neighbor in on_stack:
                    low[node] = min(low[node], order[neighbor])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == order[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1:
                    components.append(sorted(component))
    return components


def shortest_cycle(graph: dict[str, set[str]], component: list[str]) -> list[str]:
    members = set(component)
    best: list[str] = []
    for start in component[:50]:
        previous: dict[str, str | None] = {start: None}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if start in graph.get(node, set()):
                path = [node]
                while (parent := previous[path[-1]]) is not None:
                    path.append(parent)
                path.reverse()
                if not best or len(path) < len(best):
                    best = path
                break
            for neighbor in sorted(graph.get(node, set()) & members):
                if neighbor not in previous:
                    previous[neighbor] = node
                    queue.append(neighbor)
    return best


def analyze_architecture(sources: list[SourceFile], paths: set[str]) -> Architecture:
    result = Architecture()
    python, javascript = PythonResolver(paths), JavaScriptResolver(sources, paths)
    stdlib = sys.stdlib_module_names
    edges: dict[tuple[str, str], DependencyEdge] = {}
    for source in sources:
        if not source.deep:
            continue
        is_python = source.language == "Python"
        for ref in python_imports(source) if is_python else javascript_imports(source):
            targets, external = (python if is_python else javascript).resolve(source.path, ref)
            if external and not (is_python and external in stdlib):
                result.external[external] += 1
            if not targets and ref.module.startswith("."):
                result.unresolved_relative += 1
            for target in targets:
                edge = DependencyEdge(
                    source=source.path, target=target, line=ref.line, statement=ref.statement,
                    type_only=ref.type_only, deferred=ref.deferred,
                )  # fmt: skip
                known = edges.get((source.path, target))
                # Um import de execução prevalece sobre um só de tipos.
                if known is None or (known.type_only and not edge.type_only):
                    edges[(source.path, target)] = edge
    result.edges = sorted(edges.values(), key=lambda e: (e.source, e.target))
    graph: dict[str, set[str]] = defaultdict(set)
    for edge in result.edges:
        if not edge.type_only:
            graph[edge.source].add(edge.target)
            graph.setdefault(edge.target, set())
    for component in strongly_connected(graph):
        result.cycles.append(shortest_cycle(graph, component) or component)
    return result


def architecture_findings(result: Architecture, files: dict[str, FileInfo]) -> list[Finding]:
    incoming: Counter[str] = Counter(edge.target for edge in result.edges)
    outgoing: Counter[str] = Counter(edge.source for edge in result.edges)
    lookup = {(edge.source, edge.target): edge for edge in result.edges}
    findings: list[Finding] = []
    for cycle in result.cycles:
        for path in cycle:
            files[path].in_cycle = True
        steps = [lookup[(a, b)] for a, b in zip(cycle, [*cycle[1:], cycle[0]], strict=True) if (a, b) in lookup]
        deferred = any(step.deferred for step in steps)
        first = steps[0] if steps else None
        findings.append(
            Finding(
                tool="codesense", rule_id="architecture/import-cycle", category=Category.ARCHITECTURE,
                severity=Severity.LOW if deferred else Severity.HIGH if len(cycle) > 4 else Severity.MEDIUM,
                path=cycle[0], start_line=first.line if first else None, end_line=first.line if first else None,
                title=f"Dependência circular entre {len(cycle)} módulos",
                message=" → ".join([*cycle, cycle[0]])
                + (". Um dos imports é adiado (dentro de função), o que evita a falha na carga mas não o "
                   "acoplamento." if deferred else ""),
                recommendation="Mova o que é compartilhado para um terceiro módulo ou inverta uma das "
                "dependências por parâmetro ou interface.",
                evidence="\n".join(f"{s.source}:{s.line}  {s.statement}" for s in steps),
                in_test=all(files[p].is_test for p in cycle),
            )
        )  # fmt: skip
    for path, info in files.items():
        info.fan_in, info.fan_out = incoming[path], outgoing[path]
        total = info.fan_in + info.fan_out
        info.instability = round(info.fan_out / total, 2) if total else None
        info.is_hub = total >= HUB_MIN_TOTAL and min(info.fan_in, info.fan_out) >= HUB_MIN_SIDE
        if info.is_hub:
            findings.append(
                Finding(
                    tool="codesense", rule_id="architecture/hub-module", category=Category.ARCHITECTURE,
                    severity=Severity.MEDIUM, confidence=Confidence.MEDIUM, path=path, in_test=info.is_test,
                    title="Módulo altamente conectado",
                    message=f"{info.fan_in} módulos dependem dele e ele depende de {info.fan_out}. Mudanças aqui "
                    "têm alcance amplo.",
                    recommendation="Verifique se o módulo acumula responsabilidades que possam ser separadas.",
                )
            )  # fmt: skip
        elif info.fan_out > HIGH_FAN_OUT:
            findings.append(
                Finding(
                    tool="codesense", rule_id="architecture/high-fan-out", category=Category.ARCHITECTURE,
                    severity=Severity.LOW, confidence=Confidence.MEDIUM, path=path, in_test=info.is_test,
                    title=f"Depende de {info.fan_out} módulos internos",
                    message=f"O módulo importa {info.fan_out} outros (limite: {HIGH_FAN_OUT}). Pontos de entrada "
                    "costumam ter esse perfil; em outros casos é sinal de acoplamento.",
                    recommendation="Agrupe dependências relacionadas atrás de uma interface.",
                )
            )  # fmt: skip
    return findings


def organization_findings(files: dict[str, FileInfo], paths: set[str]) -> list[Finding]:
    findings: list[Finding] = []

    def add(rule: str, severity: Severity, path: str, title: str, message: str, recommendation: str) -> None:
        findings.append(
            Finding(
                tool="codesense", rule_id=rule, category=Category.ORGANIZATION, severity=severity,
                confidence=Confidence.MEDIUM, path=path, title=title, message=message,
                recommendation=recommendation,
            )
        )  # fmt: skip

    per_directory = Counter(posixpath.dirname(p) for p, f in files.items() if f.analyzed and not f.is_test)
    for directory, count in per_directory.items():
        if count > 40:
            add("organization/crowded-directory", Severity.LOW, directory or ".",
                f"Diretório com {count} arquivos de código", "Muitos arquivos no mesmo nível dificultam localizar "
                "responsabilidades.", "Agrupe por domínio em subdiretórios.")  # fmt: skip
    code = [f for f in files.values() if f.analyzed]
    if code and not any(f.is_test for f in code):
        add("organization/no-tests", Severity.MEDIUM, ".", "Nenhum arquivo de teste identificado",
            "Nenhum caminho segue as convenções de teste conhecidas (tests/, test_*.py, *.test.ts…).",
            "Comece pelos módulos com maior complexidade e mais dependentes.")  # fmt: skip
    if code and not any(re.match(r"readme(\.\w+)?$", p, re.I) for p in paths):
        add("organization/no-readme", Severity.INFO, ".", "README ausente na raiz",
            "Não há um arquivo README na raiz do projeto.", "Descreva propósito, instalação e execução.")  # fmt: skip
    return findings
