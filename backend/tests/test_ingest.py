from __future__ import annotations

import io
import stat
import zipfile

import pytest

from app.core.config import get_settings
from app.core.errors import AppError, TooLarge
from app.services import ingest


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/psf/requests", ("https://github.com/psf/requests", "psf/requests", None)),
        ("https://github.com/psf/requests.git", ("https://github.com/psf/requests", "psf/requests", None)),
        ("https://www.github.com/a/b/tree/feat/x/", ("https://github.com/a/b", "a/b", "feat/x")),
    ],
)
def test_valid_github_urls(url, expected):
    assert ingest.parse_github_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/a/b", "https://github.com.evil.com/a/b", "https://evil.com/github.com/a/b",
        "https://user:pw@github.com/a/b", "https://github.com/a", "https://github.com/a/..", "file:///etc/passwd",
        "ext::sh -c touch% /tmp/x", "--upload-pack=touch /tmp/x", "https://github.com/a/b?x=1",
        "https://github.com/a/b/tree/--upload-pack=x", "git@github.com:a/b.git",
    ],
)  # fmt: skip
def test_invalid_github_urls(url):
    with pytest.raises(AppError):
        ingest.parse_github_url(url)


@pytest.mark.parametrize("branch", ["-x", "a..b", "a b", "x.lock", "a@{1}", "", "a//b"])
def test_invalid_branches(branch):
    with pytest.raises(AppError):
        ingest.validate_branch(branch)


def make_zip(entries: dict[str, bytes], modes: dict[str, int] | None = None) -> io.BytesIO:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            info = zipfile.ZipInfo("placeholder")
            info.filename = name  # evita a normalização do construtor
            info.external_attr = ((modes or {}).get(name, stat.S_IFREG | 0o644)) << 16
            archive.writestr(info, data, zipfile.ZIP_DEFLATED)
    buffer.seek(0)
    return buffer


@pytest.mark.parametrize("name", ["../evil.py", "a/../../evil.py", "/etc/evil.py", "C:/evil.py", "a.py:stream"])
def test_zip_path_traversal_is_refused(tmp_path, name):
    with pytest.raises(AppError):
        ingest.extract_zip(make_zip({name: b"x"}), tmp_path / "out")
    assert not list(tmp_path.rglob("evil.py"))


def test_zip_symlinks_are_skipped(tmp_path):
    source = make_zip({"link.py": b"/etc/passwd", "ok.py": b"x = 1"}, {"link.py": stat.S_IFLNK | 0o777})
    root = ingest.extract_zip(source, tmp_path / "out")
    assert [p.name for p in root.iterdir()] == ["ok.py"]


def test_zip_bomb_is_stopped(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_repository_bytes", 1_000_000)
    with pytest.raises(TooLarge):
        ingest.extract_zip(make_zip({"zeros.txt": b"\0" * 5_000_000}), tmp_path / "out")
    assert sum(f.stat().st_size for f in (tmp_path / "out").rglob("*") if f.is_file()) <= 1_000_000


def test_corrupted_zip_is_refused(tmp_path):
    with pytest.raises(AppError):
        ingest.extract_zip(io.BytesIO(b"PK\x03\x04 lixo"), tmp_path / "out")


def test_local_import_is_disabled_by_default(tmp_path):
    with pytest.raises(AppError, match="desativada"):
        ingest.resolve_local_path(str(tmp_path))


def test_local_import_stays_inside_the_allowed_root(tmp_path, monkeypatch):
    root = tmp_path / "projects"
    (root / "app").mkdir(parents=True)
    (tmp_path / "private").mkdir()
    monkeypatch.setattr(get_settings(), "local_roots", [root])
    assert ingest.resolve_local_path(str(root / "app")) == (root / "app").resolve()
    for outside in (tmp_path / "private", root / ".." / "private", root / "missing"):
        with pytest.raises(AppError):
            ingest.resolve_local_path(str(outside))
