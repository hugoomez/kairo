"""Tests for vault_repo.py. Invented files only, every repo under tmp_path; git is kept
from looking above tmp_path (GIT_CEILING_DIRECTORIES), so the machine's own repos never count."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import vault_repo  # noqa: E402


@pytest.fixture(autouse=True)
def _ceiling(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


def git(root: Path, *args) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "user.name", "tester")
    git(root, "config", "user.email", "t@example.invalid")
    return root


def commit_all(root: Path, msg: str = "c") -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", msg)


def vault_files(v: Path) -> None:
    (v / "Projects" / "demo").mkdir(parents=True, exist_ok=True)
    (v / "Projects" / "demo" / "_hub.md").write_text("---\nid: PROJ-901\n---\n", encoding="utf-8")


def test_vault_at_the_repo_root(tmp_path):
    v = repo(tmp_path / "v")
    vault_files(v)
    commit_all(v)
    assert vault_repo.vault_top(v / "Projects" / "demo", v) == (v.resolve(), "")


def test_vault_in_a_subfolder_of_its_repo(tmp_path):
    # the Kairo/ + Kairo/vault/ layout: the repo tracks the vault's notes
    outer = repo(tmp_path / "Kairo")
    v = outer / "vault"
    vault_files(v)
    commit_all(outer)
    assert vault_repo.vault_top(v / "Projects" / "demo", v) == (outer.resolve(), "")


def test_vault_two_levels_below_its_repo(tmp_path):
    outer = repo(tmp_path / "r")
    v = outer / "a" / "vault"
    vault_files(v)
    commit_all(outer)
    assert vault_repo.vault_top(v, v) == (outer.resolve(), "")


def test_vault_inside_a_repo_that_does_not_track_it(tmp_path):
    outer = repo(tmp_path / "home")
    (outer / "otra.txt").write_text("x", encoding="utf-8")
    commit_all(outer)
    v = outer / "AppData" / "v"
    vault_files(v)
    top, err = vault_repo.vault_top(v / "Projects" / "demo", v)
    assert top is None and "no guarda ningún fichero del vault" in err


def test_vault_inside_an_empty_repo(tmp_path):
    outer = repo(tmp_path / "home")
    v = outer / "v"
    vault_files(v)
    top, err = vault_repo.vault_top(v, v)
    assert top is None and "ningún commit" in err


def test_no_repo_at_all(tmp_path):
    v = tmp_path / "v"
    vault_files(v)
    top, err = vault_repo.vault_top(v, v)
    assert top is None and "no es un repositorio git" in err


def test_start_outside_the_vault_is_refused(tmp_path):
    outer = repo(tmp_path / "r")
    v = outer / "vault"
    vault_files(v)
    commit_all(outer)
    top, err = vault_repo.vault_top(tmp_path / "r", v)
    assert top is None and "fuera del vault" in err
