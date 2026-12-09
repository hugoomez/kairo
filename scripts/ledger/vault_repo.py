"""The git repository that holds a vault, or why there is none.

`git rev-parse --show-toplevel` alone is not enough before committing: a vault with no
repository of its own that sits inside another one (a repo in the home folder, say) would
have its notes committed into that outer repository. The vault may legitimately be a
subfolder of its repo (Kairo/ holding Kairo/vault/), so the rule is not "the top level is
the vault" but "the repository already keeps something of the vault in its last commit".

    top, err = vault_top(start, vault)   # top is None → refuse with err
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None


def vault_top(start: Path, vault: Path) -> tuple[Path | None, str]:
    """(top level of the repo that holds `vault`, "") or (None, reason in Spanish).

    `start` is the folder git is asked from (a project or note folder inside the vault)."""
    vault = Path(vault).resolve()
    start = Path(start).resolve()
    if start != vault and vault not in start.parents:
        return None, f"{start} está fuera del vault {vault}"
    r = _git(start, "rev-parse", "--show-toplevel")
    if r is None or r.returncode != 0:
        return None, "el vault no es un repositorio git: congelar o registrar exige un commit (git init y un primer commit)"
    top = Path(r.stdout.strip()).resolve()
    try:
        rel = vault.relative_to(top).as_posix()
    except ValueError:
        return None, f"el repositorio {top} no contiene el vault {vault}"
    head = _git(top, "rev-parse", "--verify", "-q", "HEAD")
    if head is None or head.returncode != 0:
        return None, (f"el repositorio que contiene el vault ({top}) no tiene ningún commit: "
                      "haz el primer commit del vault antes de congelar o registrar")
    listed = _git(top, "ls-tree", "--name-only", "HEAD", "--", "." if rel == "." else rel)
    if listed is None or listed.returncode != 0 or not listed.stdout.strip():
        return None, (f"el repositorio que contiene el vault ({top}) no guarda ningún fichero del vault "
                      "en su último commit: no es el repositorio del vault. Inicializa el vault "
                      "(git init y un primer commit) en lugar de hacer commit en ese repositorio")
    return top, ""
