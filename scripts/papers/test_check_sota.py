"""Tests for check_sota.py (invented vault, no network)."""

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_sota as cs  # noqa: E402

PAPER = """---
id: P-0101
title: Toy decoders
projects: [PROJ-101]
fulltext: full
---

## Referencia

Doe (2031). Toy decoders.

## Resumen

> Fuente: invented

A toy decoder reaches a made-up threshold of 1.1% on invented codes.

## Texto completo

> Fuente: invented

### 3 Results

#### 3.2 Threshold

The toy decoder reaches a threshold of 1.1% at distance 15, using 1,024 shots per point.

**Table 2:** Logical error rates.

| d | rate |
| 15 | 0.0042 |
"""

OTHER = PAPER.replace("P-0101", "P-0102").replace("PROJ-101", "PROJ-999")
CONFLICT = PAPER.replace("P-0101", "P-0103").replace("fulltext: full", "fulltext: full\nresolution_status: mismatch")

SOTA = """---
last_updated: 2031-06-01
---

## Lo establecido vs. lo debatido
*as of 2031-06-01, 3 papers*

- The toy decoder reaches a threshold of 1.1% at distance 15 — P-0101 §3.2
- Its logical error rate at d = 15 is 0.0042 — P-0101 Tabla 2
- The toy decoder reaches a threshold of 2.5% — P-0101 §3.2
- Thresholds were measured with 1024 shots — P-0101 §3.2
- Something stated about section nine — P-0101 §9
- A claim on another project's paper — P-0102 §3.2
- A claim on a conflicting reference — P-0103 §3.2
- A claim on a paper that does not exist — P-0999 §1
- Introduced in 2019 by the toy paper — P-0101
"""


