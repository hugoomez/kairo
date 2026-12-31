"""semillas_motor.py on an invented mapa.json: seed types, provenance (ids only), published
references (never our own results), the engine's size limit, determinism, valid TOML, and the
refusal to write inside the plugin repository. Invented ids and invented text only; everything is
written in a temp dir."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import semillas_motor as sm  # noqa: E402

MAPA = {
    "proyecto": "PROJ-900", "slug": "toy-frontier", "nombre": "Toy frontier", "generado": "2031-01-02",
    "taxonomia_sha": "abc123",
    "ejes": [{"id": "clase", "nombre": "Clase de grafo", "valores": [{"v": "toy", "desc": "toy graphs"},
                                                                      {"v": "big", "desc": "big toy graphs"}]},
             {"id": "motor", "nombre": "Motor", "valores": [{"v": "anneal", "desc": "invented annealing"},
                                                            {"v": "net", "desc": "invented network"}]}],
    "papers": [
        {"id": "P-9001", "limitaciones": [{"origen": "autores", "texto": "Only forty toy graphs.", "loc": "§3"}]},
        {"id": "P-9002", "limitaciones": [{"origen": "deducida", "texto": "No noise model.", "loc": None}]},
    ],
    "matrices": [{
        "id": "M1", "fila_eje": "clase", "col_eje": "motor", "fila_eje_nombre": "Clase de grafo",
        "col_eje_nombre": "Motor",
        "filas": [{"v": "toy", "desc": "toy graphs"}, {"v": "big", "desc": "big toy graphs"}],
        "cols": [{"v": "anneal", "desc": "invented annealing"}, {"v": "net", "desc": "invented network"}],
        "celdas": [[{"id": "M1:toy|anneal", "papers": ["P-9001"], "marca": None, "por_que": None},
                    {"id": "M1:toy|net", "papers": [], "marca": "hueco", "por_que": "searched, nothing found"}],
                   [{"id": "M1:big|anneal", "papers": [], "marca": "no_buscado", "por_que": "not searched"},
                    {"id": "M1:big|net", "papers": [], "marca": "sin_sentido", "por_que": "makes no sense"}]],
    }],
    "frontera": [
        {"id": "ratio", "aspecto": "approximation ratio", "comparables": True, "hay_mejor": True, "filas": [
            {"ref": "P-9001#r1", "quien": "P-9001", "valor": "0.93", "condiciones": {"n": "40 toy graphs"},
             "fuente": "P-9001 §3", "mejor": True},
            {"ref": "NUESTRO:c1#r1", "quien": "NUESTRO:c1", "valor": "0.95", "condiciones": {},
             "fuente": "nuestro · brief", "mejor": False}]},
        {"id": "nuestro_mejor", "aspecto": "speed", "comparables": True, "hay_mejor": True, "filas": [
            {"ref": "NUESTRO:c1#r2", "quien": "NUESTRO:c1", "valor": "3 s", "condiciones": {}, "fuente": "x",
             "mejor": True}]},
        {"id": "tiempo", "aspecto": "wall time", "comparables": False, "hay_mejor": False, "nota": "different machines",
         "filas": [{"ref": "P-9002#r1", "quien": "P-9002", "valor": "12 s", "condiciones": {}, "fuente": "P-9002 §2",
                    "mejor": False}]},
    ],
    "huecos": [
        {"id": "segundo", "prioridad": 2, "titulo": "Big toy graphs", "por_que": "Nobody tried.", "celdas": [
            {"celda": "M1:big|anneal", "cubierta_por": [], "marca": "no_buscado"}], "evidencia": [],
         "barato": {"si": False, "por_que": "days of GPU"}, "encaje": {"nivel": "lejano", "texto": "later"}},
        {"id": "toy_net", "prioridad": 1, "titulo": "A network for toy graphs", "por_que": "Only annealing so far.",
         "realidad": "real", "dificultad": "media", "relevancia": "alta",
         "barato": {"si": True, "por_que": "minutes on CPU"}, "encaje": {"nivel": "directo", "texto": "the bet"},
         "evidencia": [{"ref": "P-9001", "loc": "§2", "texto": "We solve each toy graph instance separately."},
                       {"ref": "Corpus", "texto": "x" * 9000}],
         "celdas": [{"celda": "M1:toy|net", "cubierta_por": [], "marca": "hueco"}]},
    ],
    "ideas": {"nodos": [{"id": "I1", "nombre": "Annealing", "desc": "invented annealing"},
                        {"id": "I2", "nombre": "Network", "desc": "invented network"}],
              "aristas": [{"de": "I2", "a": "I1", "tipo": "contradice", "origen": "autores", "nota": "they disagree",
                           "citas": [{"paper": "P-9002", "loc": "§4"}]},
                          {"de": "I1", "a": "I2", "tipo": "se_basa_en", "citas": []}]},
    "posicionamiento": {"nuevo": ["a"], "ya_existe": ["Annealing exists."], "no_podemos_afirmar": ["Scale."]},
    "hipotesis": [{"id": "H-9001", "status": "refutada", "frontier_cells": ["M1:toy|net"], "titulo": "Nets win"},
                  {"id": "H-9002", "status": "propuesta", "frontier_cells": [], "titulo": "Other"}],
}


class SemillasMotor(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.mapa = self.tmp / "mapa.json"
        self.mapa.write_text(json.dumps(MAPA), encoding="utf-8")

    def correr(self, *args) -> tuple[int, dict]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = sm.main(list(args))
        return code, json.loads(buf.getvalue())

    def test_tipos_procedencia_y_referencias(self):
        sems = sm.construir(MAPA, dominio="grafos")
        ids = [s["id"] for s in sems]
        self.assertEqual(ids, ["hueco-toy_net", "hueco-segundo", "frontera-resultados", "frontera-supuestos",
                               "anomalia-I2-I1", "refutada-H-9001", "capacidad-motor"])
        h = sems[0]
        self.assertEqual(h["tipo"], "hueco")
        self.assertIn("M1:toy|net: Clase de grafo = toy", h["texto"])
        self.assertIn("marca hueco: searched, nothing found", h["texto"])
        self.assertEqual(h["procedencia"]["celdas"], ["M1:toy|net"])
        self.assertEqual(h["procedencia"]["papers"], ["P-9001"])
        # el mejor publicado de cada aspecto y los otros resultados publicados con un único número;
        # nunca nuestro resultado
        self.assertEqual(h["referencias"], [
            {"id": "ratio", "aspecto_id": "ratio", "aspecto": "approximation ratio", "valor": "0.93",
             "fuente": "P-9001 §3", "paper": "P-9001", "condiciones": {"n": "40 toy graphs"},
             "comparables_en_mapa": True, "mejor": True, "numero": 0.93, "unidad": ""},
            {"id": "tiempo~1", "aspecto_id": "tiempo", "aspecto": "wall time", "valor": "12 s", "fuente": "P-9002 §2",
             "paper": "P-9002", "condiciones": {}, "comparables_en_mapa": False, "mejor": False, "numero": 12.0,
             "unidad": "s"}])
        self.assertEqual(sm.referencias(MAPA, max_por_aspecto=0), h["referencias"][:1])
        fr = sems[2]
        self.assertIn("ratio (approximation ratio): mejor conocido 0.93", fr["texto"])
        self.assertIn("sin mejor común", fr["texto"])
        self.assertNotIn("0.95", fr["texto"])
        self.assertIn("Only forty toy graphs.", sems[3]["texto"])
        self.assertEqual(sems[4]["procedencia"]["papers"], ["P-9002"])
        self.assertNotIn("referencias", sems[4])
        self.assertEqual(sems[-1]["dominio"], "algoritmos")
        self.assertTrue(all(s["dominio"] == "grafos" for s in sems[:-1]))

    def test_numero_unico_con_unidad_o_solo_texto(self):
        casos = {"0.93": (0.93, ""), "12 s": (12.0, "s"),
                 "Hasta 417 cúbits inventados": (417.0, "cúbits"), "el 27 % inventado": (27.0, "%"),
                 "0,61 en el grafo inventado K5 en 3D": (0.61, ""), "~3×10⁵ nodos": (300000.0, "nodos"),
                 "n = 64, inventado": (64.0, ""), "visto en P-9001: 7 s": (7.0, "s"),
                 "12 de 40": None, "entre 2,5 y 9 veces": None, "O(log n)": None, "√5/3": None, "": None,
                 "Q ≈ 2 − exp(b·t) inventada": None, "~x^-0,41 inventado": None, "con radio ≥ 3": None}
        for v, esperado in casos.items():
            self.assertEqual(sm.numero_unico(v), esperado, v)

    def test_tope_de_tamano_del_motor(self):
        for s in sm.construir(MAPA):
            self.assertLessEqual(len(s["texto"]) + len(s.get("contexto", "")), sm.MAX_TEXTO)
            self.assertRegex(s["id"], sm.ID_OK)

    def test_toml_valido_determinista_y_en_el_vault(self):
        vault = self.tmp / "vault"
        proj = vault / "Projects" / "toy-frontier"
        (proj / "Frontera").mkdir(parents=True)
        (proj / "_hub.md").write_text("---\nid: PROJ-900\nname: Toy\n---\n\n# Toy\n", encoding="utf-8")
        (proj / "Frontera" / "mapa.json").write_text(json.dumps(MAPA), encoding="utf-8")
        code, out = self.correr("--vault", str(vault), "--project", "PROJ-900", "--max-huecos", "1")
        self.assertEqual(code, 0, out)
        ruta = proj / "Motor" / "semillas.toml"
        self.assertEqual(Path(out["semillas"]).resolve(), ruta.resolve())  # 8.3 short names on CI
        primero = ruta.read_bytes()
        d = tomllib.loads(primero.decode("utf-8"))
        self.assertEqual(out["por_tipo"], {"hueco": 1, "frontera": 2, "anomalia": 2, "capacidad": 1})
        self.assertEqual(d["semilla"][0]["procedencia"]["slug"], "toy-frontier")
        self.assertEqual(d["semilla"][0]["referencias"][0]["condiciones"], {"n": "40 toy graphs"})
        self.assertEqual(self.correr("--vault", str(vault), "--project", "toy-frontier")[0], 0)
        self.correr("--vault", str(vault), "--project", "PROJ-900", "--max-huecos", "1")
        self.assertEqual(ruta.read_bytes(), primero)

    def test_rechazos(self):
        code, out = self.correr("--mapa", str(self.mapa), "--out", str(HERE / "semillas.toml"))
        self.assertEqual(code, 2)
        self.assertIn("plugin", out["error"])
        self.assertFalse((HERE / "semillas.toml").exists())
        self.assertEqual(self.correr("--mapa", str(self.mapa))[0], 2)
        self.assertEqual(self.correr("--mapa", str(self.mapa), "--out", str(self.tmp / "s.toml"),
                                     "--dominio", "astrologia")[0], 2)
        self.assertEqual(self.correr("--vault", str(self.tmp), "--project", "PROJ-404")[0], 2)
        malo = self.tmp / "malo.json"
        malo.write_text("[]", encoding="utf-8")
        self.assertEqual(self.correr("--mapa", str(malo), "--out", str(self.tmp / "s.toml"))[0], 2)


if __name__ == "__main__":
    unittest.main()
