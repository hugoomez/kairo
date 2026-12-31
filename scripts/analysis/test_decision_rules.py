"""Tests for decision_rules.py. Run: python -m unittest scripts/analysis/test_decision_rules.py

Every rule here is invented."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import decision_rules as dr  # noqa: E402

BAD = {"variables": {"k": [0, 10], "n": [36, 40]}, "restricciones": ["k <= n"],
       "intervalo": {"metodo": "wilson", "conf": 0.95, "k": "k", "n": "n"},
       "ramas": [{"id": "R1", "si": "hi < 0.10"}, {"id": "R2", "si": "lo >= 0.05"},
                 {"id": "R3", "si": "hi >= 0.10 and lo < 0.05"}],
       "prediccion": {"k": 4, "n": 40}, "espera": "R2"}


class TestDecisionRules(unittest.TestCase):
    def test_a_prediction_that_lands_in_the_residual_branch_is_reported(self):
        r = dr.check(BAD)
        self.assertFalse(r["ok"])
        self.assertEqual(r["prediccion"]["ramas"], ["R3"])
        self.assertFalse(r["prediccion"]["cae_donde_espera"])

    def test_known_bounds_make_a_branch_unreachable(self):
        rules = dict(BAD, restricciones=["k <= n", "k >= 4"], prediccion={"k": 5, "n": 40})
        r = dr.check(rules)
        self.assertIn("R1", r["inalcanzables"])

    def test_gaps_and_overlaps(self):
        rules = {"variables": {"d": [0, 3]}, "ramas": [{"id": "A", "si": "d == 0"}, {"id": "B", "si": "d >= 2"},
                                                        {"id": "C", "si": "d >= 3"}]}
        r = dr.check(rules)
        self.assertEqual(r["n_huecos"], 1)
        self.assertEqual(r["huecos"][0], {"d": 1})
        self.assertEqual(r["n_solapes"], 1)
        r = dr.check(dict(rules, orden="primera"))
        self.assertEqual(r["n_solapes"], 0)
        self.assertIn("C", r["inalcanzables"])

    def test_a_clean_rule_passes(self):
        rules = {"variables": {"k": [0, 40], "n": [40, 40]},
                 "intervalo": {"metodo": "clopper", "conf": 0.95, "k": "k", "n": "n"},
                 "ramas": [{"id": "bajo", "si": "k <= 3"}, {"id": "medio", "si": "k >= 4 and k <= 8"},
                           {"id": "alto", "si": "k >= 9"}], "prediccion": {"k": 4, "n": 40}, "espera": "medio"}
        self.assertTrue(dr.check(rules)["ok"])

    def test_only_arithmetic_and_comparisons_are_evaluated(self):
        for cond in ("__import__('os')", "k.real > 0", "[k] == [1]", "'a' == 'a'", "open('x')", "z > 1"):
            with self.assertRaises(dr.Refused):
                dr.check({"variables": {"k": [0, 1]}, "ramas": [{"id": "A", "si": cond}]})

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.json"
            p.write_text(json.dumps(BAD), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(dr.main(["check", "--rules", str(p)]), 4)
            self.assertIn("la predicción cae en", buf.getvalue())
            p.write_text("{\"variables\": {}}", encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(dr.main(["check", "--rules", str(p)]), 3)


if __name__ == "__main__":
    unittest.main()
