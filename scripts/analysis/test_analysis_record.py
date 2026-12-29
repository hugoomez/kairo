"""Tests for analysis_record.py. Run: python -m unittest scripts/analysis/test_analysis_record.py

Every id, number and sentence here is invented (E-0931, a toy count of 7/30)."""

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
sys.path.insert(0, str(HERE.parent / "traces"))
import analysis_record as ar  # noqa: E402
import trace_index as ti  # noqa: E402

EXP = """---
id: E-0931
hypothesis: H-0931
analysis_plan: frequentist
metric_kind: one_proportion
frozen_at: 2031-05-01T10:00:00Z
---

## Plan de análisis

Métrica primaria: proporción k/N de unidades inventadas con el defecto, p0 = 0.1,
alpha = 0.05, T_apoyo 0.15, T_refuta 0.03, como mucho 2 unidades no deterministas.
"""

CMD = ["one_proportion_test.py", "7", "30", "--p0", "0.1", "--alpha", "0.05", "--direction",
       "increase", "--min-effect", "0.15", "--floor-effect", "0.03"]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.exp = self.tmp / "E-0931.md"
        self.exp.write_text(EXP, encoding="utf-8")
        self.index = self.tmp / "trazas" / "index.jsonl"
        self.out = self.tmp / "resultados" / "conteo.csv"
        self.out.parent.mkdir()
        self.out.write_text("unidad,clase\nu1,b\n", encoding="utf-8")
        for rid, cell in (("E-0931-run01", "lote 1"), ("E-0931-run02", "lote 2")):
            ti.append(self.index, ti.start_entry("E-0931", rid, "confirmatory", "test", cell=cell,
                                                 started_at="2031-05-02T10:00:00Z"))
            ti.append(self.index, ti.end_entry(ti.load(self.index), rid, "completed", True, "test",
                                               ended_at="2031-05-02T11:00:00Z"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, *extra, reason=None):
        args = ["build", "--experiment", str(self.exp), "--metric-name", "proporción inventada",
                "--param", "max_no_deterministas=2", "--input", str(self.out), *extra]
        if reason:
            args += ["--reason", reason]
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = ar.main(args + ["--", *CMD])
        return code, buf.getvalue()

    def record(self):
        return json.loads((self.tmp / "trazas" / "E-0931.analysis.json").read_text(encoding="utf-8"))


class TestBuild(Base):
    def test_values_come_from_the_script_and_the_trace(self):
        code, _ = self.build()
        self.assertEqual(code, 0)
        rec = self.record()
        self.assertEqual(rec["generated_by"], ar.TOOL)
        self.assertEqual(rec["result"]["x"], 7)
        self.assertEqual(rec["primary_metric"]["value"], rec["result"]["p_hat"])
        self.assertEqual(rec["primary_metric"]["thresholds"], {"T_apoyo": 0.15, "T_refuta": 0.03})
        self.assertEqual(rec["runs_in_analysis"], ["E-0931-run01", "E-0931-run02"])
        # one traced run per cell, never the number of units
        self.assertEqual(rec["cells"], {"lote 1": {"n_completed": 1}, "lote 2": {"n_completed": 1}})
        self.assertTrue(rec["script"].startswith("one_proportion_test.py@"))

    def test_parameters_are_numeric_constants_only(self):
        self.build()
        params = self.record()["parameters_used"]
        self.assertEqual(set(params), {"alpha", "p0", "min_effect", "floor_effect", "max_no_deterministas"})
        self.assertTrue(all(p["chosen_on"] == "frozen" for p in params.values()))
        rec = self.record()
        self.assertEqual(rec["options"], {"direction": "increase"})
        self.assertEqual(rec["data"]["positional"], [7, 30])

    def test_non_numeric_param_is_refused(self):
        args = ["build", "--experiment", str(self.exp), "--metric-name", "m", "--param", "clases=a:3", "--", *CMD]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(ar.main(args), 3)

    def test_only_mechanical_scripts_run(self):
        args = ["build", "--experiment", str(self.exp), "--metric-name", "m", "--", "otro.py", "1"]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(ar.main(args), 3)

    def test_a_second_build_needs_a_reason_and_keeps_the_old_record(self):
        self.build()
        first = (self.tmp / "trazas" / "E-0931.analysis.json").read_bytes()
        code, _ = self.build()
        self.assertEqual(code, 3)
        code, _ = self.build(reason="registro inventado corregido")
        self.assertEqual(code, 0)
        rec = self.record()
        self.assertEqual(rec["revision"], 2)
        self.assertEqual(rec["supersedes"]["reason"], "registro inventado corregido")
        hist = (self.tmp / "trazas" / "E-0931.analysis.history.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(hist), 1)
        import hashlib
        self.assertEqual(json.loads(hist[0])["sha256"], hashlib.sha256(first).hexdigest())

    def test_no_run_in_analysis_is_refused(self):
        entries = ti.load(self.index)
        for e in list(entries):
            if e["event"] == "end":
                ti.append(self.index, ti.correction_entry(ti.load(self.index), e["seq"], "inventado", "test",
                                                          {"entered_analysis": None}))
        code, _ = self.build()
        self.assertEqual(code, 3)


class TestVerify(Base):
    def test_a_built_record_reproduces(self):
        self.build()
        self.assertEqual(ar.verify_record(self.exp, self.record()), [])

    def test_a_changed_result_is_critical(self):
        self.build()
        rec = self.record()
        rec["result"]["verdict"] = "apoya"
        kinds = {p["kind"]: p["severity"] for p in ar.verify_record(self.exp, rec)}
        self.assertEqual(kinds.get("result_not_reproduced"), "crítico")

    def test_a_changed_input_is_critical(self):
        self.build()
        self.out.write_text("unidad,clase\nu1,c\n", encoding="utf-8")
        kinds = {p["kind"]: p["severity"] for p in ar.verify_record(self.exp, self.record())}
        self.assertEqual(kinds.get("input_changed"), "crítico")

    def test_a_crlf_checkout_is_not_a_changed_input(self):
        self.build()
        self.out.write_bytes(self.out.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(ar.verify_record(self.exp, self.record()), [])

    def test_a_hand_written_record_is_flagged(self):
        kinds = {p["kind"] for p in ar.verify_record(self.exp, {"schema": ar.SCHEMA})}
        self.assertEqual(kinds, {"record_hand_written"})

    def test_a_trace_change_after_the_build_is_reported(self):
        self.build()
        ti.append(self.index, ti.start_entry("E-0931", "E-0931-run03", "confirmatory", "test", cell="lote 3"))
        ti.append(self.index, ti.end_entry(ti.load(self.index), "E-0931-run03", "completed", True, "test"))
        kinds = {p["kind"] for p in ar.verify_record(self.exp, self.record())}
        self.assertIn("trace_changed", kinds)


if __name__ == "__main__":
    unittest.main()
