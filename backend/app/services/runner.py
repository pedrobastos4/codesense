"""Executa o motor em um processo filho com tempo máximo."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import structlog

from app.analyzers.external import clean_environment
from app.analyzers.types import AnalysisResult
from app.core.config import get_settings
from app.core.errors import AppError

log = structlog.get_logger()
BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _kill_tree(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
    else:
        os.killpg(process.pid, signal.SIGKILL)


def run_engine(project: Path, output: Path, progress: Callable[[str, int], None]) -> AnalysisResult:
    settings = get_settings()
    options = {
        "timeout": settings.analysis_timeout,
        "tool_timeout": settings.tool_timeout,
        "limits": {
            "max_files": settings.max_files,
            "max_file_bytes": settings.max_file_bytes,
            "max_total_bytes": settings.max_repository_bytes,
        },
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "app.analyzers.cli", str(project), str(output), json.dumps(options)],
        cwd=BACKEND_ROOT, env=clean_environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", start_new_session=True,
    )  # fmt: skip
    expired = threading.Event()

    def expire() -> None:
        expired.set()
        _kill_tree(process)

    timer = threading.Timer(settings.analysis_timeout, expire)
    timer.start()
    errors: list[str] = []
    drain = threading.Thread(target=lambda: errors.extend(process.stderr or []), daemon=True)
    drain.start()
    try:
        for line in process.stdout or []:
            try:
                event = json.loads(line)
                progress(str(event["stage"]), int(event["progress"]))
            except (ValueError, KeyError, TypeError):
                continue
        process.wait()
    finally:
        timer.cancel()
        _kill_tree(process)
    drain.join(timeout=5)
    if expired.is_set():
        raise AppError("A análise passou do tempo limite. Tente um repositório menor.")
    if process.returncode != 0 or not output.exists():
        log.error("engine_crashed", returncode=process.returncode, stderr="".join(errors)[-2000:])
        raise AppError("O motor de análise falhou ao processar este repositório.")
    return AnalysisResult.model_validate_json(output.read_bytes())
