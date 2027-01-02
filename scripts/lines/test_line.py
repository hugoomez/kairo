"""Tests for line.py. Run: python -m unittest scripts/lines/test_line.py

Every id, number and sentence here is invented (PROJ-901, H-0941, E-0941, Q-0941, QP-0941, C-0941)."""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import line as ln  # noqa: E402

HUB = "---\nid: PROJ-901\nname: Proyecto inventado\n---\n\n## Propósito\n\nInventado.\n"
HYP = """---
id: H-0941
project: PROJ-901
status: {status}
needs_human_review: {review}
linked_experiment: [E-0941]
history:
  - date: 2031-06-01
    status: {status}
    by: test
    experiments: [E-0941]
    evidence: inventado
---

## Claim

Una afirmación inventada sobre widgets.
"""
EXP = "---\nid: E-0941\nhypothesis: H-0941\nrole: confirmatory\nexperiment_validity: valid\n---\n\n## Resultado\n\nInventado.\n"
RECORD = {"schema": "kairo/analysis@1", "experiment": "E-0941", "generated_by": "kairo/analysis_record@1.0.1",
          "primary_metric": {"name": "proporción inventada", "value": 0.3, "ci": [0.1, 0.5]},
          "result": {"p_hat": 0.3, "ci": [0.1, 0.5], "p_value": 0.02, "x": 6, "n": 20, "verdict": "inconcluso"}}
CLAIM = "---\nid: C-0941\nkind: lema\nstatus: probado\n---\n\n## Enunciado\n\nUn lema inventado.\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.vault = Path(tempfile.mkdtemp())
        self.proj = self.vault / "Projects" / "inventado"
        for d in ("Hipotesis", "Experimentos/trazas", "Claims"):
            (self.proj / d).mkdir(parents=True)
        (self.proj / "_hub.md").write_text(HUB, encoding="utf-8")
        self.write_h("inconclusa")
        (self.proj / "Experimentos" / "E-0941.md").write_text(EXP, encoding="utf-8")
        self.rec = self.proj / "Experimentos" / "trazas" / "E-0941.analysis.json"
        self.rec.write_text(json.dumps(RECORD), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.vault, ignore_errors=True)

    def write_h(self, status, review="false"):
        (self.proj / "Hipotesis" / "H-0941 inventada.md").write_text(HYP.format(status=status, review=review),
                                                                      encoding="utf-8")

    def cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = ln.main(list(args))
        return code, buf.getvalue()

    def new_line(self):
        code, out = self.cli("new", "--vault", str(self.vault), "--title", "Widgets en sistemas reales",
                             "--project", "PROJ-901", "--direction", "Entender los widgets.")
        self.assertEqual(code, 0, out)
        return json.loads(out)["line"]


class TestLine(Base):
    def test_new_and_link(self):
        lid = self.new_line()
        self.assertEqual(lid, "L-0001")
        text = (self.vault / "Lineas" / "L-0001.md").read_text(encoding="utf-8")
        self.assertIn("proyectos: [PROJ-901]", text)
        self.assertIn("estado: activa", text)
        code, out = self.cli("link", "--vault", str(self.vault), "--line", lid, "--project", "PROJ-999")
        self.assertEqual(code, 3)

    def test_unknown_project_is_refused(self):
        code, _ = self.cli("new", "--vault", str(self.vault), "--title", "x", "--project", "PROJ-999")
        self.assertEqual(code, 3)


