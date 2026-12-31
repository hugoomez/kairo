"""End-to-end acceptance test of Kairo's core research loop, scripts only (no model).

A research line, an exploration, a pilot with a tabulated decision rule, a measurement
run unit by unit (with a failure, a fix and a resume), the units table collected and
registered, estimate.py, the pilot gate, the line's harvest and its «¿qué sigue?» packet.
Every id, name and number is invented (PROJ-901, L-0001, X-0901, QP-0901, MP-0901).

Run: python -m pytest -q scripts/lines/test_e2e.py
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent
PY = sys.executable
GIT = ["git", "-c", "user.name=tester", "-c", "user.email=t@example.invalid"]

PROBE = """import os, sys
unit, out = sys.argv[1], sys.argv[2]
if unit == "widget-3" and os.path.exists(os.environ["FLAG"]):
    sys.exit(5)  # an adapter bug, fixed later by removing the flag
gira = "1" if unit in ("widget-1", "widget-2", "widget-4") else "0"
with open(out, "w", encoding="utf-8", newline="") as fh:
    fh.write("programa,gira,condicion\\n" + unit + "," + gira + ",ultima\\n")
"""

UNITS_TOML = """units = ["widget-1", "widget-2", "widget-3", "widget-4", "widget-5"]

[run]
name = "qp0901"
state = "salidas/qp0901"
command = ["{py}", "probe.py", "{{unit}}", "{{output}}"]
output = "{{state}}/out/{{unit}}.csv"
timeout = 60
env = {{ FLAG = "{flag}" }}
"""

PLAN = """---
id: MP-0901
project: PROJ-901
question: QP-0901
status: borrador
---

# MP-0901 — Plan del piloto QP-0901

## Estimandos

pil-1: proporción de widgets que giran en su última versión.

```json
{"estimands": [{"id": "pil-1", "type": "proporcion", "column": "gira", "filter": {}, "cluster": null}]}
```

## Clasificadores

```json
{"classifiers": []}
```

## Intervalos

```json
{"ci": 0.95, "bootstrap": 200, "seed": 7}
```

## Decisión

Con 5 widgets: si giran 3 o más, se sigue con el estudio; si giran 2 o menos, se para.
"""

PILOT = """---
id: QP-0901
project: PROJ-901
design: piloto
status: abierta
updated: 2031-01-01
linked_plan: MP-0901
units_dataset:
history: []
---

# QP-0901 — ¿Giran los widgets inventados?

## Pregunta

¿Cuántos de los cinco widgets inventados giran
en su última versión?

## Resultado

