"""Tests for one_proportion_test.py (exact binomial test against a fixed rate)."""
import contextlib
import io
import json
import unittest

import one_proportion_test as opt


class ExactBinomial(unittest.TestCase):
    def test_two_sided_p_value_matches_the_textbook_case(self):
        # Bin(20, 0.5): P(X <= 7) = 0.131588 -> two-sided p = 0.263176
        s = opt.one_proportion_test(7, 20, 0.5, 0.05)
        self.assertAlmostEqual(s["p_value"], 0.263176, places=5)
        self.assertFalse(s["significant"])

    def test_clopper_pearson_interval(self):
        # 7/20, 95%: (0.1539, 0.5922), the standard exact interval
        lo, hi = opt.one_proportion_test(7, 20, 0.5, 0.05)["ci"]
        self.assertAlmostEqual(lo, 0.1539, places=4)
        self.assertAlmostEqual(hi, 0.5922, places=4)

    def test_edges_have_closed_interval_ends(self):
        self.assertEqual(opt.one_proportion_test(0, 10, 0.2, 0.05)["ci"][0], 0.0)
        self.assertEqual(opt.one_proportion_test(10, 10, 0.2, 0.05)["ci"][1], 1.0)

    def test_effect_and_se_are_poolable(self):
        s = opt.one_proportion_test(12, 40, 0.1, 0.05)
        self.assertAlmostEqual(s["effect"], 0.2)
        self.assertAlmostEqual(s["se"], (0.3 * 0.7 / 40) ** 0.5)
        self.assertTrue(s["significant"])

    def test_invalid_input(self):
        for args in ((5, 0, 0.5), (11, 10, 0.5), (3, 10, 0.0), (3, 10, 1.0)):
            with self.assertRaises(ValueError):
                opt.one_proportion_test(*args, 0.05)


class Verdict(unittest.TestCase):
    def v(self, x, n, p0=0.1, direction="increase", min_effect=0.15, floor=0.05):
        return opt.classify(opt.one_proportion_test(x, n, p0, 0.05), direction, min_effect, floor)

    def test_apoya_when_significant_in_direction_and_large_enough(self):
        self.assertEqual(self.v(12, 40), "apoya")              # 0.30 - 0.10 = 0.20 >= 0.15

    def test_refuta_when_not_significant_or_at_the_floor(self):
        self.assertEqual(self.v(5, 40), "refuta")              # 0.125: not significant
        self.assertEqual(self.v(2, 40, direction="decrease", min_effect=0.05, floor=0.0), "refuta")  # p ~ 0.45

    def test_inconcluso_when_significant_but_small(self):
        self.assertEqual(self.v(10, 40, min_effect=0.2), "inconcluso")   # 0.25: p < .05, 0.15 < 0.20

    def test_without_rule_only_a_statistical_verdict(self):
        s = opt.one_proportion_test(12, 40, 0.1, 0.05)
        self.assertEqual(opt.classify(s, None, None, 0.0), "significativo")


class FloatEdges(unittest.TestCase):
    def test_a_threshold_equal_to_the_effect_is_reached(self):
        # 12/40 - 0.10 = 0.19999999999999998 in floating point
        s = opt.one_proportion_test(12, 40, 0.1, 0.05)
        self.assertEqual(opt.classify(s, "increase", 0.20, 0.05), "apoya")
        s = opt.one_proportion_test(6, 40, 0.1, 0.05)       # 0.15 - 0.10 at the floor
        self.assertEqual(opt.classify(s, "increase", 0.20, 0.05), "refuta")

    def test_a_far_tail_keeps_its_digits(self):
        p = opt.one_proportion_test(30, 40, 0.1, 0.05)["p_value"]
        self.assertGreater(p, 0.0)
        self.assertLess(p, 1e-15)
        # direct check: 2 * sum_{k>=30} C(40,k) .1^k .9^(40-k)
        import math
        exact = 2 * sum(math.comb(40, k) * 0.1 ** k * 0.9 ** (40 - k) for k in range(30, 41))
        self.assertAlmostEqual(p / exact, 1.0, places=9)


class Cli(unittest.TestCase):
    def test_json_line(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = opt.main(["12", "40", "--p0", "0.1", "--alpha", "0.05", "--direction", "increase",
                             "--min-effect", "0.15", "--floor-effect", "0.05", "--json"])
        self.assertEqual(code, 0)
        line = [x for x in buf.getvalue().splitlines() if x.startswith("RESULT_JSON: ")][0]
        out = json.loads(line.removeprefix("RESULT_JSON: "))
        self.assertEqual((out["verdict"], out["x"], out["n"], out["p0"]), ("apoya", 12, 40, 0.1))

    def test_bad_input_exits_2(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(opt.main(["50", "40", "--p0", "0.1", "--alpha", "0.05"]), 2)


if __name__ == "__main__":
    unittest.main()
