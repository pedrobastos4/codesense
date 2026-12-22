from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

# Definido antes de importar a aplicação, que lê a configuração na carga.
os.environ.setdefault("CODESENSE_ENVIRONMENT", "test")
os.environ.setdefault("CODESENSE_DATA_DIR", tempfile.mkdtemp(prefix="codesense-test-"))
os.environ.setdefault("CODESENSE_DATABASE_URL", "sqlite://")
os.environ.setdefault("CODESENSE_REDIS_URL", "")
os.environ.setdefault("CODESENSE_TASK_MODE", "eager")

FIXTURES = Path(__file__).parent / "fixtures"


def semgrep_works() -> bool:
    from app.analyzers.external import tool_path

    executable = tool_path("semgrep")
    if not executable:
        return False
    done = subprocess.run([executable, "--version"], capture_output=True)
    return done.returncode == 0 and bool(done.stdout.strip())


@pytest.fixture(scope="session")
def analyses(tmp_path_factory):
    """Analisa cada fixture uma única vez, fora de `tests/` para não ser tratada como teste."""
    from app.analyzers.engine import analyze

    cache = {}

    def get(name: str):
        if name not in cache:
            target = tmp_path_factory.mktemp("repo") / name
            shutil.copytree(FIXTURES / name, target)
            cache[name] = analyze(target)
        return cache[name]

    return get


HEADERS = {"X-CodeSense-Client": "test"}
PASSWORD = "uma-senha-bem-longa"


@pytest.fixture
def database():
    from app.core.database import Base, engine

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def make_client(database):
    """Cria clientes autenticados independentes, um por usuário."""
    from fastapi.testclient import TestClient

    from app.core.rate_limit import reset_memory
    from app.main import app

    reset_memory()
    opened = []

    def build(email: str | None = "ana@example.com"):
        client = TestClient(app, headers=HEADERS)
        opened.append(client)
        if email:
            response = client.post("/api/v1/auth/register", json={"name": "Ana", "email": email, "password": PASSWORD})
            assert response.status_code == 201, response.text
        return client

    yield build
    for client in opened:
        client.close()


@pytest.fixture
def client(make_client):
    return make_client()


@pytest.fixture
def anonymous(make_client):
    return make_client(None)


@pytest.fixture
def fast_engine(monkeypatch):
    """Motor no próprio processo e sem Semgrep, que leva segundos para iniciar.

    O processo filho e o Semgrep têm testes dedicados.
    """
    from app.analyzers import engine as engine_module
    from app.analyzers.types import ToolRun
    from app.services import analysis

    skipped = ToolRun(name="Semgrep", status="skipped", detail="desativado no teste")
    monkeypatch.setattr(engine_module, "run_semgrep", lambda *_: ([], skipped))
    monkeypatch.setattr(
        analysis, "run_engine", lambda root, _out, progress: engine_module.analyze(root, progress=progress)
    )


def zip_fixture(name: str, extra: dict[str, str] | None = None) -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path in sorted((FIXTURES / name).rglob("*")):
            if path.is_file():
                archive.write(path, f"{name}/{path.relative_to(FIXTURES / name).as_posix()}")
        for path, text in (extra or {}).items():
            archive.writestr(f"{name}/{path}", text)
    return buffer.getvalue()


@pytest.fixture
def upload():
    def send(client, name: str, extra: dict[str, str] | None = None) -> dict:
        response = client.post(
            "/api/v1/repositories/upload", files={"file": (f"{name}.zip", zip_fixture(name, extra), "application/zip")}
        )
        assert response.status_code == 201, response.text
        return response.json()

    return send
