#!/usr/bin/env python3
"""Analysis record writer: the model never writes `E-XXXX.analysis.json` by hand.

`run-experiment` used to type the analysis record (`kairo/analysis@1`) itself. A
typing error in that record (a result entered as a "parameter", runs counted as
programs) then blocked the pitfall audit, and correcting the file by hand looked
like editing the evidence the audit checks. This script removes both problems:

* ``build`` runs the frozen analysis command itself (only the mechanical analysis
  scripts of this folder, no shell), and takes every value from that run and from
  the trace index:
  - ``result`` / ``primary_metric.value`` / ``ci`` from the script's RESULT_JSON;
  - ``parameters_used`` = the numeric options the analysis applied (alpha,
    thresholds, p0, seeds, priors…), all ``chosen_on: frozen``. Data counts
    (x, n…) and choices (direction) are not parameters and go in ``data`` /
    ``options``;
  - ``runs_in_analysis`` and ``cells`` from the trace index (runs whose latest
    entry says ``entered_analysis: true``), counted per traced cell;
  - ``inputs``: sha256 of every data file the command reads and of any
    ``--input`` the caller names (the archived outputs the counts come from).
  What the caller still states is only descriptive: the metric's name, cell,
  estimator and interval, which the audit compares with the frozen text.
* A second ``build`` on an existing record needs ``--reason``. The old record is
  appended unchanged to ``trazas/E-XXXX.analysis.history.jsonl`` (one JSON line
  per superseded revision, with its sha256), and the new one says which revision
  it supersedes and why. Nothing is lost; the audit reports every revision.
* ``verify`` re-runs the recorded command and compares the result, the inputs'
  hashes and the trace-derived fields. `pitfall_audit.py` calls it: a record that
  does not reproduce is crítico.

    analysis_record.py build --experiment <E-XXXX.md> [--index <index.jsonl>]
        --metric-name <text> [--cell key=value ...] [--estimator <text>]
        [--interval-method <text>] [--interval-level <n>]   only as frozen
        [--param name=<number> ...]     frozen constants the code applied (e.g. a validity cap)
        [--input <path> ...]            archived outputs the analysed counts come from
        [--reason <text>]               required when a record already exists
        -- <analysis script>.py <args ...>
    analysis_record.py verify --experiment <E-XXXX.md> [--index <index.jsonl>] [--json]

Paths are stored relative to the experiment note's folder when they are inside the
vault. Exit codes: 0 ok · 3 refused / does not reproduce · 1 error.
Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "traces"))
sys.path.insert(0, str(HERE.parent / "ledger"))
import trace_index  # noqa: E402

__version__ = "1.0.1"
TOOL = f"kairo/analysis_record@{__version__}"
SCHEMA = "kairo/analysis@1"

# script -> (key of the point estimate, key of its CI or None)
SCRIPTS = {
    "one_proportion_test.py": ("p_hat", "ci"),
    "two_proportion_test.py": ("risk_difference", None),
    "bayes_factor_proportions.py": ("risk_difference", None),
    "mean_difference.py": ("effect", "ci"),
    "logistic_contrast.py": ("effect", "ci"),
}
# numeric RESULT_JSON keys that are constants the analysis applied (never data)
PARAM_KEYS = ("alpha", "p0", "min_effect", "floor_effect", "bf_threshold", "prior_a", "prior_b",
              "ridge", "n_boot", "seed")
THRESHOLDS = {"min_effect": "T_apoyo", "floor_effect": "T_refuta", "bf_threshold": "bf_threshold"}
FILE_FLAGS = ("--treatment-file", "--control-file", "--data")


class RecordError(Exception):
    """Refused (exit 3)."""


def sha256_file(path: Path) -> str:
    """sha256 of a file's content; a text file (no NUL byte) is hashed with CRLF read as LF,
    so a git checkout with core.autocrlf does not look like a changed input."""
    data = path.read_bytes()
    if b"\0" not in data:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rel(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _abs(p: str, base: Path) -> Path:
    q = Path(p)
    return q if q.is_absolute() else (base / q)


def _number(s: str):
    try:
        v = float(s)
    except ValueError:
        return None
    return int(v) if v.is_integer() and "." not in s and "e" not in s.lower() else v


def experiment_id(exp_path: Path) -> str:
    sys.path.insert(0, str(HERE.parent / "ledger"))
    from notes import read_note  # noqa: E402
    parsed = read_note(exp_path)
    if parsed is None:
        raise RecordError(f"cannot read experiment note {exp_path}")
    return str(parsed[0].get("id") or exp_path.stem.split(" ")[0])


def run_analysis(argv: list[str], base: Path) -> tuple[dict, str, str]:
    """Run one mechanical analysis script. Returns (RESULT_JSON, stdout, version line)."""
    if not argv:
        raise RecordError("no analysis command after `--`")
    name = Path(argv[0]).name
    if name not in SCRIPTS:
        raise RecordError(f"{name} is not a mechanical analysis script ({', '.join(SCRIPTS)})")
    script = HERE / name
    args = [a for a in argv[1:]]
    if "--json" not in args:
        args.append("--json")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    res = subprocess.run([sys.executable, str(script), *args], cwd=str(base), capture_output=True,
                         text=True, encoding="utf-8", timeout=600, env=env)
    if res.returncode != 0:
        raise RecordError(f"{name} exited {res.returncode}: {(res.stderr or res.stdout).strip()[-400:]}")
    line = next((l for l in res.stdout.splitlines() if l.startswith("RESULT_JSON: ")), None)
    if line is None:
        raise RecordError(f"{name} printed no RESULT_JSON line")
    ver = subprocess.run([sys.executable, str(script), "--version"], capture_output=True, text=True,
                         encoding="utf-8", env=env)
    version = (ver.stdout or ver.stderr).strip().split(" ")[1] if (ver.stdout or ver.stderr).strip() else "?"
    return json.loads(line[len("RESULT_JSON: "):]), res.stdout, f"{name}@{version}"


def split_command(argv: list[str]) -> tuple[dict, dict, list]:
    """argv -> (numeric options, other options, positionals). Flags as written, without `--`."""
    nums, opts, pos = {}, {}, []
    i = 1
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:].replace("-", "_")
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                val = argv[i + 1]
                i += 2
                n = _number(val)
                (nums if n is not None and a not in FILE_FLAGS else opts)[key] = n if n is not None else val
            else:
                opts[key] = True
                i += 1
        else:
            n = _number(a)
            pos.append(n if n is not None else a)
            i += 1
    opts.pop("json", None)
    return nums, opts, pos


def trace_fields(index: Path, eid: str) -> tuple[list[str], dict, int]:
    entries = trace_index.load(index)
    runs = [r for r in trace_index.latest_by_run(entries).values() if r.get("experiment") == eid]
    entered = sorted(r["run_id"] for r in runs if r.get("entered_analysis") is True)
    cells: dict = {}
    for r in runs:
        if r.get("entered_analysis") is True and r.get("outcome") == "completed":
            label = r.get("cell") or "(sin celda)"
            cells.setdefault(label, {"n_completed": 0})["n_completed"] += 1
    return entered, dict(sorted(cells.items())), (entries[-1]["seq"] if entries else -1)


def build_record(exp_path: Path, index: Path, command: list[str], *, metric_name: str, cell: dict,
                 estimator: str | None, interval: dict, extra_params: dict, inputs: list[Path]) -> dict:
    eid = experiment_id(exp_path)
    base = exp_path.resolve().parent
    result, _, script = run_analysis(command, base)
    nums, opts, pos = split_command(command)
    params = {}
    for k in PARAM_KEYS:
        v = nums.get(k, result.get(k))
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            params[k] = {"value": v, "chosen_on": "frozen"}
    for k, v in nums.items():
        if k not in params and k not in ("x", "n", "x1", "n1", "x2", "n2"):
            params[k] = {"value": v, "chosen_on": "frozen"}
    for k, v in extra_params.items():
        params[k] = {"value": v, "chosen_on": "frozen"}
    vkey, cikey = SCRIPTS[Path(command[0]).name]
    pm = {"name": metric_name, "cell": cell, "estimator": estimator or vkey,
          "interval": interval, "thresholds": {THRESHOLDS[k]: params[k]["value"] for k in THRESHOLDS if k in params},
          "value": result.get(vkey), "ci": result.get(cikey) if cikey else None}
    files = {}
    for flag in FILE_FLAGS:
        if flag in command:
            p = _abs(command[command.index(flag) + 1], base)
            files[_rel(p, base)] = sha256_file(p)
    for p in inputs:
        files[_rel(p, base)] = sha256_file(p)
    entered, cells, last_seq = trace_fields(index, eid)
    if not entered:
        raise RecordError(f"no run of {eid} has entered_analysis: true in {index}: settle the trace first "
                          "(trace_index.py end/correct)")
    stored_cmd = [Path(command[0]).name] + [
        _rel(_abs(a, base), base) if i > 0 and command[i] in FILE_FLAGS else a
        for i, a in enumerate(command[1:], start=1)]
    return {
        "schema": SCHEMA, "experiment": eid, "reconstructed": False,
        "generated_by": TOOL, "generated_at": utc_now(),
        "script": script, "command": stored_cmd,
        "primary_metric": pm,
        "runs_in_analysis": entered, "cells": cells,
        "trace": {"index": _rel(index, base), "last_seq": last_seq},
        "parameters_used": params,
        "data": {"positional": pos, **{k: v for k, v in nums.items() if k in ("x", "n", "x1", "n1", "x2", "n2")}},
        "options": opts,
        "result": result,
        "inputs": files,
    }


def record_path(exp_path: Path, eid: str) -> Path:
    return exp_path.resolve().parent / "trazas" / f"{eid}.analysis.json"


def write_record(path: Path, record: dict, reason: str | None) -> dict:
    hist = path.with_name(path.name.replace(".analysis.json", ".analysis.history.jsonl"))
    if path.exists():
        if not reason:
            raise RecordError(f"{path.name} already exists: a new revision needs --reason (the old one is kept "
                              f"in {hist.name})")
        old_bytes = path.read_bytes()
        try:
            old = json.loads(old_bytes.decode("utf-8-sig"))
        except json.JSONDecodeError:
            old = {"unparsable": old_bytes.decode("utf-8", "replace")}
        rev = int(old.get("revision", 1)) if isinstance(old, dict) else 1
        line = {"revision": rev, "sha256": hashlib.sha256(old_bytes).hexdigest(),
                "superseded_at": utc_now(), "reason": reason, "record": old}
        with hist.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
        record["revision"] = rev + 1
        record["supersedes"] = {"revision": rev, "sha256": line["sha256"], "reason": reason,
                                "history": hist.name,
                                "verdict_before": (old.get("result") or {}).get("verdict") if isinstance(old, dict) else None}
    else:
        record["revision"] = 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return record


def verify_record(exp_path: Path, record: dict, index: Path | None = None) -> list[dict]:
    """Problems as {severity, message, kind}. Empty = the record reproduces."""
    out: list[dict] = []
    if not str(record.get("generated_by", "")).startswith("kairo/analysis_record@"):
        return [{"severity": "importante", "kind": "record_hand_written",
                 "message": "the analysis record was not written by analysis_record.py: nothing re-derives it; "
                            "regenerate it with `analysis_record.py build` (the old one is kept)"}]
    base = exp_path.resolve().parent
    for rel, sha in (record.get("inputs") or {}).items():
        p = _abs(rel, base)
        if not p.exists():
            out.append({"severity": "crítico", "kind": "input_missing",
                        "message": f"input {rel} named by the record is missing"})
        elif sha256_file(p) != sha:
            out.append({"severity": "crítico", "kind": "input_changed",
                        "message": f"input {rel} changed since the record was built (sha256 differs)"})
    try:
        result, _, script = run_analysis(list(record.get("command") or []), base)
    except (RecordError, OSError, subprocess.SubprocessError) as exc:
        return out + [{"severity": "crítico", "kind": "command_failed",
                       "message": f"the recorded analysis command does not run: {exc}"}]
    if result != record.get("result"):
        diff = sorted(k for k in set(result) | set(record.get("result") or {})
                      if result.get(k) != (record.get("result") or {}).get(k))
        out.append({"severity": "crítico", "kind": "result_not_reproduced",
                    "message": f"re-running the recorded command gives a different result ({', '.join(diff)})"})
    if script != record.get("script"):
        out.append({"severity": "importante", "kind": "script_version_changed",
                    "message": f"recorded with {record.get('script')}, re-run with {script}"})
    if index is None:
        index = _abs((record.get("trace") or {}).get("index", "trazas/index.jsonl"), base)
    try:
        entered, cells, _ = trace_fields(index, record.get("experiment", ""))
    except trace_index.TraceError as exc:
        return out + [{"severity": "crítico", "kind": "trace_broken", "message": str(exc)}]
    if entered != sorted(record.get("runs_in_analysis") or []) or cells != record.get("cells"):
        out.append({"severity": "importante", "kind": "trace_changed",
                    "message": "the trace index changed after the record was built (runs or cells differ): "
                               "rebuild the record with --reason"})
    return out


def _kv(items: list[str], numeric: bool) -> dict:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise RecordError(f"expected key=value, got {it!r}")
        k, v = it.split("=", 1)
        if numeric:
            n = _number(v)
            if n is None:
                raise RecordError(f"--param {k} must be a number (a non-numeric choice is not a parameter)")
            out[k] = n
        else:
            out[k] = _number(v) if _number(v) is not None else v
    return out


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    command: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, command = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description="Write or verify an experiment's analysis record.")
    ap.add_argument("--version", action="version", version=TOOL)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--experiment", type=Path, required=True)
    b.add_argument("--index", type=Path)
    b.add_argument("--metric-name", required=True)
    b.add_argument("--cell", action="append", default=[])
    b.add_argument("--estimator")
    b.add_argument("--interval-method")
    b.add_argument("--interval-level", type=float)
    b.add_argument("--param", action="append", default=[])
    b.add_argument("--input", action="append", type=Path, default=[])
    b.add_argument("--reason")
    v = sub.add_parser("verify")
    v.add_argument("--experiment", type=Path, required=True)
    v.add_argument("--index", type=Path)
    v.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        eid = experiment_id(args.experiment)
        index = args.index or args.experiment.resolve().parent / "trazas" / "index.jsonl"
        path = record_path(args.experiment, eid)
        if args.cmd == "build":
            interval = {}
            if args.interval_level is not None:
                interval["level"] = (int(args.interval_level) if float(args.interval_level).is_integer()
                                     else args.interval_level)
            if args.interval_method:
                interval["method"] = args.interval_method
            rec = build_record(args.experiment, index, command, metric_name=args.metric_name,
                               cell=_kv(args.cell, False), estimator=args.estimator, interval=interval,
                               extra_params=_kv(args.param, True), inputs=args.input)
            rec = write_record(path, rec, args.reason)
            print(json.dumps({"tool": TOOL, "record": path.as_posix(), "revision": rec["revision"],
                              "verdict": rec["result"].get("verdict"),
                              "runs_in_analysis": len(rec["runs_in_analysis"])}, ensure_ascii=False))
            return 0
        if not path.exists():
            raise RecordError(f"no analysis record at {path}")
        rec = json.loads(path.read_text(encoding="utf-8-sig"))
        problems = verify_record(args.experiment, rec, args.index)
        rep = {"tool": TOOL, "record": path.as_posix(), "problems": problems,
               "reproduces": not any(p["severity"] == "crítico" for p in problems)}
        print(json.dumps(rep, ensure_ascii=False, indent=2) if args.json else
              ("OK: the record reproduces" if not problems else
               "\n".join(f"{p['severity']}: {p['message']}" for p in problems)))
        return 0 if rep["reproduces"] else 3
    except (RecordError, trace_index.TraceError) as exc:
        print(json.dumps({"tool": TOOL, "refused": str(exc)}, ensure_ascii=False))
        return 3
    except (OSError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"tool": TOOL, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
