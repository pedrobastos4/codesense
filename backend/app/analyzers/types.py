"""Estrutura comum para a qual todas as ferramentas são normalizadas."""

from __future__ import annotations

import hashlib
import re
from enum import StrEnum

from pydantic import BaseModel, Field

ENGINE_VERSION = "1.1.0"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Category(StrEnum):
    COMPLEXITY = "complexity"
    SIZE = "size"
    DUPLICATION = "duplication"
    NAMING = "naming"
    UNUSED = "unused"
    BAD_PRACTICE = "bad_practice"
    LINT = "lint"
    ORGANIZATION = "organization"
    ARCHITECTURE = "architecture"
    SECURITY = "security"


class Confidence(StrEnum):
    """`high` = fato medido; `medium`/`low` = heurística sujeita a falso positivo."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Finding(BaseModel):
    tool: str
    rule_id: str
    category: Category
    severity: Severity
    confidence: Confidence = Confidence.HIGH
    path: str
    start_line: int | None = None
    end_line: int | None = None
    title: str
    message: str
    recommendation: str = ""
    evidence: str = ""
    cwe: str | None = None
    in_test: bool = False
    also_detected_by: list[str] = Field(default_factory=list)
    fingerprint: str = ""

    def compute_fingerprint(self) -> str:
        """Identidade estável entre análises: não depende do número da linha."""
        body = re.sub(r"\s+", " ", self.evidence)[:400]
        raw = f"{self.rule_id}|{self.path}|{self.title}|{body}"
        return hashlib.sha256(raw.encode()).hexdigest()[:32]


class FunctionInfo(BaseModel):
    path: str
    name: str
    start_line: int
    end_line: int
    length: int
    complexity: int
    parameters: int
    nesting: int
    anonymous: bool = False
    in_test: bool = False


class FileInfo(BaseModel):
    path: str
    language: str
    size_bytes: int
    loc: int
    sloc: int
    comment_lines: int = 0
    is_test: bool = False
    analyzed: bool = False
    function_count: int = 0
    max_complexity: int = 0
    avg_complexity: float = 0.0
    maintainability_index: float | None = None
    duplicated_lines: int = 0
    fan_in: int = 0
    fan_out: int = 0
    instability: float | None = None
    in_cycle: bool = False
    is_hub: bool = False


class DependencyEdge(BaseModel):
    source: str
    target: str
    line: int
    statement: str
    type_only: bool = False
    deferred: bool = False


class CodeChunk(BaseModel):
    path: str
    language: str
    start_line: int
    end_line: int
    symbol: str = ""
    kind: str = "block"
    content: str


class PinnedPackage(BaseModel):
    ecosystem: str  # npm | PyPI, como no OSV
    name: str
    version: str
    path: str
    line: int | None = None
    dev: bool = False


class ToolRun(BaseModel):
    name: str
    version: str = ""
    status: str  # ok | failed | unavailable | skipped
    detail: str = ""
    findings: int = 0


class CategoryScore(BaseModel):
    key: str
    label: str
    weight: float
    score: float | None
    measure: str
    lost_points: float = 0.0


class DebtSource(BaseModel):
    kind: str  # rule | file
    key: str
    label: str
    count: int
    share: float


class QualityScore(BaseModel):
    overall: float | None
    grade: str | None
    categories: list[CategoryScore]
    debt_by_rule: list[DebtSource]
    debt_by_file: list[DebtSource]


class AnalysisResult(BaseModel):
    engine_version: str = ENGINE_VERSION
    file_count: int = 0
    dir_count: int = 0
    size_bytes: int = 0
    loc: int = 0
    sloc: int = 0
    languages: list[dict] = Field(default_factory=list)
    frameworks: list[dict] = Field(default_factory=list)
    config_files: list[str] = Field(default_factory=list)
    external_dependencies: list[dict] = Field(default_factory=list)
    pinned_packages: list[PinnedPackage] = Field(default_factory=list)
    findings_truncated: bool = False
    files: list[FileInfo] = Field(default_factory=list)
    functions: list[FunctionInfo] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    edges: list[DependencyEdge] = Field(default_factory=list)
    cycles: list[list[str]] = Field(default_factory=list)
    chunks: list[CodeChunk] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)
    score: QualityScore | None = None
    tools: list[ToolRun] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