<Vacío hasta que la pregunta pase a estimada o sin_respuesta.>
"""


def run(*args, cwd=None, ok=(0,)):
    p = subprocess.run([PY, *map(str, args)], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert p.returncode in ok, f"{args[0]} exit {p.returncode}\n{p.stdout}\n{p.stderr}"
    return p


def git(cwd, *args):
    subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def world(tmp_path):
    vault = tmp_path / "vault"
    proj = vault / "Projects" / "inventado"
    (proj / "Datos").mkdir(parents=True)
    (proj / "_hub.md").write_text("---\nid: PROJ-901\nname: Inventado\n---\n\n## Propósito\n\nWidgets.\n",
                                  encoding="utf-8")
    git(vault, "init", "-q")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "hub")
    repo = tmp_path / "codigo"
    repo.mkdir()
    git(repo, "init", "-q")
    flag = tmp_path / "roto.flag"
    flag.write_text("x", encoding="utf-8")
    (repo / "probe.py").write_text(PROBE, encoding="utf-8")
    (repo / ".gitignore").write_text("salidas/\n", encoding="utf-8")
    (repo / "units.toml").write_text(UNITS_TOML.format(py=PY.replace("\\", "/"),
                                                       flag=str(flag).replace("\\", "/")), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "sonda")
    return vault, proj, repo, flag, tmp_path


def test_core_loop_from_line_to_next_step_packet(world):
    vault, proj, repo, flag, tmp = world
    line = SCRIPTS / "lines" / "line.py"
    units = SCRIPTS / "study" / "units.py"

    # 1. A line and a closed exploration.
    lid = json.loads(run(line, "new", "--vault", vault, "--title", "Widgets que giran",
                         "--project", "PROJ-901", "--direction", "Entender por qué giran.").stdout)["line"]
    xid_file = json.loads(run(line, "explore", "--vault", vault, "--project", "PROJ-901", "--line", lid,
                              "--title", "Dónde se decide el giro").stdout)["file"]
    xp = vault / xid_file
    text = xp.read_text(encoding="utf-8").replace("status: abierta", "status: cerrada").replace(
        "<una o dos frases: lo que se encontró, con los números que haya>",
        "En 3 de 5 widgets inventados el giro lo decide el código.")
    xp.write_text(text, encoding="utf-8")

    # 2. A pilot whose decision rule is tabulated before any data.
    pil = proj / "Pilotos"
    pil.mkdir()
    (pil / "MP-0901.md").write_text(PLAN, encoding="utf-8")
    (pil / "QP-0901.md").write_text(PILOT, encoding="utf-8")
    rules = tmp / "reglas.json"
    rules.write_text(json.dumps({"variables": {"k": [0, 5]},
                                 "ramas": [{"id": "seguir", "si": "k >= 3"}, {"id": "parar", "si": "k <= 2"}],
                                 "prediccion": {"k": 3}, "espera": "seguir"}), encoding="utf-8")
    run(SCRIPTS / "analysis" / "decision_rules.py", "check", "--rules", rules)

    # 3. The measurement, unit by unit: one unit fails, the run is resumed after the fix.
    spec = repo / "units.toml"
    first = json.loads(run(units, "run", "--file", spec, ok=(2,)).stdout)
    assert [f["unidad"] for f in first["fallidas"]] == ["widget-3"]
    assert json.loads(run(units, "collect", "--file", spec, "--out", tmp / "x.csv", ok=(2,)).stdout)["faltan"] \
        == ["widget-3"]
    flag.unlink()
    second = json.loads(run(units, "run", "--file", spec).stdout)
    assert second["ejecutadas"] == 1 and second["omitidas"] == 4
    table = tmp / "datos" / "unidades.csv"
    col = json.loads(run(units, "collect", "--file", spec, "--out", table).stdout)
    assert col["ok"] and col["filas"] == 5
    assert col["sha256"] == hashlib.sha256(table.read_bytes()).hexdigest()

    # 4. Register the table (outside the vault), estimate, gate, apply.
    (proj / "Datos" / "registro.json").write_text(json.dumps([{
        "name": "qp0901-unidades", "path": str(table).replace("\\", "/"), "kind": "file", "files": 1,
        "bytes": table.stat().st_size, "sha256": col["sha256"], "registered_at": "2031-01-02T00:00:00Z",
        "by": "tester", "sensitive": False}]), encoding="utf-8")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "registro")
    qp = pil / "QP-0901.md"
    qp.write_text(qp.read_text(encoding="utf-8").replace("units_dataset:\n", "units_dataset: qp0901-unidades\n"),
                  encoding="utf-8")
    est = run(SCRIPTS / "analysis" / "estimate.py", "--vault", vault, "--plan", "MP-0901",
              "--units", "qp0901-unidades").stdout
    e = json.loads(est)["estimates"][0]
    assert (e["id"], e["value"], e["n"]) == ("pil-1", 0.6, 5)
    body = qp.read_text(encoding="utf-8").replace(
        "<Vacío hasta que la pregunta pase a estimada o sin_respuesta.>",
        f"| pil-1 | 0.6 |\n\n```estimate-json\n{est.rstrip()}\n```")
    qp.write_text(body, encoding="utf-8")
    status = SCRIPTS / "ledger" / "study_status.py"
    assert json.loads(run(status, "gate", "--vault", vault, "--question", "QP-0901").stdout)["ok"]
    run(status, "apply", "--vault", vault, "--question", "QP-0901", "--to", "explorada",
        "--by", "tester", "--evidence", "piloto: estimaciones reproducibles")

    # 5. Harvest: the exploration (solidity 1) and the pilot (solidity 2), then the packet.
    h = json.loads(run(line, "harvest", "--vault", vault, "--line", lid, "--json").stdout)
    assert len(h["added"]) == 2
    ledger = [json.loads(x) for x in (vault / "Lineas" / f"{lid}.hallazgos.jsonl").read_text(
        encoding="utf-8").splitlines()]
    sol = {e["tipo"]: e["solidez"] for e in ledger}
    assert sol == {"exploracion": 1, "piloto": 2}
    pilot_entry = next(e for e in ledger if e["tipo"] == "piloto")
    assert "giran en su última versión?" in pilot_entry["resumen"]  # wrapped question kept whole
    assert json.loads(run(line, "harvest", "--vault", vault, "--line", lid, "--json").stdout)["added"] == []
    out = tmp / "paquete.md"
    run(line, "packet", "--vault", vault, "--line", lid, "--out", out)
    packet = out.read_text(encoding="utf-8")
    assert "Plan MP-0901 · Decisión" in packet and "si giran 3 o más" in packet
    assert '"estimates"' not in packet
    assert "Entender por qué giran." in packet
