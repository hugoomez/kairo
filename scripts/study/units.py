#!/usr/bin/env python3
"""Run a study's measurement unit by unit: resumable, every attempt recorded, one table at the end.

    units.py run       --file <repo>/units.toml [--only U ...] [--stale] [--force] [--max N]
    units.py status    --file <repo>/units.toml [--json]
    units.py supersede --file <repo>/units.toml --unit U --reason "<why>"
    units.py collect   --file <repo>/units.toml --out <table.csv> [--allow-missing]
    units.py table     --file <repo>/units.toml [--allow-missing]

units.toml (in the code repository, committed with the code):

    [run]
    name = "qp0002-fuente"                       # what this run measures
    state = "outputs/QP-0002/run"                # attempts, logs and outputs; git-ignored or outside the repo
    command = ["python", "-m", "tool", "probe", "{unit}", "--out", "{output}", "--modo", "{var:modo}"]
    output = "{state}/out/{unit}.csv"            # one CSV per unit, same header for all
    timeout = 900                                # seconds per unit (optional)
    env = { PYTHONPATH = "src" }                 # added to the environment (optional)
    vars = { modo = "fuente" }                   # defaults for {var:...} (optional)

    units = ["nginx-1.26.3", "mosquitto-2.0.21"]      # and/or, with per-unit vars:
    [[unit]]
    id = "sendmail-puente-8.18.1"
    vars = { modo = "debian" }

`command` is an argv, run with no shell, cwd = the repository's top folder. Only `{unit}`,
`{output}`, `{state}` and `{var:<name>}` are replaced.

run refuses a repository with uncommitted changes and records its HEAD in every attempt.
It skips a unit whose current attempt succeeded on this commit; `--stale` also re-runs
the ones that succeeded on an older commit, `--force` every selected unit. Each attempt
appends a `start` and an `end` line to `<state>/intentos.jsonl` (append-only): attempt id,
unit, commit, argv, start, end, exit code, output sha256, log path, estado
(`ok | fallido | sin_salida | tiempo_agotado | cambio_el_repo`). A crash leaves a start
without an end: status shows it as `interrumpido`, and the next run tries the unit again.
stdout and stderr go to `<state>/logs/<unit>.<attempt>.log`.

supersede records that the current attempt of a unit is set aside and why (a fixed
adapter, a wrong probe); the next run measures it again. Nothing is ever deleted.

collect writes one table from the current successful attempt of every unit: the rows of
each unit's CSV, in the order of units.toml, with `_unidad`, `_intento` and `_commit`
added. It refuses when a unit has no successful attempt, or when the units ran on more
than one commit, unless `--allow-missing` (missing units are listed in its output) /
`--mixed-commits`. It prints the table's sha256: register it as the units dataset.

table runs collect into `[tabla].collected` and then `[tabla].command` (an argv, no shell,
cwd = the repository; `{collected}` and `{output}` are replaced) to turn it into the study's
units table at `[tabla].output`, refusing uncommitted code. It prints both sha256s and the
commit: register `collected` as the root dataset and `output` derived from it
(`lineage.py register` / `register-derived --script <the command's script>`).

    [tabla]
    collected = "{state}/sondas.csv"
    command = ["python", "tools/unidades.py", "--sondas", "{collected}", "--out", "{output}"]
    output = "{state}/unidades.csv"

Exit 0 ok · 2 a unit failed (run) or units are missing (collect) · 3 refused · 1 error.
Python 3.11+ (tomllib). Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

__version__ = "1.1.0"
TOOL = f"kairo/units@{__version__}"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,99}$")
_PH = re.compile(r"\{(unit|output|state|var:[A-Za-z_][A-Za-z0-9_]*)\}")


class Refused(Exception):
    pass


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")


def repo_of(file: Path) -> Path:
    r = _git(["rev-parse", "--show-toplevel"], file.resolve().parent)
    if r.returncode != 0:
        raise Refused("units.toml no está en un repositorio git: cada unidad debe correr código versionado")
    return Path(r.stdout.strip()).resolve()


def head(repo: Path) -> str:
    r = _git(["rev-parse", "HEAD"], repo)
    if r.returncode != 0:
        raise Refused("el repositorio de código no tiene ningún commit")
    return r.stdout.strip().lower()


def dirty(repo: Path) -> list[str]:
    r = _git(["status", "--porcelain", "--untracked-files=normal"], repo)
    if r.returncode != 0:
        raise Refused("git status falló en el repositorio de código")
    return [x for x in r.stdout.splitlines() if x.strip()]


def load(file: Path) -> dict:
    try:
        spec = tomllib.loads(file.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise Refused(f"units.toml ilegible: {e}") from None
    run = spec.get("run")
    if not isinstance(run, dict):
        raise Refused("falta la tabla [run]")
    for key in ("name", "state", "command", "output"):
        if key not in run:
            raise Refused(f"[run] necesita {key}")
    cmd = run["command"]
    if not (isinstance(cmd, list) and cmd and all(isinstance(a, str) for a in cmd)):
        raise Refused("[run].command: una lista de palabras (argv, sin shell)")
    if "{unit}" not in " ".join(cmd) or "{output}" not in " ".join(cmd + [run["output"]]):
        raise Refused("[run].command debe usar {unit} y {output}")
    defaults = run.get("vars") or {}
    # `units = [...]` may sit at the top or, written after [run], inside it: TOML puts it there.
    units: list[dict] = [{"id": u, "vars": {}} for u in spec.get("units", []) + run.get("units", [])]
    units += [{"id": u.get("id"), "vars": u.get("vars") or {}} for u in spec.get("unit", [])]
    if not units:
        raise Refused("ninguna unidad: units = [...] o [[unit]]")
    seen = set()
    for u in units:
        if not isinstance(u["id"], str) or not _ID.match(u["id"]):
            raise Refused(f"id de unidad inválido: {u['id']!r}")
        if u["id"] in seen:
            raise Refused(f"unidad repetida: {u['id']}")
        seen.add(u["id"])
        u["vars"] = {**defaults, **u["vars"]}
    repo = repo_of(file)
    state = Path(run["state"])
    state = (state if state.is_absolute() else repo / state).resolve()
    if _inside(state, repo) and _git(["check-ignore", "-q", "--no-index", str(state)], repo).returncode != 0:
        raise Refused(f"{run['state']}: dentro del repositorio debe estar en .gitignore (los resultados no se versionan con el código)")
    timeout = run.get("timeout")
    if timeout is not None and not (isinstance(timeout, (int, float)) and timeout > 0):
        raise Refused("[run].timeout: segundos > 0")
    env = run.get("env") or {}
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
        raise Refused("[run].env: textos")
    tabla = spec.get("tabla")
    if tabla is not None:
        if not (isinstance(tabla, dict) and all(k in tabla for k in ("collected", "command", "output"))):
            raise Refused("[tabla] necesita collected, command y output")
        tcmd = tabla["command"]
        if not (isinstance(tcmd, list) and tcmd and all(isinstance(x, str) for x in tcmd)):
            raise Refused("[tabla].command: una lista de palabras (argv, sin shell)")
    return {"name": str(run["name"]), "repo": repo, "state": state, "command": cmd, "output": run["output"],
            "timeout": timeout, "env": env, "units": units, "file": file.resolve(), "tabla": tabla}


def _inside(p: Path, root: Path) -> bool:
    try:
        p.relative_to(root)
        return True
    except ValueError:
        return False


def _expand(text: str, unit: dict, output: str, state: Path) -> str:
    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key == "unit":
            return unit["id"]
        if key == "output":
            return output
        if key == "state":
            return str(state).replace("\\", "/")
        name = key[4:]
        if name not in unit["vars"]:
            raise Refused(f"unidad {unit['id']}: falta la variable {name!r}")
        return str(unit["vars"][name])
    return _PH.sub(sub, text)


def _out_path(spec: dict, unit: dict) -> Path:
    p = Path(_expand(spec["output"], unit, "", spec["state"]))
    return p if p.is_absolute() else (spec["repo"] / p)


def _ledger(spec: dict) -> Path:
    return spec["state"] / "intentos.jsonl"


def read_attempts(spec: dict) -> list[dict]:
    p = _ledger(spec)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def _append(spec: dict, rec: dict) -> None:
    p = _ledger(spec)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")


def current(spec: dict) -> dict[str, dict]:
    """Per unit: its latest attempt (end, or a start with no end), unless superseded."""
    by_unit: dict[str, dict] = {}
    ends = {r["intento"] for r in read_attempts(spec) if r["linea"] == "end"}
    for r in read_attempts(spec):
        u = r["unidad"]
        if r["linea"] == "start" and r["intento"] not in ends:
            by_unit[u] = {**r, "estado": "interrumpido"}
        elif r["linea"] == "end":
            by_unit[u] = r
        elif r["linea"] == "descarte" and by_unit.get(u, {}).get("intento") == r["intento"]:
            by_unit[u] = {**by_unit[u], "estado": "descartado", "motivo_descarte": r["motivo"]}
    return by_unit


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _next_id(spec: dict) -> str:
    n = max((int(r["intento"][2:]) for r in read_attempts(spec) if r.get("intento", "").startswith("A-")), default=0)
    return f"A-{n + 1:04d}"


def run(spec: dict, *, only: list[str] | None = None, stale: bool = False, force: bool = False,
        max_units: int | None = None) -> dict:
    repo = spec["repo"]
    if dirty(repo):
        raise Refused("el repositorio de código tiene cambios sin commit: cada intento debe poder atribuirse a un commit")
    commit = head(repo)
    units = spec["units"]
    if only:
        unknown = sorted(set(only) - {u["id"] for u in units})
        if unknown:
            raise Refused(f"unidades que no están en units.toml: {unknown}")
        units = [u for u in units if u["id"] in only]
    cur = current(spec)
    todo = []
    for u in units:
        c = cur.get(u["id"])
        ok = c is not None and c.get("estado") == "ok"
        if force or not ok or (stale and c.get("commit") != commit):
            todo.append(u)
    if max_units is not None:
        todo = todo[:max_units]
    done, failed = [], []
    (spec["state"] / "logs").mkdir(parents=True, exist_ok=True)
    env = {**os.environ, **spec["env"]}
    for u in todo:
        aid = _next_id(spec)
        out = _out_path(spec, u)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            out.unlink()  # a stale output must never pass for this attempt's
        argv = [_expand(a, u, str(out).replace("\\", "/"), spec["state"]) for a in spec["command"]]
        log = spec["state"] / "logs" / f"{u['id']}.{aid}.log"
        start = now()
        _append(spec, {"linea": "start", "intento": aid, "unidad": u["id"], "commit": commit, "argv": argv,
                       "inicio": start, "por": TOOL, "run": spec["name"]})
        t0 = time.monotonic()
        estado, code = "ok", None
        with log.open("w", encoding="utf-8", newline="\n") as fh:
            try:
                p = subprocess.run(argv, cwd=repo, env=env, stdout=fh, stderr=subprocess.STDOUT,
                                   timeout=spec["timeout"])
                code = p.returncode
            except subprocess.TimeoutExpired:
                estado = "tiempo_agotado"
            except OSError as e:
                fh.write(f"\n[units.py] no se pudo ejecutar: {e}\n")
                estado, code = "fallido", 127
        if estado == "ok" and code != 0:
            estado = "fallido"
        if estado == "ok" and (not out.exists() or out.stat().st_size == 0):
            estado = "sin_salida"
        if estado == "ok" and dirty(repo):
            estado = "cambio_el_repo"
        rec = {"linea": "end", "intento": aid, "unidad": u["id"], "commit": commit, "inicio": start, "fin": now(),
               "segundos": round(time.monotonic() - t0, 1), "exit_code": code, "estado": estado,
               "salida": str(out).replace("\\", "/") if out.exists() else None,
               "salida_sha256": _sha(out) if out.exists() else None,
               "log": str(log).replace("\\", "/"), "por": TOOL, "run": spec["name"]}
        _append(spec, rec)
        (done if estado == "ok" else failed).append({"unidad": u["id"], "intento": aid, "estado": estado})
        if estado == "cambio_el_repo":
            break  # the next unit would run on code that is no longer the recorded commit
    return {"tool": TOOL, "run": spec["name"], "commit": commit, "ejecutadas": len(done) + len(failed),
            "ok": done, "fallidas": failed, "omitidas": len(units) - len(todo)}


def status(spec: dict) -> dict:
    cur = current(spec)
    commit = head(spec["repo"])
    rows = []
    for u in spec["units"]:
        c = cur.get(u["id"])
        n = sum(1 for r in read_attempts(spec) if r["linea"] == "end" and r["unidad"] == u["id"])
        st = c["estado"] if c else "pendiente"
        rows.append({"unidad": u["id"], "estado": st, "intento": c.get("intento") if c else None,
                     "intentos": n, "commit": c.get("commit") if c else None,
                     "antiguo": bool(c and st == "ok" and c.get("commit") != commit)})
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["estado"]] = counts.get(r["estado"], 0) + 1
    return {"tool": TOOL, "run": spec["name"], "head": commit, "recuento": counts, "unidades": rows}


def supersede(spec: dict, unit: str, reason: str) -> dict:
    if not reason.strip():
        raise Refused("--reason: por qué se aparta el intento")
    c = current(spec).get(unit)
    if c is None or c.get("estado") in ("descartado",):
        raise Refused(f"{unit}: no hay un intento vigente que apartar")
    _append(spec, {"linea": "descarte", "intento": c["intento"], "unidad": unit, "motivo": reason.strip(),
                   "fecha": now(), "por": TOOL})
    return {"tool": TOOL, "unidad": unit, "descartado": c["intento"]}


def collect(spec: dict, out: Path, *, allow_missing: bool = False, mixed_commits: bool = False) -> dict:
    cur = current(spec)
    missing = [u["id"] for u in spec["units"] if cur.get(u["id"], {}).get("estado") != "ok"]
    if missing and not allow_missing:
        return {"tool": TOOL, "ok": False, "faltan": missing}
    use = [u["id"] for u in spec["units"] if u["id"] not in missing]
    commits = sorted({cur[u]["commit"] for u in use})
    if len(commits) > 1 and not mixed_commits:
        raise Refused(f"las unidades corrieron en {len(commits)} commits distintos ({', '.join(c[:10] for c in commits)}): "
                      "repite las antiguas con run --stale, o --mixed-commits")
    header, rows = None, []
    for u in use:
        rec = cur[u]
        p = Path(rec["salida"])
        if not p.exists() or _sha(p) != rec["salida_sha256"]:
            raise Refused(f"{u}: la salida de {rec['intento']} cambió o no está; vuelve a medirla")
        with p.open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            if header is None:
                header = list(reader.fieldnames or [])
            elif list(reader.fieldnames or []) != header:
                raise Refused(f"{u}: su CSV no tiene la misma cabecera que el resto")
            for r in reader:
                rows.append({**r, "_unidad": u, "_intento": rec["intento"], "_commit": rec["commit"]})
    if header is None:
        raise Refused("ninguna unidad con salida")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=header + ["_unidad", "_intento", "_commit"], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(buf.getvalue(), encoding="utf-8", newline="")
    return {"tool": TOOL, "ok": not missing, "out": str(out).replace("\\", "/"), "filas": len(rows),
            "unidades": len(use), "faltan": missing, "commits": commits, "sha256": _sha(out)}


def _state_path(spec: dict, text: str) -> Path:
    p = Path(text.replace("{state}", str(spec["state"]).replace("\\", "/")))
    return p if p.is_absolute() else spec["repo"] / p


def table(spec: dict, *, allow_missing: bool = False) -> dict:
    t = spec.get("tabla")
    if t is None:
        raise Refused("units.toml no tiene [tabla]")
    if dirty(spec["repo"]):
        raise Refused("el repositorio de código tiene cambios sin commit: la tabla debe atribuirse a un commit")
    collected = _state_path(spec, t["collected"])
    output = _state_path(spec, t["output"])
    c = collect(spec, collected, allow_missing=allow_missing)
    if not c["ok"] and not allow_missing:
        return {**c, "tabla": None}
    argv = [a.replace("{collected}", str(collected).replace("\\", "/"))
             .replace("{output}", str(output).replace("\\", "/")) for a in t["command"]]
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    env = {**os.environ, **spec["env"]}
    p = subprocess.run(argv, cwd=spec["repo"], env=env, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0 or not output.exists():
        raise Refused(f"[tabla].command falló (exit {p.returncode}): {(p.stderr or p.stdout).strip()[-400:]}")
    return {"tool": TOOL, "ok": c["ok"], "faltan": c["faltan"], "commit": head(spec["repo"]),
            "collected": str(collected).replace("\\", "/"), "collected_sha256": c["sha256"],
            "output": str(output).replace("\\", "/"), "output_sha256": _sha(output),
            "commits_unidades": c["commits"], "argv": argv}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="units.py", description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=TOOL)
    sub = ap.add_subparsers(dest="mode", required=True)
    for name in ("run", "status", "supersede", "collect", "table"):
        p = sub.add_parser(name)
        p.add_argument("--file", required=True, type=Path)
    sub.choices["run"].add_argument("--only", nargs="+")
    sub.choices["run"].add_argument("--stale", action="store_true")
    sub.choices["run"].add_argument("--force", action="store_true")
    sub.choices["run"].add_argument("--max", type=int, dest="max_units")
    sub.choices["status"].add_argument("--json", action="store_true")
    sub.choices["supersede"].add_argument("--unit", required=True)
    sub.choices["supersede"].add_argument("--reason", required=True)
    sub.choices["collect"].add_argument("--out", required=True, type=Path)
    sub.choices["collect"].add_argument("--allow-missing", action="store_true")
    sub.choices["collect"].add_argument("--mixed-commits", action="store_true")
    sub.choices["table"].add_argument("--allow-missing", action="store_true")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        spec = load(a.file)
        if a.mode == "run":
            r = run(spec, only=a.only, stale=a.stale, force=a.force, max_units=a.max_units)
            print(json.dumps(r, ensure_ascii=False, indent=2))
            return 2 if r["fallidas"] else 0
        if a.mode == "status":
            r = status(spec)
            if a.json:
                print(json.dumps(r, ensure_ascii=False, indent=2))
            else:
                print(f"{r['run']}: " + ", ".join(f"{k} {v}" for k, v in sorted(r["recuento"].items())))
                for x in r["unidades"]:
                    if x["estado"] != "ok" or x["antiguo"]:
                        print(f"  {x['unidad']}: {x['estado']}" + (" (commit antiguo)" if x["antiguo"] else ""))
            return 0
        if a.mode == "supersede":
            print(json.dumps(supersede(spec, a.unit, a.reason), ensure_ascii=False))
            return 0
        if a.mode == "table":
            r = table(spec, allow_missing=a.allow_missing)
            print(json.dumps(r, ensure_ascii=False, indent=2))
            return 0 if r["ok"] else 2
        r = collect(spec, a.out, allow_missing=a.allow_missing, mixed_commits=a.mixed_commits)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0 if r["ok"] else 2
    except Refused as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
