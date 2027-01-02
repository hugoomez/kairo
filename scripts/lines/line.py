#!/usr/bin/env python3
"""Research lines (líneas de investigación) and their findings ledger.

A line is a research direction above projects: `Lineas/L-XXXX.md` (vault-wide ids)
fed by one or more projects. Its findings ledger, `Lineas/L-XXXX.hallazgos.jsonl`,
is written only by `harvest`, from objects that are already settled:

* a hypothesis in a terminal status (apoyada / refutada / inconclusa /
  evidencia_mixta), one finding per adjudicating experiment, its figures copied
  from the experiment's analysis record (`trazas/E-XXXX.analysis.json`);
* a study question in its design's publishable state, its figures copied from the
  `estimate-json` block of its `## Resultado`. A pilot (a design with
  `citable = false`) is a finding too, solidity 2 and labelled «piloto, no citable»;
* a claim (`Claims/C-XXXX.md`) that is probado, refutado or fallido;
* an exploration (`Exploraciones/X-XXXX *.md`, from `templates/exploration-template.md`)
  with `status: cerrada`: reading code, documentation, trackers or already-seen
  data. Its `## Hallazgo` is model-written, so it is always solidity 1 and
  labelled «exploratorio».

Inconclusive and negative results are findings too. The model never types a
finding or a figure: `harvest` is idempotent (an unchanged source adds nothing)
and a source that changed adds a new entry that `supersedes` the old one.
Solidity (1–4) is computed by the rules in `solidity()`.

    line.py new      --vault <v> --title <text> [--project PROJ-XXX ...] [--direction <text>] [--why <text>]
    line.py link     --vault <v> --line L-XXXX --project PROJ-XXX
    line.py harvest  --vault <v> --line L-XXXX [--json]
    line.py show     --vault <v> --line L-XXXX [--json]     current findings, newest first
    line.py packet   --vault <v> --line L-XXXX --out <file> the «¿qué sigue?» packet (kairo:line)
    line.py set-next --vault <v> --line L-XXXX --file <md>  writes ## Qué sigue (model-written, labelled)
    line.py list     --vault <v>
    line.py explore  --vault <v> --project PROJ-XXX --title <text> [--line L-XXXX]
                     a new X-XXXX exploration note (vault-wide ids) from the template
    line.py paper    --vault <v> --line L-XXXX --project PROJ-XXX --thread <t> --title <text>
                     [--venue V] [--design D] [--lang es|en]
                     paper mode: opens the project's manuscript plan (manuscript.py init) and binds
                     every citable current finding of the line (solidity >= 3; never a pilot or an
                     exploration), listing what stays out and why. Writes no prose.

Never moves the status of any object. Exit codes: 0 ok · 3 refused · 1 error.
Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ledger"))
sys.path.insert(0, str(HERE.parent / "security"))
import project_scan as ps  # noqa: E402
from notes import read_note, section  # noqa: E402

__version__ = "1.4.0"
TOOL = f"kairo/line@{__version__}"
SCHEMA = "kairo/hallazgo@1"
TERMINAL_H = ("apoyada", "refutada", "inconclusa", "evidencia_mixta")
CLAIM_DONE = ("probado", "refutado", "fallido")
STATES = ("activa", "en_pausa", "cerrada")
BEGIN, END = "<!-- kairo:hallazgos -->", "<!-- /kairo:hallazgos -->"
NEXT_BEGIN, NEXT_END = "<!-- kairo:que-sigue -->", "<!-- /kairo:que-sigue -->"
_LINE = re.compile(r"^L-\d{4}$")
_PROJ = re.compile(r"^PROJ-\d{3,4}$")


class Refused(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def lines_dir(vault: Path) -> Path:
    return vault / "Lineas"


def line_path(vault: Path, lid: str) -> Path:
    if not _LINE.match(lid):
        raise Refused(f"{lid!r} is not a line id (L-XXXX)")
    p = lines_dir(vault) / f"{lid}.md"
    if not p.exists():
        raise Refused(f"no line {lid} in {lines_dir(vault)}")
    return p


def ledger_path(vault: Path, lid: str) -> Path:
    return lines_dir(vault) / f"{lid}.hallazgos.jsonl"


def next_id(vault: Path) -> str:
    nums = [int(m.group(1)) for p in lines_dir(vault).glob("L-*.md") if (m := re.match(r"L-(\d{4})\.md$", p.name))]
    return f"L-{(max(nums) + 1) if nums else 1:04d}"


def projects_of(fm: dict) -> list[str]:
    """The line's `proyectos:` list (PROJ-XXX ids; notes.as_list only knows four-digit ids)."""
    v = fm.get("proyectos")
    raw = v if isinstance(v, list) else ([v] if isinstance(v, str) else [])
    return [x for item in raw for x in re.findall(r"PROJ-\d{3,4}", str(item))]


