#!/usr/bin/env python3
"""Tabulate a decision rule over every possible outcome before it is frozen.

A plan or a «¿qué sigue?» candidate writes its decision rule as branches over the
counts it will observe. This script enumerates every outcome in the declared ranges,
computes the interval the rule mentions, and reports, mechanically:

* `huecos`: outcomes no branch covers;
* `solapes`: outcomes two branches cover (unless `"orden": "primera"`, first match wins);
* `inalcanzables`: branches no allowed outcome reaches;
* `prediccion`: the branch the predicted outcome lands in, and whether it is `espera`.

    decision_rules.py check --rules <rules.json> [--json]

rules.json:

    {"variables": {"k": [0, 10], "n": [36, 40], "disc": [0, 3]},
     "restricciones": ["k <= n"],                      # optional; also what is already known
     "intervalo": {"metodo": "wilson" | "clopper", "conf": 0.95, "k": "k", "n": "n"},
     "orden": "todas" | "primera",                      # default "todas": branches must not overlap
     "ramas": [{"id": "R1", "si": "hi < 0.10"}, {"id": "R2", "si": "lo >= 0.05 and disc == 0"}, ...],
     "prediccion": {"k": 4, "n": 40, "disc": 0}, "espera": "R2"}

Conditions use the variables, `lo`, `hi` and `p` (k/n) of the interval, numbers,
`and or not`, comparisons, `+ - * /`, `min max abs`. Nothing else is evaluated.

Exit codes: 0 the rule is exclusive, exhaustive, every branch is reachable and the
prediction lands where it should · 4 any of those fails (the report says which) ·
3 refused (malformed rules) · 1 error. Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import itertools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from estimate import wilson  # noqa: E402
from one_proportion_test import clopper_pearson  # noqa: E402

__version__ = "1.0.0"
TOOL = f"kairo/decision_rules@{__version__}"
MAX_POINTS = 200_000


class Refused(Exception):
    pass


_OPS = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.UAdd,
        ast.Compare, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.BinOp, ast.Add,
        ast.Sub, ast.Mult, ast.Div, ast.Name, ast.Load, ast.Constant, ast.Call)
_FUNCS = {"min": min, "max": max, "abs": abs}


def compile_condition(text: str, names: set[str]):
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as e:
        raise Refused(f"condición ilegible {text!r}: {e.msg}") from None
    for node in ast.walk(tree):
        if not isinstance(node, _OPS):
            raise Refused(f"condición {text!r}: {type(node).__name__} no está permitido")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)) or \
                isinstance(node, ast.Constant) and isinstance(node.value, bool):
            raise Refused(f"condición {text!r}: solo números")
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in _FUNCS):
            raise Refused(f"condición {text!r}: solo min, max y abs")
        if isinstance(node, ast.Name) and node.id not in names and node.id not in _FUNCS:
            raise Refused(f"condición {text!r}: {node.id!r} no es una variable declarada ni lo/hi/p")
    code = compile(tree, "<regla>", "eval")
    return lambda env: bool(eval(code, {"__builtins__": {}, **_FUNCS}, env))  # noqa: S307


def load(rules: dict):
    variables = rules.get("variables")
    if not isinstance(variables, dict) or not variables:
        raise Refused("variables: un objeto {nombre: [mínimo, máximo]}")
    ranges = {}
    for name, rng in variables.items():
        if not (isinstance(rng, list) and len(rng) == 2 and all(isinstance(x, int) for x in rng) and rng[0] <= rng[1]):
            raise Refused(f"variables.{name}: [mínimo, máximo] enteros")
        if name in ("lo", "hi", "p"):
            raise Refused(f"variables.{name}: nombre reservado")
        ranges[name] = range(rng[0], rng[1] + 1)
    total = 1
    for r in ranges.values():
        total *= len(r)
    if total > MAX_POINTS:
        raise Refused(f"{total} resultados: reduce los rangos (máximo {MAX_POINTS})")
    iv = rules.get("intervalo")
    names = set(ranges)
    if iv is not None:
        if iv.get("metodo") not in ("wilson", "clopper"):
            raise Refused("intervalo.metodo: wilson o clopper")
        if iv.get("k") not in ranges or iv.get("n") not in ranges:
            raise Refused("intervalo.k e intervalo.n deben nombrar variables declaradas")
        conf = float(iv.get("conf", 0.95))
        if not 0 < conf < 1:
            raise Refused("intervalo.conf entre 0 y 1")
        names |= {"lo", "hi", "p"}
    ramas = rules.get("ramas")
    if not isinstance(ramas, list) or not ramas:
        raise Refused("ramas: una lista [{id, si}]")
    branches = []
    for b in ramas:
        if not isinstance(b, dict) or not b.get("id") or not isinstance(b.get("si"), str):
            raise Refused("cada rama: {\"id\": …, \"si\": \"condición\"}")
        branches.append((str(b["id"]), compile_condition(b["si"], names)))
    if len({b[0] for b in branches}) != len(branches):
        raise Refused("ids de rama repetidos")
    restr = [compile_condition(c, names) for c in rules.get("restricciones", [])]
    orden = rules.get("orden", "todas")
    if orden not in ("todas", "primera"):
        raise Refused("orden: todas o primera")
    return ranges, iv, branches, restr, orden


_CACHE: dict = {}


def _interval(method: str, k: int, n: int, conf: float) -> tuple[float, float]:
    key = (method, k, n, conf)
    if key not in _CACHE:
        _CACHE[key] = wilson(k, n, conf) if method == "wilson" else clopper_pearson(k, n, 1 - conf)
    return _CACHE[key]


def _env(point: dict, iv: dict | None) -> dict:
    env = dict(point)
    if iv is not None:
        k, n = point[iv["k"]], point[iv["n"]]
        conf = float(iv.get("conf", 0.95))
        if n <= 0 or k < 0 or k > n:
            env.update(lo=0.0, hi=1.0, p=0.0, _invalid=True)
            return env
        lo, hi = _interval(iv["metodo"], k, n, conf)
        env.update(lo=lo, hi=hi, p=k / n)
    return env


def check(rules: dict) -> dict:
    ranges, iv, branches, restr, orden = load(rules)
    names = list(ranges)
    gaps, overlaps, reached = [], [], {b[0]: 0 for b in branches}
    n_points = 0
    for values in itertools.product(*ranges.values()):
        point = dict(zip(names, values))
        env = _env(point, iv)
        if env.pop("_invalid", False) or not all(r(env) for r in restr):
            continue
        n_points += 1
        hits = [bid for bid, f in branches if f(env)]
        if orden == "primera":
            hits = hits[:1]
        if not hits:
            gaps.append(point)
        elif len(hits) > 1:
            overlaps.append({**point, "ramas": hits})
        for h in hits:
            reached[h] += 1
    out = {"tool": TOOL, "resultados": n_points, "orden": orden,
           "por_rama": reached, "huecos": gaps[:50], "n_huecos": len(gaps),
           "solapes": overlaps[:50], "n_solapes": len(overlaps),
           "inalcanzables": [b for b, c in reached.items() if c == 0]}
    pred = rules.get("prediccion")
    if pred is not None:
        if set(pred) != set(names):
            raise Refused(f"prediccion debe dar un valor a cada variable: {names}")
        env = _env(pred, iv)
        invalid = env.pop("_invalid", False)
        hits = [] if invalid else [bid for bid, f in branches if f(env)]
        if orden == "primera":
            hits = hits[:1]
        out["prediccion"] = {"resultado": pred, "ramas": hits,
                             **({"lo": env["lo"], "hi": env["hi"]} if iv is not None and not invalid else {})}
        if rules.get("espera") is not None:
            out["prediccion"]["espera"] = rules["espera"]
            out["prediccion"]["cae_donde_espera"] = hits == [rules["espera"]]
    problems = []
    if gaps:
        problems.append(f"{len(gaps)} resultados sin rama")
    if overlaps:
        problems.append(f"{len(overlaps)} resultados en más de una rama")
    if out["inalcanzables"]:
        problems.append("ramas inalcanzables: " + ", ".join(out["inalcanzables"]))
    p = out.get("prediccion")
    if p is not None and "espera" in p and not p["cae_donde_espera"]:
        problems.append(f"la predicción cae en {p['ramas'] or 'ninguna rama'}, no en {p['espera']}")
    out["ok"] = not problems
    out["problemas"] = problems
    return out


def text_report(r: dict) -> str:
    lines = [f"{r['resultados']} resultados posibles; " + ("regla correcta" if r["ok"] else "PROBLEMAS: " + "; ".join(r["problemas"]))]
    for b, c in r["por_rama"].items():
        lines.append(f"  {b}: {c} resultados")
    for g in r["huecos"][:10]:
        lines.append(f"  sin rama: {g}")
    for o in r["solapes"][:10]:
        lines.append(f"  solape: {o}")
    if "prediccion" in r:
        p = r["prediccion"]
        iv = f" (IC {p['lo']:.4f}–{p['hi']:.4f})" if "lo" in p else ""
        lines.append(f"  predicción {p['resultado']}{iv} → {p['ramas'] or 'ninguna rama'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="decision_rules.py", description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=TOOL)
    sub = ap.add_subparsers(dest="mode", required=True)
    c = sub.add_parser("check")
    c.add_argument("--rules", required=True, type=Path)
    c.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        rules = json.loads(a.rules.read_text(encoding="utf-8-sig"))
        r = check(rules)
    except Refused as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 3
    except (OSError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else text_report(r))
    return 0 if r["ok"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
