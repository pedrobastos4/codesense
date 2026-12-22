"""Identificação de linguagens, frameworks e arquivos de configuração."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import PurePosixPath

EXTENSIONS: dict[str, str] = {
    ".py": "Python", ".pyi": "Python",
    ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript",
    ".java": "Java", ".kt": "Kotlin", ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".php": "PHP",
    ".c": "C", ".h": "C", ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".cs": "C#",
    ".swift": "Swift", ".scala": "Scala", ".lua": "Lua", ".luau": "Lua", ".dart": "Dart",
    ".sh": "Shell", ".bash": "Shell", ".ps1": "PowerShell", ".sql": "SQL",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".vue": "Vue", ".svelte": "Svelte",
    ".json": "JSON", ".yaml": "YAML", ".yml": "YAML", ".toml": "TOML", ".xml": "XML",
    ".md": "Markdown", ".rst": "reStructuredText", ".txt": "Texto", ".ini": "INI", ".cfg": "INI",
}  # fmt: skip

DEEP_LANGUAGES = {"Python", "JavaScript", "TypeScript"}
DATA_LANGUAGES = {"JSON", "YAML", "TOML", "XML", "Markdown", "reStructuredText", "Texto", "INI"}

CONFIG_NAMES = {
    "package.json", "tsconfig.json", "pyproject.toml", "requirements.txt", "setup.py", "setup.cfg",
    "pipfile", "poetry.lock", "uv.lock", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
    "dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml",
    "makefile", "alembic.ini", "tox.ini", "pytest.ini", ".editorconfig", ".gitignore",
    ".pre-commit-config.yaml", "cargo.toml", "go.mod", "pom.xml", "build.gradle", "gemfile",
    "composer.json", ".env.example", "procfile", "manage.py",
}  # fmt: skip
CONFIG_PATTERN = re.compile(
    r"^(vite|webpack|rollup|next|nuxt|tailwind|postcss|jest|vitest|playwright|babel|eslint|prettier)"
    r"\.config\.\w+$|^\.(eslintrc|prettierrc|babelrc)(\.\w+)?$|^requirements[\w.-]*\.txt$|^tsconfig\.[\w.]+\.json$",
    re.I,
)

PY_FRAMEWORKS = {
    "fastapi": "FastAPI", "django": "Django", "flask": "Flask", "starlette": "Starlette",
    "sqlalchemy": "SQLAlchemy", "celery": "Celery", "pydantic": "Pydantic", "pytest": "Pytest",
    "torch": "PyTorch", "tensorflow": "TensorFlow", "scikit-learn": "scikit-learn", "pandas": "pandas",
    "streamlit": "Streamlit", "scrapy": "Scrapy", "aiohttp": "aiohttp", "langchain": "LangChain",
}  # fmt: skip
JS_FRAMEWORKS = {
    "react": "React", "next": "Next.js", "vue": "Vue", "nuxt": "Nuxt", "@angular/core": "Angular",
    "svelte": "Svelte", "express": "Express", "@nestjs/core": "NestJS", "fastify": "Fastify",
    "vite": "Vite", "tailwindcss": "Tailwind CSS", "jest": "Jest", "vitest": "Vitest",
    "@playwright/test": "Playwright", "electron": "Electron", "react-native": "React Native",
    "prisma": "Prisma", "typeorm": "TypeORM", "redux": "Redux", "webpack": "webpack",
}  # fmt: skip


def detect_language(path: str) -> str | None:
    pure = PurePosixPath(path)
    if pure.name.lower() == "dockerfile":
        return "Dockerfile"
    return EXTENSIONS.get(pure.suffix.lower())


def is_config(path: str) -> bool:
    name = PurePosixPath(path).name
    return name.lower() in CONFIG_NAMES or bool(CONFIG_PATTERN.match(name)) or path.startswith(".github/workflows/")


def is_test_path(path: str) -> bool:
    pure = PurePosixPath(path)
    if {"tests", "test", "__tests__", "e2e", "spec", "fixtures"} & {p.lower() for p in pure.parts[:-1]}:
        return True
    name = pure.name.lower()
    return (
        name.startswith("test_")
        or name == "conftest.py"
        or bool(re.search(r"(_test\.py|\.(test|spec)\.[cm]?[jt]sx?)$", name))
    )


def _requirement_name(spec: str) -> str | None:
    match = re.match(r"\s*([A-Za-z0-9][\w.-]*)", spec)
    return match.group(1).lower().replace("_", "-") if match else None


def parse_manifest(path: str, text: str) -> list[dict]:
    """Extrai dependências declaradas. Manifesto inválido devolve lista vazia."""
    name = PurePosixPath(path).name.lower()
    found: list[dict] = []

    def add(ecosystem: str, package: str | None, spec: str, dev: bool) -> None:
        if package:
            found.append({"ecosystem": ecosystem, "name": package, "spec": spec[:80], "dev": dev, "manifest": path})

    try:
        if name == "package.json":
            data = json.loads(text)
            for key, dev in (("dependencies", False), ("devDependencies", True), ("peerDependencies", False)):
                for package, spec in (data.get(key) or {}).items():
                    add("npm", str(package), str(spec), dev)
        elif name == "pyproject.toml":
            data = tomllib.loads(text)
            project = data.get("project", {})
            for spec in project.get("dependencies", []):
                add("pypi", _requirement_name(spec), spec, False)
            for group in project.get("optional-dependencies", {}).values():
                for spec in group:
                    add("pypi", _requirement_name(spec), spec, True)
            poetry = data.get("tool", {}).get("poetry", {})
            for package, spec in poetry.get("dependencies", {}).items():
                if package.lower() != "python":
                    add("pypi", _requirement_name(package), str(spec), False)
        elif re.match(r"requirements[\w.-]*\.txt$", name):
            for line in text.splitlines():
                line = line.split("#", 1)[0].strip()
                if line and not line.startswith("-"):
                    add("pypi", _requirement_name(line), line, "dev" in name or "test" in name)
    except (ValueError, AttributeError, TypeError, RecursionError):
        return []
    return found


def detect_frameworks(dependencies: list[dict], paths: set[str]) -> list[dict]:
    result: dict[str, dict] = {}
    for dep in dependencies:
        table = PY_FRAMEWORKS if dep["ecosystem"] == "pypi" else JS_FRAMEWORKS
        label = table.get(dep["name"])
        if label and label not in result:
            result[label] = {"name": label, "evidence": f"{dep['name']} em {dep['manifest']}"}
    for path in sorted(paths):
        name = PurePosixPath(path).name.lower()
        if name == "manage.py" and "Django" not in result:
            result["Django"] = {"name": "Django", "evidence": path}
        if name in {"dockerfile", "docker-compose.yml", "compose.yml", "compose.yaml"} and "Docker" not in result:
            result["Docker"] = {"name": "Docker", "evidence": path}
        if path.startswith(".github/workflows/") and "GitHub Actions" not in result:
            result["GitHub Actions"] = {"name": "GitHub Actions", "evidence": path}
    return sorted(result.values(), key=lambda item: item["name"])
