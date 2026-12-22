"""Exporta para a página inicial um resumo da análise do próprio CodeSense.

Uso, na raiz do projeto: `python backend/scripts/export_demo.py . frontend/src/demo/codesense.json`.
As fixtures de teste ficam de fora porque contêm problemas de propósito.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from app.ai.embeddings import LocalEmbedder
from app.ai.retrieval import search
from app.analyzers.engine import analyze
from app.analyzers.scoring import CATEGORIES
from app.analyzers.source import Limits
from app.analyzers.types import Severity

RANK = list(Severity)
QUESTION = "Como as senhas são protegidas?"
SKIP = shutil.ignore_patterns(
    "node_modules", "dist", "fixtures", "__pycache__", "demo", ".*", "data", "coverage", "test-results", "*.tsbuildinfo"
)


def main() -> None:
    root, output = Path(sys.argv[1]), Path(sys.argv[2])
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "codesense"
        shutil.copytree(root, copy, ignore=SKIP)
        result = analyze(copy, Limits(), 120, lambda stage, percent: None)
    if failed := [t.name for t in result.tools if t.status == "failed"]:
        sys.exit(f"Ferramentas que falharam: {failed}. O exemplo precisa da análise completa.")
    embedder = LocalEmbedder()
    chunks = [
        SimpleNamespace(**c.model_dump(), embedding=v.tobytes())
        for c, v in zip(result.chunks, embedder.embed_documents([c.content for c in result.chunks]), strict=True)
    ]
    by_file = defaultdict(list)
    for item in result.findings:
        by_file[item.path].append(item.severity)
    code = [f for f in result.files if f.analyzed]
    folders = Counter()
    for edge in result.edges:
        source, target = (p.rsplit("/", 1)[0] for p in (edge.source, edge.target))
        if source != target and "tests" not in source:
            folders[source, target] += 1
    finding = min(
        (f for f in result.findings if not f.in_test), key=lambda f: (RANK.index(f.severity), f.path), default=None
    )
    data = {
        "engine": result.engine_version,
        "score": result.score.overall,
        "grade": result.score.grade,
        "sloc": sum(f.sloc for f in code),
        "findings": len(result.findings),
        "tools": [t.name for t in result.tools if t.status == "ok"],
        "categories": [
            {**c.model_dump(), "decay": CATEGORIES[c.key][2]} for c in result.score.categories
        ],
        "files": [
            {"path": f.path, "sloc": f.sloc, "max_complexity": f.max_complexity, "issue_count": len(by_file[f.path]),
             "worst_severity": min(by_file[f.path], key=RANK.index, default=None)}
            for f in code
        ],
        "finding": finding and finding.model_dump(mode="json"),
        "imports": [{"source": s, "target": t, "count": n} for (s, t), n in folders.most_common(60)],
        "search": {
            "question": QUESTION,
            "hits": [
                {"path": h.chunk.path, "start_line": h.chunk.start_line, "end_line": h.chunk.end_line,
                 "symbol": h.chunk.symbol}
                for h in search(chunks, QUESTION, embedder, 3)
            ],
        },
    }  # fmt: skip
    output.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"nota {data['score']}, {len(code)} arquivos, {data['findings']} achados")


if __name__ == "__main__":
    main()
