"""Processo filho do motor: `python -m app.analyzers.cli <projeto> <saida.json> <limites.json>`.

Rodar em outro processo permite impor tempo máximo e descartar tudo se o código
analisado derrubar um parser. O progresso sai como JSON, uma linha por etapa.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.analyzers.engine import analyze
from app.analyzers.source import Limits


def _limit_resources(cpu_seconds: int) -> None:
    if sys.platform == "win32":  # valem o tempo máximo do processo pai e os limites do contêiner
        return
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main() -> int:
    root, output, options = Path(sys.argv[1]), Path(sys.argv[2]), json.loads(sys.argv[3])
    _limit_resources(int(options["timeout"]) * 4)

    def progress(stage: str, percent: int) -> None:
        print(json.dumps({"stage": stage, "progress": percent}), flush=True)

    result = analyze(root, Limits(**options["limits"]), int(options["tool_timeout"]), progress)
    output.write_text(result.model_dump_json(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