class TestHarvest(Base):
    def test_an_inconclusive_result_is_a_finding_with_copied_figures(self):
        lid = self.new_line()
        code, out = self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        self.assertEqual(code, 0, out)
        cur = ln.current(ln.read_ledger(self.vault, lid))
        self.assertEqual(len(cur), 1)
        f = cur[0]
        self.assertEqual((f["tipo"], f["estado_fuente"], f["solidez"]), ("experimento", "inconclusa", 3))
        self.assertEqual(f["cifras"]["valor"], 0.3)
        self.assertEqual(f["cifras"]["ic"], [0.1, 0.5])
        self.assertIn("H-0941 inconclusa por E-0941", f["resumen"])
        note = (self.vault / "Lineas" / f"{lid}.md").read_text(encoding="utf-8")
        self.assertIn("| F-0001 | experimento | 3 |", note)

    def test_harvest_is_idempotent(self):
        lid = self.new_line()
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        code, out = self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        self.assertEqual(json.loads(out)["added"], [])
        self.assertEqual(len(ln.read_ledger(self.vault, lid)), 1)

    def test_a_changed_source_supersedes(self):
        lid = self.new_line()
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        self.write_h("apoyada")
        _, out = self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        rep = json.loads(out)
        self.assertEqual(rep["superseded"], ["F-0001"])
        cur = ln.current(ln.read_ledger(self.vault, lid))
        self.assertEqual([(c["id"], c["solidez"]) for c in cur], [("F-0002", 4)])

    def test_review_flag_lowers_solidity(self):
        self.write_h("inconclusa", review="true")
        lid = self.new_line()
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        self.assertEqual(ln.current(ln.read_ledger(self.vault, lid))[0]["solidez"], 1)

    def test_hand_written_record_is_less_solid(self):
        rec = dict(RECORD)
        rec.pop("generated_by")
        self.rec.write_text(json.dumps(rec), encoding="utf-8")
        lid = self.new_line()
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        self.assertEqual(ln.current(ln.read_ledger(self.vault, lid))[0]["solidez"], 2)

    def test_open_hypotheses_are_not_findings_but_claims_are(self):
        self.write_h("en_experimento")
        (self.proj / "Claims" / "C-0941.md").write_text(CLAIM, encoding="utf-8")
        lid = self.new_line()
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        cur = ln.current(ln.read_ledger(self.vault, lid))
        self.assertEqual([(c["tipo"], c["fuente"]["id"], c["solidez"]) for c in cur], [("demostracion", "C-0941", 2)])


class TestNext(Base):
    def test_packet_and_set_next(self):
        lid = self.new_line()
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        out = self.vault / "packet.md"
        code, _ = self.cli("packet", "--vault", str(self.vault), "--line", lid, "--out", str(out))
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("F-0001", text)
        self.assertIn("Qué hay que devolver", text)
        (self.proj / "Estado-del-arte.md").write_text(
            "## 6. Huecos identificados\n\n1. **Un hueco inventado.**\n   - detalle — P-0001 §1\nX. **Otro hueco.**\n\n## 7. Otra\n",
            encoding="utf-8")
        self.cli("packet", "--vault", str(self.vault), "--line", lid, "--out", str(out))
        text = out.read_text(encoding="utf-8")
        self.assertIn("- 1. Un hueco inventado", text)
        self.assertIn("- X. Otro hueco", text)
        self.assertNotIn("P-0001", text)
        md = self.vault / "next.md"
        md.write_text("1. Candidato inventado.\n", encoding="utf-8")
        code, _ = self.cli("set-next", "--vault", str(self.vault), "--line", lid, "--file", str(md), "--model", "m")
        self.assertEqual(code, 0)
        note = (self.vault / "Lineas" / f"{lid}.md").read_text(encoding="utf-8")
        self.assertIn("Candidato inventado", note)
        self.assertIn("Juicio de un modelo (m", note)


