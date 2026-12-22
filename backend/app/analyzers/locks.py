"""Versões exatas instaladas, lidas de arquivos de lock e de requirements com `==`.

Só entram pacotes vindos dos registros públicos: nomes de pacotes internos não devem sair da instalação.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path, PurePosixPath

from app.analyzers.types import PinnedPackage

MAX_LOCK_BYTES = 20 * 1024 * 1024
NPM_REGISTRY = "https://registry.npmjs.org/"
PYPI_REGISTRY = "https://pypi.org/"
PIN = re.compile(r"^([A-Za-z0-9][\w.-]*)(?:\[[^\]]*\])?\s*==\s*([0-9][\w.!+-]*)\s*(?:[;\\#].*)?$")


def _npm(path: str, text: str) -> list[PinnedPackage]:
    lines = {line.strip(): number for number, line in enumerate(text.splitlines(), 1)}
    found = []
    for key, entry in (json.loads(text).get("packages") or {}).items():
        name = key.rpartition("node_modules/")[2]
        public = str(entry.get("resolved", "")).startswith(NPM_REGISTRY)
        if "node_modules/" not in key or not public or not entry.get("version"):
            continue
        found.append(
            PinnedPackage(
                ecosystem="npm", name=entry.get("name") or name, version=entry["version"], path=path,
                line=lines.get(f"{json.dumps(key)}: {{"), dev=bool(entry.get("dev")),
            )
        )  # fmt: skip
    return found


def _python(path: str, text: str) -> list[PinnedPackage]:
    names = [n for n, line in enumerate(text.splitlines(), 1) if line.strip() == "[[package]]"]
    found = []
    for position, entry in enumerate(tomllib.loads(text).get("package", [])):
        source = entry.get("source") or {}  # ausente no Poetry quando o pacote vem do PyPI
        if source and not str(source.get("registry", "")).startswith(PYPI_REGISTRY):
            continue
        if entry.get("name") and entry.get("version"):
            line = names[position] + 1 if position < len(names) else None
            found.append(
                PinnedPackage(ecosystem="PyPI", name=entry["name"], version=entry["version"], path=path, line=line)
            )
    return found


def _requirements(path: str, text: str) -> list[PinnedPackage]:
    if re.search(r"^\s*(-i|--index-url|--extra-index-url)\b", text, re.MULTILINE):
        return []  # índice próprio: os nomes podem ser internos
    dev = bool(re.search(r"dev|test", PurePosixPath(path).name.lower()))
    return [
        PinnedPackage(ecosystem="PyPI", name=match[1], version=match[2], path=path, line=number, dev=dev)
        for number, line in enumerate(text.splitlines(), 1)
        if (match := PIN.match(line.strip()))
    ]


def read_pinned_packages(root: Path, paths: set[str]) -> list[PinnedPackage]:
    found: dict[tuple[str, str, str], PinnedPackage] = {}
    for path in sorted(paths):
        name = PurePosixPath(path).name.lower()
        if name == "package-lock.json":
            parse = _npm
        elif name in {"uv.lock", "poetry.lock"}:
            parse = _python
        elif re.match(r"requirements[\w.-]*\.txt$", name):
            parse = _requirements
        else:
            continue
        try:
            file = root / path
            if file.stat().st_size > MAX_LOCK_BYTES:
                continue
            packages = parse(path, file.read_text("utf-8", "replace"))
        except (OSError, ValueError, AttributeError, TypeError, KeyError, RecursionError):
            continue
        for package in packages:
            key = (package.ecosystem, package.name.lower(), package.version)
            if key not in found or (found[key].dev and not package.dev):
                found[key] = package
    return list(found.values())
