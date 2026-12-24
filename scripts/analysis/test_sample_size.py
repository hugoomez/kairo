import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sample_size as ss  # noqa: E402
from sample_size import cohens_h, required_n  # noqa: E402


class TestCohensH(unittest.TestCase):
    def test_zero_when_proportions_equal(self):
        self.assertAlmostEqual(cohens_h(0.4, 0.4), 0.0, places=9)

    def test_antisymmetric(self):
        h_ab = cohens_h(0.3, 0.5)
        h_ba = cohens_h(0.5, 0.3)
        self.assertAlmostEqual(h_ab, -h_ba, places=9)

    def test_matches_known_reference_value(self):
        # h for p1=0.5, p2=0.6 is a commonly cited small-to-medium effect
        expected = 2 * math.asin(math.sqrt(0.6)) - 2 * math.asin(math.sqrt(0.5))
        self.assertAlmostEqual(cohens_h(0.5, 0.6), expected, places=9)


class TestRequiredN(unittest.TestCase):
    def test_cohen_1988_reference_table_value(self):
        # Cohen (1988) Table 6.4.1: h=0.2, alpha=.05 two-sided, power=.80
        # -> n=392 per group (the ceiling of 392.4 is 393). Two groups: the
        # arcsine difference has variance 2/n. Same scale as d = 0.2 -> 393.
        result = required_n(0.2, 0.05, 0.80)
        self.assertEqual(result["n_per_group"], 393)
        self.assertEqual(result["n_total"], 786)

    def test_two_groups_need_twice_one_sample(self):
        # 0.5 vs 0.6, power .80: ~388 per group (the textbook two-proportion N)
        h = cohens_h(0.5, 0.6)
        self.assertIn(required_n(h, 0.05, 0.80)["n_per_group"], (388, 389))
        one = required_n(h, 0.05, 0.80, one_sample=True)
        self.assertEqual((one["n_total"], one["one_sample"]), (one["n_per_group"], True))
        self.assertIn(one["n_total"], (194, 195))

    def test_one_sample_against_a_fixed_rate(self):
        # 30% against 10%, alpha .05 two-sided, power .90 -> 40
        h = cohens_h(0.10, 0.30)
        self.assertEqual(required_n(h, 0.05, 0.90, one_sample=True)["n_total"], 40)

    def test_larger_effect_needs_fewer_subjects(self):
        small = required_n(0.2, 0.05, 0.80)["n_per_group"]
        large = required_n(0.5, 0.05, 0.80)["n_per_group"]
        self.assertLess(large, small)

    def test_higher_power_needs_more_subjects(self):
        lo = required_n(0.3, 0.05, 0.80)["n_per_group"]
        hi = required_n(0.3, 0.05, 0.95)["n_per_group"]
        self.assertLess(lo, hi)

    def test_rejects_zero_effect(self):
        with self.assertRaises(ValueError):
            required_n(0.0, 0.05, 0.80)

    def test_rejects_bad_alpha(self):
        with self.assertRaises(ValueError):
            required_n(0.2, 1.5, 0.80)
        with self.assertRaises(ValueError):
            required_n(0.2, 0.0, 0.80)

    def test_rejects_bad_power(self):
        with self.assertRaises(ValueError):
            required_n(0.2, 0.05, 1.0)


class ContinuousMetric(unittest.TestCase):
    def test_cohen_1988_table_2_4_1(self):
        self.assertEqual(ss.required_n_d(0.5, 0.05, 0.80)["n_per_group"], 64)
        self.assertEqual(ss.required_n_d(0.8, 0.05, 0.80)["n_per_group"], 26)
        self.assertEqual(ss.required_n_d(0.2, 0.05, 0.80)["n_per_group"], 394)

    def test_paired_counts_pairs(self):
        r = ss.required_n_d(0.5, 0.05, 0.80, paired=True)
        self.assertEqual((r["n_pairs"], r["n_total"]), (34, 34))

    def test_rejects_zero_d(self):
        with self.assertRaises(ValueError):
            ss.required_n_d(0.0, 0.05, 0.8)


if __name__ == "__main__":
    unittest.main()