class TestExploration(Base):
    def fill(self, path, status="cerrada"):
        text = path.read_text(encoding="utf-8")
        text = text.replace("status: abierta", f"status: {status}")
        text = text.replace("<una o dos frases: lo que se encontró, con los números que haya>",
                            "Siete de los nueve widgets inventados vienen del fabricante.")
        path.write_text(text, encoding="utf-8")

    def test_explore_creates_numbered_note_from_template(self):
        lid = self.new_line()
        code, out = self.cli("explore", "--vault", str(self.vault), "--project", "PROJ-901", "--line", lid,
                             "--title", "Origen de los widgets")
        self.assertEqual(code, 0, out)
        rep = json.loads(out)
        self.assertEqual(rep["id"], "X-0001")
        note = Path(rep["file"]).read_text(encoding="utf-8")
        for needle in ("id: X-0001", "tipo: exploracion", "project: PROJ-901", f"linea: {lid}",
                       "status: abierta", "## Pregunta", "## Método", "## Hallazgo", "## Evidencia", "## Límites"):
            self.assertIn(needle, note)
        code, out = self.cli("explore", "--vault", str(self.vault), "--project", "PROJ-901", "--title", "Otra")
        self.assertEqual(json.loads(out)["id"], "X-0002")

    def test_only_closed_explorations_are_findings_and_always_solidity_1(self):
        lid = self.new_line()
        _, out = self.cli("explore", "--vault", str(self.vault), "--project", "PROJ-901", "--line", lid,
                          "--title", "Origen de los widgets")
        path = Path(json.loads(out)["file"])
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        tipos = [c["tipo"] for c in ln.current(ln.read_ledger(self.vault, lid))]
        self.assertNotIn("exploracion", tipos)
        self.fill(path)
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        ex = [c for c in ln.current(ln.read_ledger(self.vault, lid)) if c["tipo"] == "exploracion"]
        self.assertEqual(len(ex), 1)
        self.assertEqual(ex[0]["solidez"], 1)
        self.assertIn("Siete de los nueve", ex[0]["resumen"])
        self.assertIn("exploratorio", ex[0]["resumen"])
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        self.assertEqual(len([c for c in ln.read_ledger(self.vault, lid) if c["tipo"] == "exploracion"]), 1)

    def test_multiline_hallazgo_is_kept_whole_and_a_fix_supersedes(self):
        lid = self.new_line()
        _, out = self.cli("explore", "--vault", str(self.vault), "--project", "PROJ-901", "--line", lid,
                          "--title", "Origen de los widgets")
        path = Path(json.loads(out)["file"])
        self.fill(path)
        path.write_text(path.read_text(encoding="utf-8").replace(
            "Siete de los nueve widgets inventados vienen del fabricante.",
            "Siete de los nueve widgets inventados\nvienen del fabricante; dos del montador."), encoding="utf-8")
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        ex = [c for c in ln.current(ln.read_ledger(self.vault, lid)) if c["tipo"] == "exploracion"]
        self.assertIn("inventados vienen del fabricante; dos del montador.", ex[0]["resumen"])
        old = dict(ex[0], resumen="cortado", clave=ex[0]["clave"].rsplit("|", 1)[0] + "|viejo")
        lp = ln.ledger_path(self.vault, lid)
        lp.write_text(json.dumps(old) + "\n", encoding="utf-8")
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        cur = [c for c in ln.current(ln.read_ledger(self.vault, lid)) if c["tipo"] == "exploracion"]
        self.assertEqual(len(cur), 1)
        self.assertEqual(cur[0]["supersedes"], old["id"])

    def test_closed_exploration_without_hallazgo_is_refused(self):
        lid = self.new_line()
        _, out = self.cli("explore", "--vault", str(self.vault), "--project", "PROJ-901", "--line", lid,
                          "--title", "Origen de los widgets")
        path = Path(json.loads(out)["file"])
        path.write_text(path.read_text(encoding="utf-8").replace("status: abierta", "status: cerrada"),
                        encoding="utf-8")
        code, out = self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        self.assertEqual(code, 3, out)
        self.assertIn("X-0001", out)


class TestPacketSources(Base):
    def test_packet_carries_each_finding_source(self):
        long_claim = "Una afirmación inventada sobre widgets " + "muy larga " * 60 + "FIN-DE-LA-AFIRMACION."
        text = HYP.format(status="inconclusa", review="false").replace(
            "Una afirmación inventada sobre widgets.", long_claim)
        (self.proj / "Hipotesis" / "H-0941 inventada.md").write_text(text, encoding="utf-8")
        (self.proj / "Experimentos" / "E-0941.md").write_text(
            EXP + "\n## Trabajo previo\n\nNO-DEBE-SALIR\n\n## Enmiendas\n\nA1: se cambió el widget inventado.\n",
            encoding="utf-8")
        lid = self.new_line()
        _, out = self.cli("explore", "--vault", str(self.vault), "--project", "PROJ-901", "--line", lid,
                          "--title", "Origen de los widgets")
        xp = Path(json.loads(out)["file"])
        xp.write_text(xp.read_text(encoding="utf-8").replace("status: abierta", "status: cerrada").replace(
            "<una o dos frases: lo que se encontró, con los números que haya>", "Siete de nueve.").replace(
            "<tabla o lista: cada afirmación con su fuente (URL fijada a una versión, fichero y líneas)>",
            "| widget | fuente |\n|---|---|\n| w1 | https://example.invalid/w1 |"), encoding="utf-8")
        self.cli("harvest", "--vault", str(self.vault), "--line", lid)
        out = self.vault / "packet.md"
        self.cli("packet", "--vault", str(self.vault), "--line", lid, "--out", str(out))
        text = out.read_text(encoding="utf-8")
        self.assertIn("## Fuentes de los hallazgos", text)
        self.assertIn("FIN-DE-LA-AFIRMACION.", text)
        self.assertIn("A1: se cambió el widget inventado.", text)
        self.assertIn("https://example.invalid/w1", text)
        self.assertNotIn("NO-DEBE-SALIR", text)


if __name__ == "__main__":
    unittest.main()


