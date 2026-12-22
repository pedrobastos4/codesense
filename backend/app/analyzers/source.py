"""Descoberta segura de arquivos e parsing com Tree-sitter."""

from __future__ import annotations

import os
import re
import stat
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser, Tree

from app.analyzers.languages import DEEP_LANGUAGES, detect_language, is_test_path

IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "bower_components", "vendor", "venv", ".venv", "env",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".nox", "dist", "build",
    "out", "target", "coverage", "htmlcov", ".next", ".nuxt", ".turbo", ".cache", ".idea", ".vscode",
    "site-packages", ".eggs",
}  # fmt: skip
GENERATED = re.compile(r"(\.min\.(js|css)|\.bundle\.js|\.map|-lock\.json|\.lock|-lock\.yaml|_pb2\.py|\.d\.ts)$", re.I)


@dataclass(frozen=True)
class Limits:
    max_files: int = 20_000
    max_file_bytes: int = 1_000_000
    max_total_bytes: int = 500_000_000
    max_depth: int = 40


@lru_cache(maxsize=4)
def _parser(kind: str) -> Parser:
    language = {
        "python": tree_sitter_python.language,
        "javascript": tree_sitter_javascript.language,
        "typescript": tree_sitter_typescript.language_typescript,
        "tsx": tree_sitter_typescript.language_tsx,
    }[kind]()
    return Parser(Language(language))


def walk_tree(root: Node) -> Iterator[Node]:
    """Pré-ordem iterativa: código hostil muito aninhado não estoura a pilha."""
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.children))


def node_text(node: Node | None) -> str:
    return node.text.decode("utf-8", "replace") if node is not None and node.text else ""


_last_tree: list = []


@dataclass
class SourceFile:
    path: str
    absolute: Path
    language: str
    raw: bytes
    is_test: bool = False

    @property
    def deep(self) -> bool:
        return self.language in DEEP_LANGUAGES

    @cached_property
    def text(self) -> str:
        return self.raw.decode("utf-8", "replace")

    @cached_property
    def lines(self) -> list[str]:
        return self.text.split("\n")

    @property
    def tree(self) -> Tree:
        """Só a última árvore fica na memória: guardar todas passaria de gigabytes em projetos grandes."""
        if _last_tree and _last_tree[0] is self:
            return _last_tree[1]
        if self.language == "Python":
            kind = "python"
        elif self.language == "JavaScript":
            kind = "javascript"
        else:
            kind = "tsx" if self.path.lower().endswith(".tsx") else "typescript"
        tree = _parser(kind).parse(self.raw)
        _last_tree[:] = [self, tree]
        return tree

    def snippet(self, start: int, end: int, max_lines: int = 14) -> str:
        stop = min(end, start + max_lines - 1)
        body = "\n".join(line[:300].rstrip() for line in self.lines[start - 1 : stop])
        return body + ("\n…" if stop < end else "")


@dataclass
class Discovery:
    files: list[SourceFile] = field(default_factory=list)
    all_paths: set[str] = field(default_factory=set)
    file_count: int = 0
    dir_count: int = 0
    size_bytes: int = 0
    skipped_symlinks: int = 0
    skipped_large: int = 0
    skipped_generated: int = 0
    skipped_binary: int = 0
    truncated: bool = False


def discover(root: Path, limits: Limits) -> Discovery:
    """Percorre o projeto sem seguir links nem abrir arquivos especiais (FIFO, device)."""
    result = Discovery()
    root = root.resolve()
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(current)
        depth = len(here.relative_to(root).parts)
        kept = []
        for name in sorted(dirnames):
            child = here / name
            if child.is_symlink() or child.is_junction():
                result.skipped_symlinks += 1
            elif name not in IGNORED_DIRS and depth < limits.max_depth:
                kept.append(name)
        dirnames[:] = kept
        result.dir_count += len(kept)
        for name in sorted(filenames):
            absolute = here / name
            info = absolute.lstat()
            if stat.S_ISLNK(info.st_mode):
                result.skipped_symlinks += 1
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            too_much = result.size_bytes + info.st_size > limits.max_total_bytes
            if result.file_count >= limits.max_files or too_much:
                result.truncated = True
                return result
            relative = absolute.relative_to(root).as_posix()
            result.file_count += 1
            result.size_bytes += info.st_size
            result.all_paths.add(relative)
            language = detect_language(relative)
            if language is None and not name.startswith(".env"):
                continue
            if GENERATED.search(name):
                result.skipped_generated += 1
                continue
            if info.st_size > limits.max_file_bytes:
                result.skipped_large += 1
                continue
            raw = absolute.read_bytes()
            if b"\0" in raw:  # o PostgreSQL também não aceita NUL em texto
                result.skipped_binary += 1
                continue
            raw = raw.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")
            result.files.append(SourceFile(relative, absolute, language or "Texto", raw, is_test_path(relative)))
    return result
