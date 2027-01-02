"""Tests for units.py. An invented code repository and probe, all under tmp_path."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import units  # noqa: E402

GIT_ENV = {"GIT_AUTHOR_NAME": "tester", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "tester", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

PROBE = """import sys
unit, out, mode = sys.argv[1], sys.argv[2], sys.argv[3]
if unit == "roto":
    sys.exit(4)
if unit == "mudo":
    sys.exit(0)
with open(out, "w", encoding="utf-8", newline="") as fh:
    fh.write("programa,grupo,modo\\n" + unit + ",G-" + unit + "," + mode + "\\n")
print("sondeado", unit)
"""

TOML = """[run]
name = "prueba-inventada"
state = "salidas/run"
command = ["{py}", "probe.py", "{{unit}}", "{{output}}", "{{var:modo}}"]
output = "{{state}}/out/{{unit}}.csv"
timeout = 60
vars = {{ modo = "fuente" }}
units = {units}

[[unit]]
id = "widget-c"
vars = {{ modo = "debian" }}

[tabla]
collected = "{{state}}/sondas.csv"
command = ["{py}", "tabla.py", "{{collected}}", "{{output}}"]
output = "{{state}}/unidades.csv"
"""

TABLA = """import csv, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
with open(sys.argv[2], "w", encoding="utf-8", newline="") as fh:
    fh.write("programa,fuente\\n")
    for r in rows:
        fh.write(r["programa"] + "," + str(int(r["modo"] == "fuente")) + "\\n")
"""


def git(repo: Path, *args: str) -> None:
    import os
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env={**os.environ, **GIT_ENV})


def make_repo(tmp_path: Path, unit_ids: list[str]) -> Path:
    repo = tmp_path / "codigo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "probe.py").write_text(PROBE, encoding="utf-8")
    (repo / "tabla.py").write_text(TABLA, encoding="utf-8")
    (repo / ".gitignore").write_text("salidas/\n", encoding="utf-8")
    py = sys.executable.replace("\\", "/")
    (repo / "units.toml").write_text(TOML.format(py=py, units=json.dumps(unit_ids)), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "inicial")
    return repo


def test_run_is_resumable_and_collect_joins_current_attempts(tmp_path):
    repo = make_repo(tmp_path, ["widget-a", "widget-b"])
    spec = units.load(repo / "units.toml")
    r = units.run(spec)
    assert [x["unidad"] for x in r["ok"]] == ["widget-a", "widget-b", "widget-c"]
    assert units.run(spec)["ejecutadas"] == 0  # nothing left to do
    out = tmp_path / "tabla.csv"
    c = units.collect(spec, out)
    assert c["ok"] and c["filas"] == 3
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert [r["_unidad"] for r in rows] == ["widget-a", "widget-b", "widget-c"]
    assert rows[2]["modo"] == "debian" and rows[0]["modo"] == "fuente"


def test_failed_and_silent_units_are_recorded_and_block_collect(tmp_path):
    repo = make_repo(tmp_path, ["widget-a", "roto", "mudo"])
    spec = units.load(repo / "units.toml")
    r = units.run(spec)
    estados = {x["unidad"]: x["estado"] for x in r["fallidas"]}
    assert estados == {"roto": "fallido", "mudo": "sin_salida"}
    c = units.collect(spec, tmp_path / "t.csv")
    assert not c["ok"] and c["faltan"] == ["roto", "mudo"]
    c = units.collect(spec, tmp_path / "t.csv", allow_missing=True)
    assert c["filas"] == 2
    # a failed unit is tried again on the next run; the earlier attempt stays recorded
    units.run(spec, only=["roto"])
    ends = [a for a in units.read_attempts(spec) if a["linea"] == "end" and a["unidad"] == "roto"]
    assert len(ends) == 2


def test_supersede_sets_an_attempt_aside_and_the_next_run_measures_again(tmp_path):
    repo = make_repo(tmp_path, ["widget-a"])
    spec = units.load(repo / "units.toml")
    units.run(spec)
    first = units.current(spec)["widget-a"]["intento"]
    units.supersede(spec, "widget-a", "adaptador corregido")
    assert units.status(spec)["recuento"] == {"descartado": 1, "ok": 1}
    units.run(spec)
    assert units.current(spec)["widget-a"]["intento"] != first
    with pytest.raises(units.Refused):
        units.supersede(spec, "widget-a", " ")


def test_refuses_a_dirty_repository_and_mixed_commits(tmp_path):
    repo = make_repo(tmp_path, ["widget-a"])
    spec = units.load(repo / "units.toml")
    units.run(spec)
    (repo / "nuevo.txt").write_text("x", encoding="utf-8")
    with pytest.raises(units.Refused, match="sin commit"):
        units.run(spec)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "otro")
    assert units.status(spec)["unidades"][0]["antiguo"] is True
    units.run(spec, only=["widget-c"], force=True)
    with pytest.raises(units.Refused, match="commits distintos"):
        units.collect(spec, tmp_path / "t.csv")
    units.run(spec, stale=True)
    assert units.collect(spec, tmp_path / "t.csv")["ok"]


def test_state_inside_the_repo_must_be_ignored(tmp_path):
    repo = make_repo(tmp_path, ["widget-a"])
    (repo / ".gitignore").write_text("", encoding="utf-8")
    with pytest.raises(units.Refused, match="gitignore"):
        units.load(repo / "units.toml")


def test_a_changed_output_is_refused_by_collect(tmp_path):
    repo = make_repo(tmp_path, ["widget-a"])
    spec = units.load(repo / "units.toml")
    units.run(spec)
    p = Path(units.current(spec)["widget-a"]["salida"])
    p.write_text(p.read_text(encoding="utf-8") + "widget-z,G,x\n", encoding="utf-8")
    with pytest.raises(units.Refused, match="cambió"):
        units.collect(spec, tmp_path / "t.csv")


def test_table_collects_and_derives_the_units_table(tmp_path):
    repo = make_repo(tmp_path, ["widget-a", "widget-b"])
    spec = units.load(repo / "units.toml")
    units.run(spec)
    t = units.table(spec)
    assert t["ok"] and t["commit"] == units.head(repo)
    out = Path(t["output"])
    assert out.read_text(encoding="utf-8") == "programa,fuente\nwidget-a,1\nwidget-b,1\nwidget-c,0\n"
    assert t["collected_sha256"] != t["output_sha256"]