PILOT = """---
id: QP-0941
project: PROJ-901
design: piloto
status: {status}
linked_plan: MP-0941
---

## Pregunta

¿Cuántos widgets inventados giran?

## Resultado

```estimate-json
{{"plan": "MP-0941", "estimates": [{{"id": "pil-1", "type": "proporcion", "value": 0.5, "lo": 0.2, "hi": 0.8, "n": 6}}]}}
```
"""


class TestPilot(Base):
    def write_pilot(self, status):
        d = self.proj / "Pilotos"
        d.mkdir(exist_ok=True)
        (d / "QP-0941.md").write_text(PILOT.format(status=status), encoding="utf-8")

    def test_an_explored_pilot_is_a_labelled_solidity_2_finding(self):
        lid = self.new_line()
        self.write_pilot("abierta")
        ln.harvest(self.vault, lid)
        self.assertFalse([e for e in ln.read_ledger(self.vault, lid) if e["tipo"] == "piloto"])
        self.write_pilot("explorada")
        ln.harvest(self.vault, lid)
        pil = [e for e in ln.read_ledger(self.vault, lid) if e["tipo"] == "piloto"]
        self.assertEqual(len(pil), 1)
        self.assertEqual(pil[0]["solidez"], 2)
        self.assertIn("no citable", pil[0]["resumen"])
        self.assertEqual(pil[0]["fuente"]["id"], "QP-0941")


class TestFirstText(unittest.TestCase):
    def test_a_hard_wrapped_paragraph_is_joined_and_stops_at_the_blank_line(self):
        self.assertEqual(ln.ps.first_text("<placeholder>\n\nUna pregunta\npartida en dos.\n\nOtra cosa."),
                         "Una pregunta partida en dos.")


class TestPilotPacket(TestPilot):
    def test_packet_carries_the_pilot_plan_and_drops_the_raw_block(self):
        lid = self.new_line()
        self.write_pilot("explorada")
        (self.proj / "Pilotos" / "MP-0941.md").write_text(
            "---\nid: MP-0941\nquestion: QP-0941\n---\n\n## Estimandos\n\npil-1: widgets que giran.\n\n"
            "## Decisión\n\nSi giran todos, se sigue.\n", encoding="utf-8")
        ln.harvest(self.vault, lid)
        out = self.vault / "p.md"
        self.cli("packet", "--vault", str(self.vault), "--line", lid, "--out", str(out))
        text = out.read_text(encoding="utf-8")
        self.assertIn("Plan MP-0941 · Estimandos", text)
        self.assertIn("Si giran todos, se sigue.", text)
        self.assertNotIn('"estimates"', text)


class TestPaperMode(TestPilot):
    def test_paper_binds_citable_findings_and_lists_the_rest(self):
        lid = self.new_line()
        (self.proj / "Claims" / "C-0941.md").write_text(CLAIM, encoding="utf-8")
        self.write_pilot("explorada")
        ln.harvest(self.vault, lid)
        code, out = self.cli("paper", "--vault", str(self.vault), "--line", lid, "--project", "PROJ-901",
                             "--thread", "widgets", "--title", "Widgets que giran")
        self.assertEqual(code, 0, out)
        rep = json.loads(out)
        self.assertEqual([x["fuente"] for x in rep["ligados"]], ["H-0941"])
        self.assertEqual(rep["ligados"][0]["seccion"], "resultados")
        fuera = {x["fuente"]: x["motivo"] for x in rep["fuera"]}
        self.assertIn("no citable", fuera["QP-0941"])
        self.assertIn("solidez 2", fuera["C-0941"])
        outline = (self.vault / rep["outline"]).read_text(encoding="utf-8")
        self.assertIn("H-0941", outline)
        self.assertNotIn("QP-0941", outline)
        code, out = self.cli("paper", "--vault", str(self.vault), "--line", lid, "--project", "PROJ-901",
                             "--thread", "widgets", "--title", "Otra vez")
        self.assertEqual(code, 3, out)
        self.assertIn("never overwritten", out)

    def test_paper_needs_a_citable_finding_and_a_linked_project(self):
        lid = self.new_line()
        self.write_h("en_experimento")
        self.write_pilot("explorada")
        ln.harvest(self.vault, lid)
        code, out = self.cli("paper", "--vault", str(self.vault), "--line", lid, "--project", "PROJ-901",
                             "--thread", "w", "--title", "W")
        self.assertEqual(code, 3, out)
        self.assertIn("no tiene hallazgos citables", out)
        self.assertFalse((self.proj / "Manuscritos").exists())
        code, out = self.cli("paper", "--vault", str(self.vault), "--line", lid, "--project", "PROJ-902",
                             "--thread", "w", "--title", "W")
        self.assertEqual(code, 3, out)