class CheckSota(unittest.TestCase):
    def setUp(self):
        self.vault = Path(tempfile.mkdtemp())
        papers = self.vault / "Papers"
        papers.mkdir()
        for name, text in (("P-0101 toy.md", PAPER), ("P-0102 other.md", OTHER), ("P-0103 conflict.md", CONFLICT)):
            (papers / name).write_text(text, encoding="utf-8")
        self.p = self.vault / "Projects" / "toy"
        self.p.mkdir(parents=True)
        (self.p / "_hub.md").write_text("---\nid: PROJ-101\n---\n", encoding="utf-8")
        (self.p / "Estado-del-arte.md").write_text(SOTA, encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.vault, ignore_errors=True)

    def run_cli(self, *extra):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cs.main(["--vault", str(self.vault), "--project-dir", "Projects/toy", *extra])
        return code, json.loads(buf.getvalue())

    def reasons(self, out):
        return [(p["citation"], p.get("number"), p["reason"]) for p in out["problems"]]

    def test_each_kind_of_problem_is_found_and_nothing_else(self):
        code, out = self.run_cli()
        self.assertEqual(code, 3)
        r = self.reasons(out)
        self.assertIn(("P-0101 §3.2", "2.5%", "la cifra «2.5%» no aparece en el texto citado"), r)
        self.assertTrue(any(c == "P-0101 §9" and "no señala texto" in why for c, _, why in r))
        self.assertTrue(any(c == "P-0102 §3.2" and "no es un paper del proyecto" in why for c, _, why in r))
        self.assertTrue(any(c == "P-0103 §3.2" and "en conflicto" in why for c, _, why in r))
        self.assertTrue(any(c == "P-0999 §1" and "no existe" in why for c, _, why in r))
        # correct numbers (1.1%, 15, 0.0042 from a table, 1024 vs 1,024) and the year pass
        flagged_numbers = {n for _, n, _ in r if n}
        self.assertEqual(flagged_numbers, {"2.5%"})
        self.assertEqual(out["without_locator"], ["P-0101"])

    def test_write_marks_in_place_and_removes_nothing(self):
        self.run_cli("--write")
        text = (self.p / "Estado-del-arte.md").read_text(encoding="utf-8")
        self.assertIn("— P-0101 §3.2 «⚠ la cifra «2.5%» no aparece en el texto citado»", text)
        for line in SOTA.splitlines():
            if line.startswith("- "):
                self.assertIn(line.split(" — ")[0], text)

    def test_a_table_locator_reaches_the_rows_not_only_the_caption(self):
        units = cs.resolve_citation(str(self.vault), "P-0101", "Tabla 2")["units"]
        self.assertTrue(any("| 15 | 0.0042 |" in u for u in units), units)

    def test_a_clean_document_passes(self):
        (self.p / "Estado-del-arte.md").write_text(
            "## X\n\n- The toy decoder reaches a threshold of 1.1% — P-0101 §3.2\n", encoding="utf-8")
        code, out = self.run_cli()
        self.assertEqual((code, out["problems"], out["numbers_checked"]), (0, [], 1))

    def write(self, text):
        (self.p / "Estado-del-arte.md").write_text(text, encoding="utf-8")

    def test_the_reading_coverage_section_is_reported(self):
        self.write("## X\n\n- The toy decoder reaches a threshold of 1.1% — P-0101 §3.2\n")
        code, out = self.run_cli()
        self.assertEqual(code, 0)                                   # a warning, never a failure
        self.assertEqual(out["cobertura_lectura"], "ausente")
        self.assertTrue(any("Cobertura de lectura" in w for w in out["warnings"]))
        self.write("## X\n\n- The toy decoder reaches a threshold of 1.1% — P-0101 §3.2\n\n"
                   "## Cobertura de lectura\n\n12 papers.\n\n- (para el reduce) no leído: P-0101 §9.9 "
                   "(turnos, 40 de 50 páginas)\n- no citado: P-0103 (referencia en conflicto)\n")
        code, out = self.run_cli()
        self.assertEqual((code, out["problems"]), (0, []))             # its lines are not claims
        self.assertEqual(out["cobertura_lectura"], "1 secciones no leídas declaradas")
        self.assertNotIn("warnings", out)

    def test_tables_are_checked_row_by_row_and_column_by_paper(self):
        self.write("## Comparativa\n\n"
                   "| sistema | umbral | fuente |\n|---|---|---|\n"
                   "| toy | 1.1% | P-0101 §3.2 |\n"
                   "| toy | 7.7% | P-0101 §3.2 |\n\n"
                   "## Matriz de conceptos\n\n"
                   "| concepto | P-0101 |\n|---|---|\n"
                   "| umbral | 1.1% a d = 15 |\n"
                   "| disparos | 9,999 por punto |\n")
        code, out = self.run_cli()
        self.assertEqual(code, 3)
        flagged = {p.get("number") for p in out["problems"]}
        self.assertEqual(flagged, {"7.7%", "9,999"})
        self.assertEqual(out["table_rows_checked"], 4)
        self.assertEqual(out["without_locator"], ["P-0101"])       # matrix cells carry no locator

    def test_a_multiplier_is_checked_whatever_its_size(self):
        paper = (self.vault / "Papers" / "P-0101 toy.md")
        paper.write_text(PAPER.replace("using 1,024 shots", "a 3x speedup, using 1,024 shots"), encoding="utf-8")
        self.write("## X\n\n- A 3× speedup over the baseline — P-0101 §3.2\n"
                   "- A 4× speedup over the baseline — P-0101 §3.2\n")
        code, out = self.run_cli()
        self.assertEqual([p.get("number") for p in out["problems"]], ["4×"])

    def test_numbers_with_a_unit_suffix_are_checked_whatever_their_size(self):
        paper = (self.vault / "Papers" / "P-0101 toy.md")
        paper.write_text(PAPER.replace("using 1,024 shots", "with a 530B-parameter toy on 80GB devices, using 1,024 shots"),
                         encoding="utf-8")
        self.write("## X\n\n- A 530B toy trained on 80 GB devices — P-0101 §3.2\n"
                   "- A 175B toy — P-0101 §3.2\n- An 8B toy — P-0101 §3.2\n")
        code, out = self.run_cli()
        self.assertEqual(sorted(p.get("number") for p in out["problems"]), ["175B", "8B"])

    def test_a_spanish_decimal_comma_is_the_same_number(self):
        self.write("## X\n\n- El decodificador alcanza un umbral del 1,1% a distancia 15 — P-0101 §3.2\n"
                   "- Y del 2,5% en otro caso — P-0101 §3.2\n")
        code, out = self.run_cli()
        self.assertEqual([p.get("number") for p in out["problems"]], ["2,5%"])

    def test_a_section_locator_does_not_borrow_text_that_only_mentions_it(self):
        paper = (self.vault / "Papers" / "P-0101 toy.md")
        paper.write_text(PAPER + "\n### 5 Discussion\n\nAs shown in Section 3, a rate of 0.77 is possible elsewhere.\n",
                         encoding="utf-8")
        self.write("## X\n\n- A rate of 0.77 — P-0101 §3\n")
        code, out = self.run_cli()
        self.assertEqual([p.get("number") for p in out["problems"]], ["0.77"])
        # with no structural §3 at all, an inline mention is still what the locator reaches
        units = cs.resolve_citation(str(self.vault), "P-0101", "§7")["units"]
        self.assertEqual(units, [])

    def test_the_support_packet_pairs_each_sentence_with_its_source_text(self):
        packet = self.vault / "packet.md"
        code, out = self.run_cli("--packet", str(packet), "--section", "Lo establecido vs. lo debatido")
        self.assertEqual(code, 0, out)
        text = packet.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Paquete de verificación"))
        self.assertIn("- Alcance: section:Lo establecido vs. lo debatido", text)
        self.assertIn("#### Afirmación 1 (verbatim de la nota)", text)
        self.assertIn("The toy decoder reaches a threshold of 1.1% at distance 15, using 1,024 shots", text)
        self.assertEqual(out["assertions"], 9)
        code, out = self.run_cli("--packet", str(packet), "--section", "No such section")
        self.assertEqual(code, 2)

    def test_each_packet_part_goes_to_the_store_for_the_verifier_to_read(self):
        import hashlib
        import os
        from unittest import mock
        packet = self.vault / "packet.md"
        with mock.patch.dict(os.environ, {"KAIRO_STATE_DIR": str(self.vault / "state")}):
            code, out = self.run_cli("--packet", str(packet), "--section", "Lo establecido vs. lo debatido",
                                     "--max-chars", "1500")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(out["stored"]), len(out["packets"]))
        for local, st in zip(out["packets"], out["stored"]):
            data = Path(local).read_bytes()
            self.assertEqual(Path(st["path"]).read_bytes(), data)
            self.assertEqual(st["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(Path(st["path"]).parent, self.vault / "state" / "packets")

    def test_a_nested_line_carries_the_bullet_it_sits_under(self):
        # a sub-bullet that only lists citations ("Conclusión (inferencia): …") says
        # nothing on its own: its claim is the uncited bullet above it
        self.write("## X\n\n- *El decodificador de juguete es rápido:*\n"
                   "  - Umbral del 1.1% a distancia 15 — P-0101 §3.2\n"
                   "  - Conclusión (inferencia): P-0101 §3.2; P-0101 Tabla 2.\n"
                   "- Otra afirmación suelta — P-0101 §3.2\n")
        packet = self.vault / "packet.md"
        code, out = self.run_cli("--packet", str(packet), "--section", "X")
        self.assertEqual(code, 0, out)
        text = packet.read_text(encoding="utf-8")
        self.assertIn("(bajo «*El decodificador de juguete es rápido:*») Conclusión (inferencia): P-0101 §3.2", text)
        self.assertIn("(bajo «*El decodificador de juguete es rápido:*») Umbral del 1.1%", text)
        self.assertNotIn("(bajo «*El decodificador de juguete es rápido:*») Otra afirmación", text)
        self.assertIn("- Afirmación 1: «1.1%» →", text)
        self.assertEqual(out["assertions"], 3)

    def test_the_packet_says_where_each_figure_appears_in_the_source(self):
        packet = self.vault / "packet.md"
        code, out = self.run_cli("--packet", str(packet), "--section", "Lo establecido vs. lo debatido")
        self.assertEqual(code, 0, out)
        text = packet.read_text(encoding="utf-8")
        self.assertIn("## Dónde aparece cada cifra en el texto citado", text)
        self.assertIn("- Afirmación 1: «1.1%» → «The toy decoder reaches a threshold of 1.1% at distance 15", text)
        self.assertIn("«2.5%» → no aparece en el texto citado", text)

    def test_a_large_packet_is_split_into_parts_that_cover_every_sentence(self):
        packet = self.vault / "packet.md"
        code, out = self.run_cli("--packet", str(packet), "--section", "Lo establecido vs. lo debatido",
                                 "--max-chars", "1500")
        self.assertEqual(code, 0, out)
        self.assertGreater(len(out["packets"]), 1)
        self.assertEqual(out["packet"], str(packet))
        total = 0
        for i, p in enumerate(out["packets"], 1):
            text = Path(p).read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# Paquete de verificación"))
            self.assertIn(f"- Parte: {i} de {len(out['packets'])}", text)
            total += text.count("#### Afirmación ")
        self.assertEqual((total, out["assertions"]), (9, 9))


class SeniorAuditFigures(CheckSota):
    """A figure belongs to the paper whose citation follows it (2026-10-06 audit)."""

    def add_paper(self, pid, body):
        (self.vault / "Papers" / f"{pid} extra.md").write_text(
            PAPER.replace("P-0101", pid).split("## Texto completo")[0]
            + "## Texto completo\n\n> Fuente: invented\n\n### 3 Results\n\n#### 3.2 Threshold\n\n" + body + "\n",
            encoding="utf-8")

    def test_a_figure_from_another_cited_paper_is_misattributed(self):
        self.add_paper("P-0104", "The rival decoder reaches a threshold of 3.3% on invented codes.")
        self.write("## X\n\n- The toy decoder reaches 3.3% (P-0101 §3.2) and the rival 1.1% (P-0104 §3.2).\n")
        code, out = self.run_cli()
        self.assertEqual(code, 3, out)
        got = {(p["citation"], p.get("number")) for p in out["problems"]}
        self.assertEqual(got, {("P-0101 §3.2", "3.3%"), ("P-0104 §3.2", "1.1%")})
        self.assertTrue(all("otro paper citado" in p["reason"] for p in out["problems"]))

    def test_each_figure_checked_against_its_own_citation_passes(self):
        self.add_paper("P-0104", "The rival decoder reaches a threshold of 3.3% on invented codes.")
        self.write("## X\n\n- The toy decoder reaches 1.1% (P-0101 §3.2) and the rival 3.3% (P-0104 §3.2).\n")
        code, out = self.run_cli()
        self.assertEqual((code, out["problems"]), (0, []))

    def test_a_sentence_without_its_own_citation_belongs_to_the_next_one(self):
        self.add_paper("P-0104", "The rival decoder reaches a threshold of 3.3% on invented codes.")
        self.write("## X\n\n- The toy decoder reaches 1.1% (P-0101 §3.2). The rival reaches 3.3%. "
                   "Both use invented codes (P-0104 §3.2).\n")
        code, out = self.run_cli()
        self.assertEqual((code, out["problems"]), (0, []))

    def test_a_value_only_in_a_figure_is_named_not_checked_as_a_number(self):
        """A comparison cell for a value a paper gives only in a plot says where it is
        («en figura: P-0101 Figura 12»); the figure's label is not a figure to check."""
        self.write("## Tabla comparativa\n\n| paper | umbral | fuente |\n|---|---|---|\n"
                   "| P-0101 | en figura: Figura 12 (no extraído) | P-0101 §3.2 |\n")
        code, out = self.run_cli()
        self.assertEqual(out["problems"], [])

    def test_scientific_notation_matches_whatever_way_it_is_written(self):
        self.add_paper("P-0105", "The logical error rate falls to $10^{-7}$, and to $2.5\\times 10^{-3}$ at d = 3.")
        self.write("## X\n\n- Logical error rate 1e-7, and 2.5 × 10^-3 at small distance — P-0105 §3.2\n"
                   "- A made-up rate of 3e-5 — P-0105 §3.2\n")
        code, out = self.run_cli()
        self.assertEqual([p.get("number") for p in out["problems"]], ["3e-5"])


class NumberMatching(unittest.TestCase):
    """A figure matches a figure: not a digit run inside another number, not a
    table / figure / section / equation label, not a reference number."""

    def test_a_decimal_never_matches_inside_another_number(self):
        self.assertFalse(cs.number_in("1.5", ["the invented decoder reaches 11.53 on the toy task"]))
        self.assertFalse(cs.number_in("1.5", ["version 21.5.3 of the toy library"]))
        self.assertTrue(cs.number_in("1.5", ["a 1.5 speedup on the toy task"]))

    def test_a_percentage_must_be_a_percentage(self):
        self.assertFalse(cs.number_in("12%", ["see Table 12 for the toy results"]))
        self.assertFalse(cs.number_in("12%", ["we use 12 toy GPUs"]))
        for t in ("improves by 12% over the toy baseline", "12 % fewer errors", "12 percent fewer",
                  "a 12\\% reduction", "un 12 por ciento menos"):
            self.assertTrue(cs.number_in("12%", [t]), t)
        self.assertTrue(cs.number_in("1,1%", ["a 1.1% gain"]))

    def test_labels_and_reference_numbers_are_not_figures(self):
        for t in ("as shown in Table 12.", "see Figure 12", "in Section 12", "Eq. (12) gives", "Fig. 12",
                  "prior work [12] showed", "prior work [3, 12, 15] showed", "Theorem 12 holds",
                  "Tabla 12 resume", "§12 trata"):
            self.assertFalse(cs.number_in("12", [t]), t)
        self.assertTrue(cs.number_in("12", ["the toy code uses 12 qubits per block"]))
        self.assertTrue(cs.number_in("12", ["Table 3 reports 12 logical qubits"]))   # the label elsewhere is fine

    def test_thousands_separators_still_match(self):
        self.assertTrue(cs.number_in("10000", ["over 10,000 toy samples"]))
        self.assertTrue(cs.number_in("10,000", ["over 10000 toy samples"]))

    def test_a_comma_before_three_digits_may_be_a_spanish_decimal(self):
        self.assertTrue(cs.number_in("12,345", ["the toy radius is $12.345\\ \\mu m$"]))
        self.assertTrue(cs.number_in("12,345", ["over 12345 toy samples"]))
        self.assertFalse(cs.number_in("12,345", ["a toy radius of 12.34"]))

    def test_latex_exponent_and_hyphenated_parameter_forms(self):
        self.assertTrue(cs.number_in("1e-4", ["a toy learning rate equal to $1e^{-4}$"]))
        self.assertFalse(cs.number_in("1e-4", ["a toy learning rate equal to $1e^{-5}$"]))
        self.assertTrue(cs.number_in("grado 6", ["two adjacent degree-$6$ toy vertices"]))
        self.assertFalse(cs.number_in("grado 6", ["two adjacent degree-$4$ toy vertices"]))

    def test_graph_names_theorem_labels_and_list_items_are_not_figures(self):
        s = ("1. El grafo K_{1,7} y K_{2,4}^{+} y C_{2k} y K_{2,2,3}′ y K₁,₇ no son toy-UDG "
             "(Teorema 5.2, Lema 6.1, Proposición 7.3); P_{MIS} = 0.31.")
        self.assertEqual(cs.numbers(s), ["0.31"])
        self.assertEqual(cs.numbers("14. **Opcionales:** una toy-red de 93 nodos"), ["93"])
        self.assertEqual(cs.numbers("el toy-modelo usa K_{12} nodos y 17 capas"), ["17"])



class PlotValuesAndSmallCounts(unittest.TestCase):
    """A value read off a plot is marked as such and must cite that figure; a small
    count with a unit is a result like any other."""

    def test_a_plot_reading_is_not_checked_literally_but_must_cite_its_figure(self):
        ok = "- Weak-scaling efficiency stays ≈0.8 (leído de la Figura 3, no literal) — P-0101 Figura 3"
        self.assertEqual(cs.numbers(ok), [])
        self.assertEqual(cs.plot_readings(ok), ["3"])
        bad = "- Weak-scaling efficiency stays ≈0.8 (leído de la Figura 3, no literal) — P-0101 §3.2"
        self.assertEqual(cs.plot_readings(bad), ["3"])
        self.assertEqual(cs.cited_figures(bad), set())

    def test_small_counts_with_a_unit_are_checked(self):
        self.assertEqual(cs.numbers("- Trained on 8 GPUs with 4 pipeline stages — P-0101 §3.2"),
                         ["8 GPUs", "4 pipeline stages"])
        self.assertEqual(cs.numbers("- Two facets, 3 ideas — P-0101 §3.2"), [])

    def test_number_contexts_name_the_source_sentence(self):
        units = ["We use 8 GPUs per node. The decoder reaches 1.1% at distance 15."]
        self.assertEqual(cs.number_contexts(["8 GPUs", "1.1%"], units),
                         {"8 GPUs": "We use 8 GPUs per node.", "1.1%": "The decoder reaches 1.1% at distance 15."})


if __name__ == "__main__":
    unittest.main()
