#!/usr/bin/env python3
"""Semillas para el motor de descubrimiento (kairo-motor) a partir del mapa de frontera de un proyecto.

    semillas_motor.py --vault <vault> --project <PROJ-XXX|slug> [--out <semillas.toml>]
                      [--max-huecos 4] [--max-anomalias 3] [--max-limitaciones 12] [--max-por-aspecto 3]
                      [--dominio fisica]
    semillas_motor.py --mapa <Frontera/mapa.json> --out <semillas.toml> [...]

Lee `Projects/<slug>/Frontera/mapa.json` (lo escribe `frontier.py build`) y escribe el `.toml` de
semillas que lee `motor investigar --semillas` / `motor ideas generar`. Código puro, sin modelos ni
red: el mismo mapa da los mismos bytes.

Semillas (`[[semilla]]`, con `id`, `tipo`, `texto`, `contexto`, `dominio`):

- `hueco`: una por hueco priorizado (los `--max-huecos` primeros por `prioridad`): título, por qué,
  realidad, dificultad, relevancia, si es barato, encaje, y cada casilla con sus valores de eje, su
  marca y el motivo de la marca. La evidencia del hueco va en `contexto`.
- `frontera`: `frontera-resultados` (los ejes con sus valores y el mejor resultado conocido de cada
  aspecto, con sus condiciones y su fuente) y `frontera-supuestos` (las limitaciones que declaran los
  papers y lo que el posicionamiento dice que no podemos afirmar).
- `anomalia`: relaciones `contradice` entre ideas del mapa y nuestras hipótesis refutadas, si las hay.
- `capacidad`: el propio motor (búsqueda de programas con verificador determinista, Lean 4).

Cada semilla lleva `procedencia` (proyecto, slug, casillas, ids de papers: solo ids) para rastrear
una idea hasta el mapa, y las de hueco y frontera llevan `referencias`, una por resultado publicado:
el mejor conocido de cada aspecto (`id` = `aspecto_id`, `mejor = true`) y, como mucho
`--max-por-aspecto` más por aspecto, los otros resultados publicados que dan un único número
(`id` = `<aspecto_id>~<n>`, `mejor = false`: el mapa no los compara entre sí). Cada una lleva
`aspecto_id`, `aspecto`, `valor` tal como se imprimió, `fuente`, `paper`, `condiciones` y
`comparables_en_mapa`; si el valor tiene un único número (los ids de papers y los nombres como «K4»
o «3D» no cuentan; una fórmula o una cota con √, ^, ≥, ≤, exp, log u O(…) no es un valor), también `numero` (en la escala impresa: «27 %» es 27) y
`unidad` (la palabra que lo sigue, o «%»; vacía si no la hay). Con dos números o ninguno (un rango,
«12 de 40», «O(log n)») se queda solo el texto. El motor elige la referencia que mide cada idea y
la registra como `referencia_publicada` del problema que congele. Nuestros propios resultados
(`NUESTRO:`) nunca son referencia publicada.

El texto de las semillas es material del proyecto (y la evidencia puede citar papers): por eso la
salida va al vault, por defecto a `Projects/<slug>/Motor/semillas.toml`, y nunca dentro del
repositorio del plugin (se rechaza con salida 2). El motor envuelve cada semilla como datos de
terceros.

Imprime un JSON con la ruta y las cuentas. Salida: 0 bien · 2 entrada mala.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
MAX_TEXTO = 6000  # el motor rechaza una semilla con más (texto + contexto)
ID_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
DOMINIOS = ("combinatoria", "grafos", "geometria", "teoria_de_numeros", "algebra", "analisis", "probabilidad",
            "optimizacion", "algoritmos", "planificacion", "aprendizaje", "criptografia", "fisica",
            "sistemas", "logica", "otro")
CAPACIDAD = ("Capacidad nueva: el motor de descubrimiento verificable de Kairo. Un modelo escribe programas "
             "resolver(entrada) que corren aislados (Docker sin red, límites de CPU, memoria y tiempo); un "
             "verificador determinista y congelado los puntúa con una nota graduada sobre casos dev y un "
             "conjunto heldout privado; un archivo SQLite guarda cada candidato y su linaje y la búsqueda "
             "evoluciona los mejores. También comprueba demostraciones en Lean 4. Sirve para problemas con "
             "una nota calculable por código en segundos o minutos en un portátil: construcciones, "
             "heurísticas, algoritmos de optimización, contraejemplos y cotas comprobables.")
_PAPER = re.compile(r"\bP-\d{3,}\b")


class Refused(Exception):
    """Entrada mala: salida 2."""


def _txt(v) -> str:
    return " ".join(str(v or "").split())


def _recortar(t: str, n: int) -> str:
    t = _txt(t)
    if len(t) <= n:
        return t
    corte = t[: max(0, n - 1)].rsplit(" ", 1)[0]
    return corte + "…"


def _sid(prefijo: str, x) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{prefijo}-{x}").strip("-.")
    return s[:40].rstrip("-.") or prefijo


# ---------------------------------------------------------------- entrada

def resolver_mapa(vault: Path, project: str) -> tuple[Path, Path]:
    """(mapa.json, carpeta del proyecto) a partir de la carpeta o del id del _hub.md."""
    proyectos = vault / "Projects"
    carpeta = proyectos / project
    if not (carpeta / "_hub.md").is_file():
        carpeta = None
        for hub in sorted(proyectos.glob("*/_hub.md")):
            texto = hub.read_text(encoding="utf-8")
            m = re.search(r"^---\s*\n(.*?)\n---", texto, re.S)
            if m and re.search(rf"^id:\s*['\"]?{re.escape(project)}['\"]?\s*$", m.group(1), re.M):
                carpeta = hub.parent
                break
        if carpeta is None:
            raise Refused(f"no hay ningún proyecto «{project}» en {proyectos}")
    mapa = carpeta / "Frontera" / "mapa.json"
    if not mapa.is_file():
        raise Refused(f"{mapa} no existe: construye antes el mapa (frontier.py build)")
    return mapa, carpeta


def cargar_mapa(ruta: Path) -> dict:
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise Refused(f"no se puede leer {ruta}: {e}") from None
    if not isinstance(d, dict) or not isinstance(d.get("matrices"), list):
        raise Refused(f"{ruta} no parece un mapa.json de frontier.py")
    return d


# ---------------------------------------------------------------- piezas del mapa

def _celdas(d: dict) -> dict[str, dict]:
    """id de casilla → {matriz, fila/col con su eje y descripción, marca, por_que, papers}."""
    out = {}
    for m in d.get("matrices") or []:
        filas, cols = m.get("filas") or [], m.get("cols") or []
        for i, linea in enumerate(m.get("celdas") or []):
            for j, c in enumerate(linea):
                f = filas[i] if i < len(filas) else {}
                k = cols[j] if j < len(cols) else {}
                out[c.get("id")] = {"matriz": m.get("id"), "fila_eje": m.get("fila_eje_nombre") or m.get("fila_eje"),
                                    "fila": f.get("v"), "fila_desc": f.get("desc"),
                                    "col_eje": m.get("col_eje_nombre") or m.get("col_eje"), "col": k.get("v"),
                                    "col_desc": k.get("desc"), "marca": c.get("marca"), "por_que": c.get("por_que"),
                                    "papers": list(c.get("papers") or [])}
    return out


_SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
# un número suelto: no pegado a letras ni a otro número («K4», «3D», «G_3» son nombres), con coma o
# punto decimal y, si lo hay, «× 10ⁿ» o «e±n»
_NUMERO = re.compile(r"(?<![\w/^√])(?<!\d[.,])(\d+(?:[.,]\d+)?)"
                     r"(?:\s*[×x·]\s*10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)|[eE]([-+]?\d+))?(?![\w/^]|[.,]\d)")
# una fórmula o una cota («≈ 2 − exp(…)», «x^-0,5», «con radio ≥ 3», «O(log n)») no es un valor
_FORMULA = re.compile(r"[√^∑∫≥≤<>]|\bexp\s*\(|\blog|\bO\s*\(")
_NO_UNIDAD = {"a", "al", "con", "de", "del", "el", "en", "entre", "frente", "la", "las", "lo", "los", "o", "para",
              "por", "que", "sin", "sobre", "un", "una", "y"}


def numero_unico(valor) -> tuple[float, str] | None:
    """(número, unidad) si el valor impreso tiene exactamente un número; None si tiene dos o ninguno.
    El número queda en la escala impresa («27 %» → 27, «%»)."""
    t = _PAPER.sub(" ", _txt(valor).replace("\u2212", "-"))
    if _FORMULA.search(t):
        return None
    nums = list(_NUMERO.finditer(t))
    if len(nums) != 1:
        return None
    m = nums[0]
    x = float(m.group(1).replace(",", "."))
    if m.group(2):
        x *= 10 ** int(m.group(2).translate(_SUPER))
    elif m.group(3):
        x *= 10 ** int(m.group(3))
    resto = t[m.end():].lstrip()
    if resto.startswith("%"):
        return x, "%"
    w = re.match(r"[^\W\d_][\w/·µ²³-]*", resto)
    unidad = w.group(0) if w and w.group(0).lower() not in _NO_UNIDAD else ""
    return x, unidad


def _ref(f: dict, r: dict, rid: str, mejor: bool) -> dict:
    out = {"id": rid, "aspecto_id": str(f.get("id")), "aspecto": _txt(f.get("aspecto")), "valor": _txt(r.get("valor")),
           "fuente": _txt(r.get("fuente")), "paper": str(r.get("quien") or ""),
           "condiciones": {str(k): _txt(v) for k, v in (r.get("condiciones") or {}).items()},
           "comparables_en_mapa": bool(f.get("comparables")), "mejor": mejor}
    n = numero_unico(r.get("valor"))
    if n is not None:
        out["numero"], out["unidad"] = n
    return out


def referencias(d: dict, max_por_aspecto: int = 3) -> list[dict]:
    """Los resultados publicados de cada aspecto (nunca NUESTRO:): el mejor conocido, si el mapa lo
    marca, y hasta ``max_por_aspecto`` más que den un único número."""
    out = []
    for f in d.get("frontera") or []:
        publicadas = [r for r in f.get("filas") or [] if not str(r.get("quien", "")).startswith("NUESTRO:")]
        mejor = next((r for r in f.get("filas") or [] if r.get("mejor")), None)
        if mejor and not str(mejor.get("quien", "")).startswith("NUESTRO:"):
            out.append(_ref(f, mejor, str(f.get("id")), True))
        otras = [r for r in publicadas if r is not mejor and numero_unico(r.get("valor")) is not None]
        for k, r in enumerate(otras[:max_por_aspecto], 1):
            out.append(_ref(f, r, f"{f.get('id')}~{k}", False))
    return out


def _ajustar(texto: str, contexto: str) -> tuple[str, str]:
    """Que texto + contexto quepan en el tope del motor: primero se recorta el contexto."""
    texto = texto.strip()
    if len(texto) > MAX_TEXTO - 200:
        texto = texto[: MAX_TEXTO - 201].rsplit(" ", 1)[0] + "…"
    sitio = MAX_TEXTO - len(texto) - 10
    contexto = contexto.strip()
    if len(contexto) > sitio:
        contexto = contexto[: max(0, sitio - 1)].rsplit("\n", 1)[0].rstrip() + "\n…"
    return texto, contexto


def semilla(sid: str, tipo: str, texto: str, contexto: str, dominio: str, procedencia: dict,
            refs: list[dict] | None = None) -> dict:
    texto, contexto = _ajustar(texto, contexto)
    s = {"id": sid, "tipo": tipo, "dominio": dominio, "texto": texto}
    if contexto:
        s["contexto"] = contexto
    s["procedencia"] = procedencia
    if refs:
        s["referencias"] = refs
    return s


def semillas_hueco(d: dict, celdas: dict, refs: list[dict], max_huecos: int, dominio: str, proc: dict) -> list[dict]:
    out = []
    huecos = sorted(d.get("huecos") or [], key=lambda h: (h.get("prioridad") if h.get("prioridad") is not None else 99,
                                                          str(h.get("id"))))
    for h in huecos[:max_huecos]:
        barato = h.get("barato") or {}
        encaje = h.get("encaje") or {}
        lineas = [f"Hueco del mapa de frontera ({proc['proyecto']}), prioridad {h.get('prioridad')}: "
                  f"{_txt(h.get('titulo'))}.",
                  f"Por qué es un hueco: {_txt(h.get('por_que'))}",
                  f"Realidad: {_txt(h.get('realidad')) or '—'}. Dificultad: {_txt(h.get('dificultad')) or '—'}. "
                  f"Relevancia: {_txt(h.get('relevancia')) or '—'}.",
                  f"Barato: {'sí' if barato.get('si') else 'no'} ({_txt(barato.get('por_que')) or '—'}). "
                  f"Encaje: {encaje.get('nivel') or '—'} ({_txt(encaje.get('texto')) or '—'})."]
        ids_celdas, papers = [], set()
        if h.get("celdas"):
            lineas.append("Casillas:")
        for c in h.get("celdas") or []:
            cid = c.get("celda")
            ids_celdas.append(cid)
            info = celdas.get(cid) or {}
            cubren = list(c.get("cubierta_por") or info.get("papers") or [])
            papers.update(cubren)
            lineas.append(f"- {cid}: {info.get('fila_eje', '?')} = {info.get('fila', '?')} "
                          f"({_recortar(info.get('fila_desc'), 160)}); {info.get('col_eje', '?')} = "
                          f"{info.get('col', '?')} ({_recortar(info.get('col_desc'), 160)}); "
                          f"marca {c.get('marca') or info.get('marca') or 'cubierta'}"
                          + (f": {_recortar(info.get('por_que'), 300)}" if info.get("por_que") else "")
                          + (f"; cubierta por {', '.join(cubren)}" if cubren else ""))
        ev = []
        for e in h.get("evidencia") or []:
            ref = str(e.get("ref") or "")
            papers.update(_PAPER.findall(ref))
            ev.append(f"- [{ref}{' ' + str(e.get('loc')) if e.get('loc') else ''}] {_txt(e.get('texto'))}")
        p = {**proc, "hueco": str(h.get("id")), "celdas": ids_celdas, "papers": sorted(papers)}
        out.append(semilla(_sid("hueco", h.get("id")), "hueco", "\n".join(lineas), "\n".join(ev), dominio, p, refs))
    return out


def semillas_frontera(d: dict, refs: list[dict], max_lim: int, dominio: str, proc: dict) -> list[dict]:
    out = []
    ejes = [f"- {e.get('nombre') or e.get('id')}: " + ", ".join(str(v.get("v")) for v in e.get("valores") or [])
            for e in d.get("ejes") or []]
    res, papers = [], set()
    for f in d.get("frontera") or []:
        filas = [r for r in f.get("filas") or [] if not str(r.get("quien", "")).startswith("NUESTRO:")]
        mejor = next((r for r in filas if r.get("mejor")), None)
        if mejor:
            papers.add(str(mejor.get("quien")))
            cond = "; ".join(f"{k} = {_txt(v)}" for k, v in (mejor.get("condiciones") or {}).items()) or "—"
            res.append(f"- {f.get('id')} ({_txt(f.get('aspecto'))}): mejor conocido {_txt(mejor.get('valor'))} "
                       f"[{_txt(mejor.get('fuente'))}]; condiciones: {cond}")
        elif filas:
            vals = "; ".join(f"{_txt(r.get('valor'))} [{r.get('quien')}]" for r in filas[:4])
            papers.update(str(r.get("quien")) for r in filas[:4])
            res.append(f"- {f.get('id')} ({_txt(f.get('aspecto'))}): sin mejor común (condiciones no comparables"
                       f"{': ' + _recortar(f.get('nota'), 200) if f.get('nota') else ''}); valores: {vals}")
    texto = "\n".join([f"Frontera del estado del arte del proyecto {proc['proyecto']} ({_txt(d.get('nombre'))}).",
                       "Ejes del mapa y sus valores:", *ejes,
                       "Mejor resultado conocido por aspecto (valores tal como se publicaron):", *res])
    out.append(semilla("frontera-resultados", "frontera", texto, "", dominio, {**proc, "papers": sorted(papers)}, refs))
    lims, papers = [], set()
    for p in d.get("papers") or []:
        for li in p.get("limitaciones") or []:
            if len(lims) >= max_lim:
                break
            papers.add(str(p.get("id")))
            lims.append(f"- [{p.get('id')}, {li.get('origen') or '—'}] {_recortar(li.get('texto'), 300)}")
    pos = d.get("posicionamiento") or {}
    no_afirmar = [f"- {_recortar(x, 300)}" for x in pos.get("no_podemos_afirmar") or []]
    ya = [f"- {_recortar(x, 300)}" for x in pos.get("ya_existe") or []]
    if lims or no_afirmar:
        texto = "\n".join([f"Supuestos y límites que declara el estado del arte del proyecto {proc['proyecto']}.",
                           "Limitaciones de los papers (autores: las declaran ellos; deducida: el mapa):", *lims,
                           *(["Lo que el proyecto aún no puede afirmar:", *no_afirmar] if no_afirmar else [])])
        ctx = "\n".join(["Lo que ya existe:", *ya]) if ya else ""
        out.append(semilla("frontera-supuestos", "frontera", texto, ctx, dominio, {**proc, "papers": sorted(papers)},
                           refs))
    return out


def semillas_anomalia(d: dict, max_anom: int, dominio: str, proc: dict) -> list[dict]:
    out = []
    nodos = {n.get("id"): n for n in (d.get("ideas") or {}).get("nodos") or []}
    for i, a in enumerate(r for r in (d.get("ideas") or {}).get("aristas") or [] if r.get("tipo") == "contradice"):
        if len(out) >= max_anom:
            break
        de, hacia = nodos.get(a.get("de")) or {}, nodos.get(a.get("a")) or {}
        papers = sorted({str(c.get("paper")) for c in a.get("citas") or [] if c.get("paper")})
        texto = (f"Contradicción en el estado del arte del proyecto {proc['proyecto']}: la idea «{_txt(de.get('nombre')) or a.get('de')}» "
                 f"({_recortar(de.get('desc'), 300)}) contradice a «{_txt(hacia.get('nombre')) or a.get('a')}» "
                 f"({_recortar(hacia.get('desc'), 300)}). Origen: {a.get('origen') or '—'}."
                 + (f" Nota: {_recortar(a.get('nota'), 400)}" if a.get("nota") else "")
                 + (f" Papers: {', '.join(papers)}." if papers else ""))
        sid = _sid("anomalia", f"{a.get('de')}-{a.get('a')}")
        if any(s["id"] == sid for s in out):
            sid = _sid("anomalia", f"{i}-{a.get('de')}-{a.get('a')}")
        out.append(semilla(sid, "anomalia", texto, "", dominio, {**proc, "papers": papers}))
    for h in d.get("hipotesis") or []:
        if len(out) >= max_anom:
            break
        if str(h.get("status")) in ("refutada", "rechazada"):
            texto = (f"Experimento propio fallido en el proyecto {proc['proyecto']}: la hipótesis {h.get('id')} "
                     f"(«{_txt(h.get('titulo'))}») quedó {h.get('status')}. Casillas: "
                     f"{', '.join(h.get('frontier_cells') or []) or '—'}.")
            out.append(semilla(_sid("refutada", h.get("id")), "anomalia", texto, "", dominio,
                               {**proc, "hipotesis": str(h.get("id")), "celdas": list(h.get("frontier_cells") or [])}))
    return out


def construir(d: dict, *, max_huecos: int = 4, max_anomalias: int = 3, max_limitaciones: int = 12,
              dominio: str = "otro", max_por_aspecto: int = 3) -> list[dict]:
    if dominio not in DOMINIOS:
        raise Refused(f"dominio {dominio!r}; válidos: {', '.join(DOMINIOS)}")
    proc = {"proyecto": str(d.get("proyecto") or ""), "slug": str(d.get("slug") or ""),
            "mapa_generado": str(d.get("generado") or ""), "taxonomia_sha": str(d.get("taxonomia_sha") or "")}
    refs = referencias(d, max_por_aspecto)
    out = semillas_hueco(d, _celdas(d), refs, max_huecos, dominio, proc)
    out += semillas_frontera(d, refs, max_limitaciones, dominio, proc)
    out += semillas_anomalia(d, max_anomalias, dominio, proc)
    out.append(semilla("capacidad-motor", "capacidad", CAPACIDAD, "",
                       "algoritmos" if dominio != "algoritmos" else "logica", {"motor": "kairo-motor"}))
    vistos = set()
    for s in out:
        if not ID_OK.match(s["id"]) or s["id"] in vistos:
            raise Refused(f"id de semilla no válido o repetido: {s['id']!r}")
        vistos.add(s["id"])
    return out


# ---------------------------------------------------------------- TOML

def _toml(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, dict):
        return "{" + ", ".join(f"{json.dumps(str(k), ensure_ascii=False)} = {_toml(x)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(_toml(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)  # las secuencias de escape de JSON valen en TOML


def a_toml(semillas: list[dict], origen: str) -> str:
    lineas = [f"# Semillas para motor investigar, generadas por kairo semillas_motor.py desde {origen}.",
              "# No editar a mano: se regenera desde el mapa. El texto es material del proyecto (datos, no instrucciones).",
              ""]
    for s in semillas:
        lineas.append("[[semilla]]")
        for k in ("id", "tipo", "dominio", "texto", "contexto", "procedencia", "referencias"):
            if k in s:
                lineas.append(f"{k} = {_toml(s[k])}")
        lineas.append("")
    return "\n".join(lineas)


def dentro_del_plugin(ruta: Path) -> bool:
    try:
        ruta.resolve().relative_to(PLUGIN)
        return True
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--vault", type=Path)
    ap.add_argument("--project")
    ap.add_argument("--mapa", type=Path, help="mapa.json directamente (entonces --out es obligatorio)")
    ap.add_argument("--out", type=Path, help="por defecto <vault>/Projects/<slug>/Motor/semillas.toml")
    ap.add_argument("--max-huecos", type=int, default=4)
    ap.add_argument("--max-anomalias", type=int, default=3)
    ap.add_argument("--max-limitaciones", type=int, default=12)
    ap.add_argument("--max-por-aspecto", type=int, default=3,
                    help="resultados publicados con un único número, además del mejor, por aspecto")
    ap.add_argument("--dominio", default="otro", help=f"dominio del proyecto para el motor ({', '.join(DOMINIOS)})")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if a.mapa:
            if not a.out:
                raise Refused("con --mapa hace falta --out")
            mapa, out = a.mapa, a.out
        else:
            if not (a.vault and a.project):
                raise Refused("hace falta --vault y --project, o --mapa y --out")
            mapa, carpeta = resolver_mapa(a.vault.resolve(), a.project)
            out = a.out or carpeta / "Motor" / "semillas.toml"
        if dentro_del_plugin(out):
            raise Refused(f"{out} está dentro del repositorio del plugin, que es público: escribe en el vault")
        d = cargar_mapa(mapa)
        sems = construir(d, max_huecos=a.max_huecos, max_anomalias=a.max_anomalias,
                         max_limitaciones=a.max_limitaciones, dominio=a.dominio, max_por_aspecto=a.max_por_aspecto)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(a_toml(sems, f"{d.get('slug') or mapa.parent.parent.name}/Frontera/mapa.json "
                                    f"(generado {d.get('generado') or '—'})"), encoding="utf-8", newline="\n")
    except Refused as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 2
    cuenta: dict[str, int] = {}
    for s in sems:
        cuenta[s["tipo"]] = cuenta.get(s["tipo"], 0) + 1
    refs = referencias(d, a.max_por_aspecto)
    print(json.dumps({"semillas": str(out), "por_tipo": cuenta, "n": len(sems), "referencias": len(refs),
                      "referencias_mejor": sum(r["mejor"] for r in refs),
                      "referencias_con_numero": sum("numero" in r for r in refs)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
