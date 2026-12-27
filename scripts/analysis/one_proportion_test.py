#!/usr/bin/env python3
"""Exact one-sample binomial test for mechanical experiment analysis.

For a claim about ONE proportion against a fixed rate ("at least 30% of the
sampled programs fail", "fewer than 5% of the runs crash"): given X successes
out of N trials and the reference rate p0, print the observed rate, its effect
against p0, the exact two-sided p-value, the Clopper-Pearson interval and a
plain verdict. This is what `run-experiment` step 5 calls when the frozen
`metric_kind` is `one_proportion`, so the frozen decision rule is applied
mechanically. `two_proportion_test.py` is for two groups; this one has no
control group: p0 is fixed in the preregistration, never estimated.

Standard library only.

Usage:
    python one_proportion_test.py X N --p0 0.10 --alpha 0.05 \\
        [--direction increase|decrease] [--min-effect 0.15] \\
        [--floor-effect 0.05] [--json]

Method:
    p-value  exact binomial, two-sided: min(1, 2 * min(P(X <= x), P(X >= x)))
             under Bin(N, p0) (the "doubled tail" convention)
    ci       Clopper-Pearson exact interval at level 1 - alpha
    effect   p_hat - p0, with se = sqrt(p_hat (1 - p_hat) / N): what
             `combine_effects.py` pools across replications

Verdict (with --direction AND --min-effect), as two_proportion_test.py:
    apoya       significant (p < alpha) in the predicted direction and
                |effect| >= min-effect
    refuta      not significant, OR significant in the wrong direction,
                OR |effect| <= floor-effect
    inconcluso  anything else
Without those flags only significativo / no_significativo is printed; the
caller must NOT infer support.

Exit codes: 0 ok, 2 invalid input.
"""

from __future__ import annotations

import argparse
import json
import math
import sys

__version__ = "1.0.1"   # 1.0.1: thresholds compared with a 1e-9 tolerance (12/40 - 0.10 is 0.19999999999999998); upper tail summed directly
EPS = 1e-9
METHOD = "exact one-sample binomial test (doubled tail), Clopper-Pearson interval"


def _log_pmf(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 0.0 if k == 0 else -math.inf
    if p >= 1.0:
        return 0.0 if k == n else -math.inf
    return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
            + k * math.log(p) + (n - k) * math.log1p(-p))


def cdf(x: int, n: int, p: float) -> float:
    """P(X <= x) for X ~ Bin(n, p)."""
    if x < 0:
        return 0.0
    if x >= n:
        return 1.0
    return min(1.0, math.fsum(math.exp(_log_pmf(k, n, p)) for k in range(x + 1)))


def sf(x: int, n: int, p: float) -> float:
    """P(X >= x) for X ~ Bin(n, p), summed over the upper tail (1 - cdf loses
    every digit once the tail is below ~1e-16)."""
    if x <= 0:
        return 1.0
    if x > n:
        return 0.0
    return min(1.0, math.fsum(math.exp(_log_pmf(k, n, p)) for k in range(x, n + 1)))


def _bisect(f, lo: float = 0.0, hi: float = 1.0) -> float:
    """The root of a function increasing on [lo, hi] (f(lo) < 0 < f(hi))."""
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if f(mid) < 0.0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def clopper_pearson(x: int, n: int, alpha: float) -> tuple[float, float]:
    a = alpha / 2.0
    lo = 0.0 if x == 0 else _bisect(lambda p: sf(x, n, p) - a)        # P(X >= x | p) = a/2
    hi = 1.0 if x == n else _bisect(lambda p: a - cdf(x, n, p))       # P(X <= x | p) = a/2
    return lo, hi


def one_proportion_test(x: int, n: int, p0: float, alpha: float) -> dict:
    if n <= 0:
        raise ValueError("N must be positive")
    if not 0 <= x <= n:
        raise ValueError("successes must satisfy 0 <= X <= N")
    if not 0.0 < p0 < 1.0:
        raise ValueError("p0 must be in (0, 1)")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    p_hat = x / n
    p_value = min(1.0, 2.0 * min(cdf(x, n, p0), sf(x, n, p0)))
    return {
        "p_hat": p_hat,
        "p0": p0,
        "effect": p_hat - p0,
        "se": math.sqrt(p_hat * (1.0 - p_hat) / n),
        "ci": list(clopper_pearson(x, n, alpha)),
        "p_value": p_value,
        "alpha": alpha,
        "significant": p_value < alpha,
    }


def classify(stats: dict, direction: str | None, min_effect: float | None,
             floor_effect: float) -> str:
    if direction is None or min_effect is None:
        return "significativo" if stats["significant"] else "no_significativo"
    eff = stats["effect"]
    correct = eff * (1.0 if direction == "increase" else -1.0) > 0.0
    mag = abs(eff)
    # p_hat - p0 is a float difference: 12/40 - 0.10 = 0.19999999999999998, so a frozen
    # T_apoyo of 0.20 must still be reached at p_hat = 0.30
    if stats["significant"] and correct and mag >= min_effect - EPS:
        return "apoya"
    if not stats["significant"] or not correct or mag <= floor_effect + EPS:
        return "refuta"
    return "inconcluso"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Exact one-sample binomial test (mechanical experiment analysis).")
    ap.add_argument("--version", action="version", version=f"one_proportion_test.py {__version__} ({METHOD})")
    ap.add_argument("x", type=int, help="successes")
    ap.add_argument("n", type=int, help="trials")
    ap.add_argument("--p0", type=float, required=True, help="the fixed reference rate frozen in the preregistration")
    ap.add_argument("--alpha", type=float, required=True, help="significance level, e.g. 0.05")
    ap.add_argument("--direction", choices=("increase", "decrease"), help="predicted direction of the rate against p0")
    ap.add_argument("--min-effect", type=float, dest="min_effect", help="T_apoyo: minimum |p_hat - p0| for 'apoya'")
    ap.add_argument("--floor-effect", type=float, dest="floor_effect", default=0.0,
                    help="T_refuta: |p_hat - p0| at or below this is 'refuta' (default 0.0)")
    ap.add_argument("--json", action="store_true", help="also print a 'RESULT_JSON: {...}' line")
    args = ap.parse_args(argv)
    try:
        s = one_proportion_test(args.x, args.n, args.p0, args.alpha)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    verdict = classify(s, args.direction, args.min_effect, args.floor_effect)
    print(f"observed: {args.x}/{args.n} = {s['p_hat']:.6f}  (p0 = {args.p0:g})")
    print(f"effect (p_hat - p0): {s['effect']:+.6f}  se = {s['se']:.6f}")
    print(f"Clopper-Pearson {1 - args.alpha:.0%} CI: [{s['ci'][0]:.6f}, {s['ci'][1]:.6f}]")
    print(f"p-value (exact, two-sided): {s['p_value']:.6g}")
    print(f"alpha = {args.alpha:g}  ->  {'significant' if s['significant'] else 'not significant'}")
    if args.direction is None or args.min_effect is None:
        print(f"verdict: {verdict}  (statistical only -- no --direction/--min-effect -- do NOT infer support)")
    else:
        print(f"verdict: {verdict}  (direction={args.direction}, min-effect={args.min_effect:g}, "
              f"floor-effect={args.floor_effect:g})")
    if args.json:
        out = dict(s, verdict=verdict, direction=args.direction, min_effect=args.min_effect,
                   floor_effect=args.floor_effect, x=args.x, n=args.n)
        print("RESULT_JSON: " + json.dumps(out, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
