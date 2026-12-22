"""Traz o código para uma área isolada. Nada do projeto é executado nem instalado."""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO

from git import Repo
from git.exc import GitError

from app.analyzers.external import clean_environment
from app.core.config import get_settings
from app.core.errors import AppError, TooLarge

GITHUB = re.compile(
    r"^https://(?:www\.)?github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9._-]{1,100}?)(?:\.git)?"
    r"(?:/tree/([\w./-]{1,200}))?/?$"
)
BRANCH = re.compile(r"^(?!.*(?:\.\.|//|@\{))[A-Za-z0-9_][\w./-]{0,199}$")


@dataclass(frozen=True)
class Checkout:
    path: Path
    commit_sha: str | None = None
    branch: str | None = None


def parse_github_url(url: str) -> tuple[str, str, str | None]:
    """(URL canônica, dono/nome, branch). Só aceita repositórios em github.com por https."""
    match = GITHUB.match(url.strip())
    if not match or match[2] in {".", ".."}:
        raise AppError("Use o endereço de um repositório do GitHub, como https://github.com/dono/projeto.")
    owner, name, branch = match[1], match[2], match[3]
    if branch:
        branch = validate_branch(branch.rstrip("/"))
    return f"https://github.com/{owner}/{name}", f"{owner}/{name}", branch


def validate_branch(branch: str) -> str:
    if not BRANCH.match(branch) or branch.endswith((".lock", "/", ".")):
        raise AppError("Nome de branch inválido.")
    return branch


def resolve_local_path(value: str) -> Path:
    roots = [root.resolve() for root in get_settings().local_roots]
    if not roots:
        raise AppError("A importação por caminho local está desativada nesta instalação. Envie um arquivo .zip.")
    try:
        path = Path(value).resolve(strict=True)
    except (OSError, ValueError, RuntimeError) as error:
        raise AppError("O caminho não existe ou não pode ser lido.") from error
    if not path.is_dir() or not any(path == root or path.is_relative_to(root) for root in roots):
        # Mesma mensagem para fora da raiz e inexistente: não revela a estrutura do servidor.
        raise AppError("O caminho não existe ou não pode ser lido.")
    return path


def _tree_size(path: Path) -> int:
    total = 0
    for current, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(current, name)).st_size
            except OSError:  # o Git renomeia arquivos temporários durante o clone
                continue
    return total


def _git_environment() -> dict[str, str]:
    return clean_environment() | {
        "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_LFS_SKIP_SMUDGE": "1", "GIT_ASKPASS": "", "GCM_INTERACTIVE": "never",
    }  # fmt: skip


def clone_github(url: str, branch: str | None, destination: Path) -> Checkout:
    settings = get_settings()
    command = [
        "git", "-c", "core.symlinks=false", "-c", "core.longpaths=true", "-c", "credential.helper=",
        "-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", f"core.hooksPath={os.devnull}",
        "clone", "--quiet", "--depth", "1", "--single-branch", "--no-tags", "--no-recurse-submodules",
        "--template=", *(["--branch", validate_branch(branch)] if branch else []), "--", url, str(destination),
    ]  # fmt: skip
    process = subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=_git_environment()
    )
    deadline = time.monotonic() + settings.clone_timeout
    try:
        while True:
            try:
                _, stderr = process.communicate(timeout=1)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > deadline:
                    raise AppError("O clone passou do tempo limite.") from None
                if destination.exists() and _tree_size(destination) > settings.max_repository_bytes:
                    raise TooLarge("O repositório passa do tamanho máximo permitido.") from None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    if process.returncode != 0:
        text = stderr.decode("utf-8", "replace").lower()
        if "remote branch" in text:
            raise AppError(f"A branch '{branch}' não existe no repositório.")
        if any(hint in text for hint in ("not found", "could not read username", "authentication", "terminal prompts")):
            raise AppError("Repositório não encontrado. Ele pode ser privado, o que ainda não é suportado.")
        raise AppError("Não foi possível clonar o repositório. Verifique a conexão com o GitHub.")
    return describe_checkout(destination)


def describe_checkout(path: Path) -> Checkout:
    try:
        with Repo(path) as repo:
            branch = None if repo.head.is_detached else repo.active_branch.name
            return Checkout(path, repo.head.commit.hexsha, branch)
    except (GitError, ValueError, OSError, TypeError):
        return Checkout(path)


def _safe_member(info: zipfile.ZipInfo) -> PurePosixPath | None:
    """None para entradas que não devem ser gravadas (links, dispositivos)."""
    name = info.filename
    path = PurePosixPath(name)
    if "\\" in name or ":" in name or "\0" in name or path.is_absolute() or ".." in path.parts:
        raise AppError("O arquivo contém caminhos inseguros e foi recusado.")
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in {0, stat.S_IFREG, stat.S_IFDIR}:
        return None
    return path


def extract_zip(source: Path | IO[bytes], destination: Path) -> Path:
    """Extrai contando os bytes reais: o tamanho declarado no zip não é confiável."""
    settings = get_settings()
    written = 0
    destination.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(source) as archive:
            members = archive.infolist()
            if len(members) > settings.max_files * 2:
                raise TooLarge("O arquivo contém entradas demais.")
            for info in members:
                relative = _safe_member(info)
                if relative is None or info.is_dir():
                    continue
                if info.flag_bits & 0x1:
                    raise AppError("Arquivos .zip com senha não são suportados.")
                target = destination.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as reader, target.open("wb") as writer:
                    while block := reader.read(64 * 1024):
                        written += len(block)
                        if written > settings.max_repository_bytes:
                            raise TooLarge("O conteúdo extraído passa do tamanho máximo permitido.")
                        writer.write(block)
    except (zipfile.BadZipFile, NotImplementedError, EOFError) as error:
        raise AppError("O arquivo enviado não é um .zip válido.") from error
    except OSError as error:
        raise AppError("O .zip contém nomes de arquivo que não podem ser gravados.") from error
    entries = list(destination.iterdir())
    # Zips do GitHub trazem tudo dentro de uma única pasta.
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else destination


def remove_tree(path: Path) -> None:
    def make_writable(function, target, _error) -> None:
        os.chmod(target, stat.S_IWRITE)  # o Git marca objetos como somente leitura
        function(target)

    if path.exists():
        shutil.rmtree(path, onexc=make_writable)