def _yaml(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


# ---------------------------------------------------------------------------
# The line note
# ---------------------------------------------------------------------------

def read_line(vault: Path, lid: str) -> tuple[dict, str, Path]:
    p = line_path(vault, lid)
    parsed = read_note(p)
    if parsed is None:
        raise Refused(f"{p.name}: no frontmatter")
    return parsed[0], parsed[1], p


def new(vault: Path, title: str, projects: list[str], direction: str | None, why: str | None,
        today: str | None = None) -> Path:
    if not title.strip():
        raise Refused("a line needs a title")
    for pr in projects:
        if not _PROJ.match(pr):
            raise Refused(f"{pr!r} is not a project id (PROJ-XXX)")
        _project_dir(vault, pr)
    lid = next_id(vault)
    day = today or datetime.now(timezone.utc).date().isoformat()
    text = "\n".join([
        "---", f"id: {lid}", f"titulo: {_yaml(title.strip())}", "estado: activa",
        f"proyectos: [{', '.join(projects)}]", f"created: {day}", "---", "",
        f"# {title.strip()}", "",
        "## Dirección", "", (direction or "<qué se quiere entender, sin plazo ni conferencia>").strip(), "",
        "## Por qué importa", "", (why or "<qué cambiaría saberlo>").strip(), "",
        "## Hallazgos", "", "*Generado por `line.py harvest`; no se edita a mano.*", "", BEGIN, "(ninguno todavía)",
        END, "",
        "## Qué sigue", "", NEXT_BEGIN, "(sin evaluar: kairo:line)", NEXT_END, "",
    ])
    p = lines_dir(vault) / f"{lid}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def _set_projects(p: Path, projects: list[str]) -> None:
    raw = p.read_text(encoding="utf-8-sig")
    nl = "\r\n" if "\r\n" in raw else "\n"
    new_line = f"proyectos: [{', '.join(projects)}]"
    out, n = re.subn(r"(?m)^proyectos:.*$", new_line, raw.replace("\r\n", "\n"), count=1)
    if not n:
        raise Refused(f"{p.name}: no `proyectos:` field")
    p.write_text(out.replace("\n", nl), encoding="utf-8", newline="")


def link(vault: Path, lid: str, project: str) -> list[str]:
    if not _PROJ.match(project):
        raise Refused(f"{project!r} is not a project id (PROJ-XXX)")
    _project_dir(vault, project)
    fm, _, p = read_line(vault, lid)
    projects = projects_of(fm)
    if project not in projects:
        projects.append(project)
        _set_projects(p, projects)
    return projects


def _project_dir(vault: Path, project: str) -> Path:
    try:
        return ps.resolve_project(vault, project)[0]
    except ps.InputError as exc:
        raise Refused(str(exc)) from exc


def _replace_block(p: Path, begin: str, end: str, content: str) -> None:
    raw = p.read_text(encoding="utf-8-sig")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    i, j = text.find(begin), text.find(end)
    if i < 0 or j < i:
        raise Refused(f"{p.name}: the generated block markers {begin} … {end} are missing")
    text = text[:i + len(begin)] + "\n" + content.strip("\n") + "\n" + text[j:]
    p.write_text(text.replace("\n", nl), encoding="utf-8", newline="")


# ---------------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------------

def _sha(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _flag(fm: dict) -> bool:
    return str(fm.get("needs_human_review", "")).strip().lower() == "true"


def solidity(kind: str, state: str, *, record: dict | None = None, review: bool = False,
             signed: bool = False) -> tuple[int, list[str]]:
    """(1–4, reasons). The rules of the design doc, in one place."""
    if review:
        return 1, ["la fuente tiene needs_human_review: true (pendiente de revisión humana)"]
    if kind == "experimento":
        if state == "apoyada":
            return 4, ["hipótesis apoyada: dos experimentos independientes y verificación limpia"]
        generated = bool(record) and str(record.get("generated_by", "")).startswith("kairo/analysis_record@")
        if generated:
            return 3, [f"un experimento confirmatorio válido ({state}); registro de análisis generado"]
        return 2, [f"un experimento ({state}); registro de análisis escrito a mano o ausente"]
    if kind == "medicion":
        return 3, [f"medición en su estado publicable ({state})"]
    if kind == "piloto":
        return 2, [f"piloto {state}: medido y reproducible, con plan sin congelar; no citable"]
    if kind == "demostracion":
        return (4, ["lema o teorema probado con firma del investigador"]) if signed and state == "probado" \
            else (2, [f"lema o teorema {state} sin firma registrada"])
    return 2, [f"resultado {state} (peldaño, resultado intermedio o linaje)"]


def _experiment_paths(pdir: Path) -> dict[str, Path]:
    out = {}
    for p in sorted((pdir / "Experimentos").glob("E-*.md")):
        out[p.stem.split(" ")[0]] = p
    return out


def _from_hypotheses(vault: Path, pdir: Path, pid: str) -> list[dict]:
    hyps, _ = ps.hypotheses(pdir)
    exps = _experiment_paths(pdir)
    out = []
    for h in hyps:
        if h["status"] not in TERMINAL_H:
            continue
        hfm = read_note(h["path"])[0]
        for eid in h["history_experiments"] or h["linked_experiment"]:
            ep = exps.get(eid)
            rec_path = (ep.parent / "trazas" / f"{eid}.analysis.json") if ep else None
            record = None
            if rec_path and rec_path.exists():
                try:
                    record = json.loads(rec_path.read_text(encoding="utf-8-sig"))
                except json.JSONDecodeError:
                    record = None
            res = (record or {}).get("result") or {}
            pm = (record or {}).get("primary_metric") or {}
            cifras = {k: res[k] for k in ("p_hat", "effect", "risk_difference", "ci", "p_value", "se", "bf10",
                                           "x", "n", "x1", "n1", "x2", "n2", "verdict") if k in res}
            if pm.get("value") is not None:
                cifras["valor"] = pm["value"]
            if pm.get("ci") is not None:
                cifras["ic"] = pm["ci"]
            sol, why = solidity("experimento", h["status"], record=record, review=_flag(hfm))
            metric = pm.get("name") or "métrica primaria"
            fig = ""
            if "valor" in cifras:
                fig = f"{metric} = {cifras['valor']}"
                if isinstance(cifras.get("ic"), list) and len(cifras["ic"]) == 2:
                    fig += f" (IC {cifras['ic'][0]:.3g}–{cifras['ic'][1]:.3g})"
                if "p_value" in cifras:
                    fig += f", p = {cifras['p_value']:.3g}"
            out.append({
                "tipo": "experimento", "proyecto": pid,
                "fuente": {"id": h["id"], "experimento": eid, "ruta": _rel(vault, h["path"]),
                           "registro": _rel(vault, rec_path) if record else None},
                "estado_fuente": h["status"], "cifras": cifras,
                "resumen": f"{h['id']} {h['status']} por {eid}" + (f": {fig}" if fig else "")
                           + (f". Afirmación: {h['claim']}" if h["claim"] else ""),
                "solidez": sol, "motivos": why,
                "clave": f"{h['id']}|{eid}|{h['status']}|{_sha(rec_path) if record else '-'}",
            })
    return out


def _from_questions(vault: Path, pdir: Path, pid: str) -> list[dict]:
    try:
        import designs as dz
        import study_gates as sg
    except ImportError:
        return []
    out = []
    for d in dz.load().values():
        folder, pub = d.get("folder"), d.get("publishable")
        if not folder or not pub:
            continue
        pilot = d.get("citable", True) is False
        for p in sorted((pdir / folder).glob(f"{d['prefix']}-*.md")):
            parsed = read_note(p)
            if parsed is None:
                continue
            fm, body = parsed
            state = str(fm.get("status", ""))
            if state != pub:
                continue
            est, _ = sg._stored_estimate(p)
            qid = str(fm.get("id") or p.stem.split(" ")[0])
            sol, why = solidity("piloto" if pilot else "medicion", state, review=_flag(fm))
            pregunta = ps.first_text(section(body, "Pregunta"))
            out.append({
                "tipo": "piloto" if pilot else "medicion", "proyecto": pid,
                "fuente": {"id": qid, "ruta": _rel(vault, p)},
                "estado_fuente": state, "cifras": est or {},
                "resumen": f"{qid} {state}" + (" (piloto, no citable)" if pilot else "")
                           + (f": {pregunta}" if pregunta else ""),
                "solidez": sol, "motivos": why,
                "clave": f"{qid}|{state}|{hashlib.sha256(json.dumps(est or {}, sort_keys=True).encode()).hexdigest()}",
            })
    return out


def _from_claims(vault: Path, pdir: Path, pid: str) -> list[dict]:
    out = []
    for p in sorted((pdir / "Claims").glob("C-*.md")):
        parsed = read_note(p)
        if parsed is None:
            continue
        fm, body = parsed
        state = str(fm.get("status", ""))
        if state not in CLAIM_DONE:
            continue
        kind = str(fm.get("kind", ""))
        cid = str(fm.get("id") or p.stem.split(" ")[0])
        tipo = "demostracion" if kind in ("lema", "teorema") else "resultado"
        signed = "signoffs:" in p.read_text(encoding="utf-8-sig") and "sha256:" in p.read_text(encoding="utf-8-sig")
        sol, why = solidity(tipo, state, review=_flag(fm), signed=signed)
        enunciado = ps.first_text(section(body, "Enunciado") or section(body, "Resultado"))
        out.append({
            "tipo": tipo, "proyecto": pid, "fuente": {"id": cid, "ruta": _rel(vault, p), "kind": kind},
            "estado_fuente": state, "cifras": {},
            "resumen": f"{cid} ({kind}) {state}" + (f": {enunciado}" if enunciado else ""),
            "solidez": sol, "motivos": why, "clave": f"{cid}|{state}|{_sha(p)}",
        })
    return out


_X = re.compile(r"^(X-\d{4})\b")
PLACEHOLDER = re.compile(r"^<.*>$", re.S)


def _exploration_notes(vault: Path) -> list[Path]:
    return sorted(p for p in vault.glob("Projects/*/Exploraciones/X-*.md") if _X.match(p.name))


def next_exploration_id(vault: Path) -> str:
    nums = [int(_X.match(p.name).group(1)[2:]) for p in _exploration_notes(vault)]
    return f"X-{(max(nums) + 1) if nums else 1:04d}"


def _slug(text: str) -> str:
    s = re.sub(r"[^\w]+", "-", text.strip().lower(), flags=re.U).strip("-")
    return s[:60] or "exploracion"


def explore(vault: Path, project: str, title: str, lid: str | None = None,
            today: str | None = None) -> tuple[str, Path]:
    if not title.strip():
        raise Refused("an exploration needs a title")
    if not _PROJ.match(project):
        raise Refused(f"{project!r} is not a project id (PROJ-XXX)")
    pdir = _project_dir(vault, project)
    if lid is not None:
        read_line(vault, lid)
    tpl = (HERE.parent.parent / "templates" / "exploration-template.md").read_text(encoding="utf-8")
    xid = next_exploration_id(vault)
    day = today or datetime.now(timezone.utc).date().isoformat()
    text = (tpl.replace("id: X-XXXX", f"id: {xid}").replace("project: PROJ-XXX", f"project: {project}")
               .replace("created: YYYY-MM-DD", f"created: {day}").replace("# <título>", f"# {xid} — {title.strip()}"))
    text = text.replace("linea: L-XXXX", f"linea: {lid}" if lid else "linea: null")
    p = pdir / "Exploraciones" / f"{xid} {_slug(title)}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return xid, p


def _from_explorations(vault: Path, pdir: Path, pid: str) -> list[dict]:
    out = []
    for p in sorted((pdir / "Exploraciones").glob("X-*.md")):
        parsed = read_note(p)
        if parsed is None:
            continue
        fm, body = parsed
        if str(fm.get("status", "")) != "cerrada":
            continue
        xid = str(fm.get("id") or p.stem.split(" ")[0])
        hallazgo = " ".join(section(body, "Hallazgo").split())
        if not hallazgo or PLACEHOLDER.match(hallazgo):
            raise Refused(f"{xid}: status cerrada but its ## Hallazgo is empty or still the placeholder")
        if len(hallazgo) > 600:
            hallazgo = hallazgo[:599].rstrip() + "…"
        resumen = f"{xid} (exploratorio, escrito por un modelo): {hallazgo}"
        out.append({
            "tipo": "exploracion", "proyecto": pid, "fuente": {"id": xid, "ruta": _rel(vault, p)},
            "estado_fuente": "cerrada", "cifras": {},
            "resumen": resumen,
            "solidez": 1,
            "motivos": ["exploración: lectura escrita por un modelo, no adjudicada ni verificada; "
                        "citable solo etiquetada «exploratorio»"],
            "clave": f"{xid}|cerrada|{_sha(p)}|{hashlib.sha256(resumen.encode()).hexdigest()[:16]}",
        })
    return out


def _rel(vault: Path, p: Path | None) -> str | None:
    if p is None:
        return None
    try:
        return p.resolve().relative_to(vault.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def read_ledger(vault: Path, lid: str) -> list[dict]:
    p = ledger_path(vault, lid)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def current(entries: list[dict]) -> list[dict]:
    gone = {e["supersedes"] for e in entries if e.get("supersedes")}
    return [e for e in entries if e["id"] not in gone]


def harvest(vault: Path, lid: str) -> dict:
    fm, _, lpath = read_line(vault, lid)
    entries = read_ledger(vault, lid)
    by_source = {}
    for e in current(entries):
        by_source[_source_key(e)] = e
    keys = {e["clave"] for e in entries}
    added, superseded = [], []
    n = max((int(e["id"][2:]) for e in entries), default=0)
    found = []
    for pid in projects_of(fm):
        pdir = _project_dir(vault, pid)
        found += _from_hypotheses(vault, pdir, pid) + _from_questions(vault, pdir, pid) + _from_claims(vault, pdir, pid)
        found += _from_explorations(vault, pdir, pid)
    lp = ledger_path(vault, lid)
    with lp.open("a", encoding="utf-8", newline="\n") as fh:
        for f in found:
            if f["clave"] in keys:
                continue
            n += 1
            prev = by_source.get(_source_key(f))
            entry = {"schema": SCHEMA, "id": f"F-{n:04d}", "linea": lid, "registrado": utc_now(),
                     "por": TOOL, **f}
            if prev:
                entry["supersedes"] = prev["id"]
                superseded.append(prev["id"])
            fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
            added.append(entry["id"])
            keys.add(f["clave"])
    render(vault, lid, lpath)
    return {"tool": TOOL, "line": lid, "added": added, "superseded": superseded,
            "current": len(current(read_ledger(vault, lid)))}


def _source_key(e: dict) -> str:
    src = e.get("fuente") or {}
    return f"{e.get('tipo')}|{src.get('id')}|{src.get('experimento', '')}"


def render(vault: Path, lid: str, lpath: Path | None = None) -> None:
    lpath = lpath or line_path(vault, lid)
    cur = sorted(current(read_ledger(vault, lid)), key=lambda e: (-e["solidez"], e["id"]))
    if not cur:
        body = "(ninguno todavía)"
    else:
        rows = ["| id | tipo | solidez | hallazgo | fuente |", "|----|------|---------|----------|--------|"]
        for e in cur:
            src = e["fuente"]
            ref = src["id"] + (f" / {src['experimento']}" if src.get("experimento") else "")
            rows.append(f"| {e['id']} | {e['tipo']} | {e['solidez']} | {e['resumen'].replace('|', '/')} | "
                        f"{e['proyecto']} {ref} |")
        body = "\n".join(rows)
    _replace_block(lpath, BEGIN, END, body)


# ---------------------------------------------------------------------------
# «¿Qué sigue?»
# ---------------------------------------------------------------------------

def sota_gap_titles(pdir: Path) -> list[str]:
    """The bold titles of the numbered gaps in Estado-del-arte.md «Huecos identificados»
    (titles only: the bullets under them cite paper text and stay out of the packet)."""
    p = pdir / "Estado-del-arte.md"
    if not p.is_file():
        return []
    text = p.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    m = re.search(r"^## (?:\d+\.\s*)?Huecos identificados\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return []
    out = []
    for g in re.finditer(r"^([0-9]+|[IVXLC]+)\.\s+\*\*(.+?)\*\*", m.group(1), re.M):
        out.append(f"{g.group(1)}. {g.group(2).strip().rstrip('.')}")
    return out


SOURCE_SECTIONS = {
    "hipotesis": ("Claim",),
    "experimento": ("Resultado", "Enmiendas"),
    "exploracion": ("Pregunta", "Método", "Hallazgo", "Evidencia", "Límites"),
    "medicion": ("Pregunta", "Población y marco", "Resultado"),
    "piloto": ("Pregunta", "Población y marco", "Resultado"),
    "claim": ("Enunciado", "Resultado"),
}
SECTION_CAP = 4000
# From a question's linked plan: what each estimand is and what the result decides.
PLAN_SECTIONS = ("Estimandos", "Inclusión y exclusión", "Decisión")
_EST_BLOCK = re.compile(r"```estimate-json\n.*?```\n?", re.S)


def _clip(text: str, cap: int = SECTION_CAP) -> str:
    text = text.strip()
    return text if len(text) <= cap else text[:cap].rstrip() + "\n[… recortado]"


def _sections(path: Path | None, names: tuple[str, ...], prefix: str = "") -> list[str]:
    if path is None or not path.exists():
        return []
    parsed = read_note(path)
    if parsed is None:
        return []
    out = []
    for name in names:
        body = section(parsed[1], name).strip()
        if name == "Resultado":
            # The figures are already in the table above it; the raw block only eats the cap.
            body = _EST_BLOCK.sub("(bloque estimate-json omitido: las cifras son las de la tabla)\n", body).strip()
        if body:
            out += [f"#### {prefix}{name}", _clip(body), ""]
    return out


def _plan_sections(vault: Path, qpath: Path | None) -> list[str]:
    parsed = read_note(qpath) if qpath is not None and qpath.exists() else None
    plan_id = str((parsed[0] if parsed else {}).get("linked_plan") or "").strip()
    if not plan_id:
        return []
    try:
        import study_gates as sg
        ppath, _ = sg.find_plan(vault, plan_id)
    except (ImportError, Exception):  # noqa: BLE001 - a missing plan only shortens the packet
        ppath = None
    return _sections(ppath, PLAN_SECTIONS, prefix=f"Plan {plan_id} · ") if ppath else []


def _source_detail(vault: Path, e: dict) -> list[str]:
    """The settled source's own sections (never a paper's text): what the critic needs to judge a step."""
    src = e.get("fuente") or {}
    path = vault / src["ruta"] if src.get("ruta") else None
    out = [f"### {e['id']} — {src.get('id', '?')}"]
    if e["tipo"] == "experimento":
        out += _sections(path, SOURCE_SECTIONS["hipotesis"])
        eid = src.get("experimento")
        if path is not None and eid:
            exps = _experiment_paths(path.parent.parent)
            out += [f"#### Experimento {eid}"] + _sections(exps.get(eid), SOURCE_SECTIONS["experimento"])
    elif e["tipo"] in SOURCE_SECTIONS:
        out += _sections(path, SOURCE_SECTIONS[e["tipo"]])
        if e["tipo"] in ("medicion", "piloto"):
            out += _plan_sections(vault, path)
    else:
        out += _sections(path, SOURCE_SECTIONS["claim"])
    return out


def packet(vault: Path, lid: str) -> str:
    fm, body, _ = read_line(vault, lid)
    out = [f"# Paquete «¿qué sigue?» — {lid}: {fm.get('titulo', '')}", "",
           "## Dirección", section(body, "Dirección").strip(), "",
           "## Por qué importa", section(body, "Por qué importa").strip(), "",
           "## Hallazgos actuales (generados; solidez 1–4)"]
    cur = current(read_ledger(vault, lid))
    out += [f"- {e['id']} [{e['tipo']}, solidez {e['solidez']}] {e['resumen']}" for e in cur] or ["- (ninguno)"]
    if cur:
        out += ["", "## Fuentes de los hallazgos",
                "*Secciones de la nota de origen de cada hallazgo, tal como están en el vault "
                f"(recortadas a {SECTION_CAP} caracteres por sección).*", ""]
        for e in cur:
            out += _source_detail(vault, e)
    for pid in projects_of(fm):
        pdir = _project_dir(vault, pid)
        out += ["", f"## Proyecto {pid}"]
        mapa, _ = ps.load_mapa(pdir)
        if mapa:
            out.append("### Huecos del mapa de frontera")
            for h in ps.mapa_huecos(mapa)[:15]:
                why = ps.first_text(str(h.get("por_que") or ""), 240)
                out.append(f"- {h.get('id', '?')} (prioridad {h.get('prioridad', '?')}): {h.get('titulo', '')}"
                           + (f" — {why}" if why else ""))
            best = [f for f in mapa.get("frontera") or [] if isinstance(f, dict)]
            if best:
                out.append("### Mejor resultado conocido por aspecto")
                for f in best[:15]:
                    top = next((r for r in f.get("filas") or [] if r.get("mejor")), None)
                    out.append(f"- {f.get('aspecto')}: " + (f"{top.get('valor')} ({top.get('fuente')})" if top
                                                            else "sin mejor resultado declarado"))
        else:
            out.append("(sin mapa de frontera: no hay «mejor resultado conocido» con el que comparar; "
                       "los huecos salen de Estado-del-arte.md §6)")
            gaps = sota_gap_titles(pdir)
            if gaps:
                out.append("### Huecos de Estado-del-arte.md §6 (solo títulos)")
                out += [f"- {g}" for g in gaps]
        hyps, _ = ps.hypotheses(pdir)
        open_h = [h for h in hyps if h["status"] in ps.OPEN_STATUSES]
        if open_h:
            out.append("### Hipótesis abiertas")
            out += [f"- {h['id']} ({h['status']}): {h['claim']}" for h in open_h]
    out += ["", "## Qué hay que devolver",
            "2–4 candidatos. Para cada uno: qué es (una frase), qué aprenderíamos que no se sepa ya "
            "(contra los huecos y el mejor resultado conocido de arriba), qué decidiría cada resultado "
            "posible, coste aproximado, y qué hallazgos o huecos lo motivan (por id)."]
    return "\n".join(out) + "\n"


def set_next(vault: Path, lid: str, text: str, model: str | None = None) -> None:
    head = f"*Juicio de un modelo ({model or 'modelo no declarado'}, {utc_now()}); no es un hallazgo ni evidencia.*"
    _replace_block(line_path(vault, lid), NEXT_BEGIN, NEXT_END, head + "\n\n" + text.strip())


# ---------------------------------------------------------------------------
# Paper mode: a manuscript plan from the line's citable findings
# ---------------------------------------------------------------------------

CITABLE_TIPOS = ("experimento", "medicion", "demostracion")


def _citable(e: dict) -> str | None:
    """None when the finding may back a paper section, else why not."""
    tipo, sol = e.get("tipo"), int(e.get("solidez", 0))
    if tipo == "piloto":
        return "piloto: no citable (plan sin congelar); la metodología puede describirlo"
    if tipo == "exploracion":
        return "exploración: hallazgo escrito por un modelo (solidez 1), no citable"
    if tipo not in CITABLE_TIPOS:
        return f"{tipo}: no es un resultado citable"
    if sol < 3:
        return f"solidez {sol}: " + "; ".join(e.get("motivos") or [])
    return None


def _manuscript():
    sys.path.insert(0, str(HERE.parent / "manuscript"))
    import manuscript  # noqa: PLC0415
    return manuscript


def paper(vault: Path, lid: str, project: str, thread: str, title: str, venue: str | None = None,
          design: str | None = None, lang: str = "es") -> dict:
    """Open a paper plan in `project` and bind every citable current finding of the line.

    The paper is a view of the line, never its goal: it takes only what the line has
    already settled (solidity ≥ 3, not a pilot, not an exploration). Writing the prose
    is kairo:assemble-manuscript, under its own gates."""
    fm, _, _ = read_line(vault, lid)
    if project not in projects_of(fm):
        raise Refused(f"{project} no alimenta {lid} (line.py link primero)")
    pdir = _project_dir(vault, project)
    cur = [e for e in current(read_ledger(vault, lid)) if e.get("proyecto") == project]
    fuera, citables, seen = [], [], set()
    for e in sorted(cur, key=lambda x: x["id"]):
        sid = (e.get("fuente") or {}).get("id")
        why = _citable(e)
        if why:
            fuera.append({"hallazgo": e["id"], "fuente": sid, "motivo": why})
        elif sid not in seen:
            seen.add(sid)
            citables.append(e)
    if not citables:
        raise Refused(f"{lid} no tiene hallazgos citables en {project} (solidez ≥ 3, ni piloto ni exploración): "
                      "no hay de qué escribir un paper todavía")
    ms = _manuscript()
    try:
        outline, manuscript = ms.init(pdir, thread, title, venue, design, lang)
        _, sections, _ = ms.parse_outline(outline)
        ligados = []
        for e in citables:
            sid = e["fuente"]["id"]
            etiqueta = "exploratorio" if sid.startswith("QE-") else None
            target = next((s for s in sections if s.get("kind") == "resultado"
                           and (etiqueta is None) != ms.states_label(s.get("title", ""), "exploratorio")), None)
            if target is None:
                fuera.append({"hallazgo": e["id"], "fuente": sid,
                              "motivo": "el plan no tiene sección de resultados" + (" exploratorios" if etiqueta else "")})
                continue
            ms.bind(pdir, thread, target["id"], sid)
            ligados.append({"hallazgo": e["id"], "fuente": sid, "seccion": target["id"], "solidez": e["solidez"]})
    except ms.Refused as exc:
        raise Refused(str(exc)) from exc
    return {"tool": TOOL, "line": lid, "project": project, "outline": _rel(vault, outline),
            "manuscript": _rel(vault, manuscript), "ligados": ligados, "fuera": fuera}


def list_lines(vault: Path) -> list[dict]:
    out = []
    for p in sorted(lines_dir(vault).glob("L-*.md")):
        parsed = read_note(p)
        if parsed:
            fm = parsed[0]
            lid = str(fm.get("id") or p.stem)
            out.append({"id": lid, "titulo": fm.get("titulo"), "estado": fm.get("estado"),
                        "proyectos": projects_of(fm),
                        "hallazgos": len(current(read_ledger(vault, lid)))})
    return out


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Research lines and their generated findings ledger.")
    ap.add_argument("--version", action="version", version=TOOL)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("new", "link", "harvest", "show", "packet", "set-next", "list", "explore", "paper"):
        s = sub.add_parser(name)
        s.add_argument("--vault", type=Path, required=True)
        if name not in ("list", "new", "explore"):
            s.add_argument("--line", required=True)
        if name == "explore":
            s.add_argument("--project", required=True)
            s.add_argument("--title", required=True)
            s.add_argument("--line")
        if name in ("show", "harvest", "list"):
            s.add_argument("--json", action="store_true")
        if name == "new":
            s.add_argument("--title", required=True)
            s.add_argument("--project", action="append", default=[])
            s.add_argument("--direction")
            s.add_argument("--why")
        if name == "link":
            s.add_argument("--project", required=True)
        if name == "paper":
            s.add_argument("--project", required=True)
            s.add_argument("--thread", required=True)
            s.add_argument("--title", required=True)
            s.add_argument("--venue")
            s.add_argument("--design")
            s.add_argument("--lang", default="es")
        if name == "packet":
            s.add_argument("--out", type=Path, required=True)
        if name == "set-next":
            s.add_argument("--file", type=Path, required=True)
            s.add_argument("--model")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "new":
            p = new(a.vault, a.title, a.project, a.direction, a.why)
            print(json.dumps({"tool": TOOL, "line": p.stem, "file": p.as_posix()}, ensure_ascii=False))
        elif a.cmd == "explore":
            xid, p = explore(a.vault, a.project, a.title, a.line)
            print(json.dumps({"tool": TOOL, "id": xid, "file": p.as_posix()}, ensure_ascii=False))
        elif a.cmd == "paper":
            rep = paper(a.vault, a.line, a.project, a.thread, a.title, a.venue, a.design, a.lang)
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        elif a.cmd == "link":
            print(json.dumps({"tool": TOOL, "line": a.line, "proyectos": link(a.vault, a.line, a.project)}))
        elif a.cmd == "harvest":
            rep = harvest(a.vault, a.line)
            print(json.dumps(rep, ensure_ascii=False, indent=2 if a.json else None))
        elif a.cmd == "show":
            line_path(a.vault, a.line)
            cur = sorted(current(read_ledger(a.vault, a.line)), key=lambda e: e["id"], reverse=True)
            print(json.dumps(cur, ensure_ascii=False, indent=2) if a.json else
                  "\n".join(f"{e['id']} [{e['tipo']}, solidez {e['solidez']}] {e['resumen']}" for e in cur)
                  or "(sin hallazgos)")
        elif a.cmd == "packet":
            a.out.write_text(packet(a.vault, a.line), encoding="utf-8")
            print(json.dumps({"tool": TOOL, "packet": a.out.as_posix()}))
        elif a.cmd == "set-next":
            set_next(a.vault, a.line, a.file.read_text(encoding="utf-8"), a.model)
            print(json.dumps({"tool": TOOL, "line": a.line, "written": "## Qué sigue"}))
        else:
            ls = list_lines(a.vault)
            print(json.dumps(ls, ensure_ascii=False, indent=2) if a.json else
                  "\n".join(f"{x['id']} [{x['estado']}] {x['titulo']} — {', '.join(x['proyectos'])}; "
                            f"{x['hallazgos']} hallazgos" for x in ls) or "(sin líneas)")
        return 0
    except Refused as exc:
        print(json.dumps({"tool": TOOL, "refused": str(exc)}, ensure_ascii=False))
        return 3
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"tool": TOOL, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
