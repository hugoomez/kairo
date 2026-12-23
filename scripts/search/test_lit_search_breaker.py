"""A source that answers 429 to several queries in a row is not asked again in
the same run: the rest of its queries are lost at once (degraded coverage)
instead of each spending its retries. Invented plan and records only."""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_lit_search import PLAN, Base, FakeWeb, ls  # noqa: E402

MANY = {**PLAN, "sources": ["s2", "openalex"],
        "facets": [{"id": "A", "term": "toy code", "synonyms": ["invented code", "made-up code", "fake code"]},
                   {"id": "B", "term": "toy decoder", "synonyms": ["invented decoder", "made-up decoder"]}]}


class FlakyS2(FakeWeb):
    """Semantic Scholar answers 429 to the first `n` calls, then works."""

    def __init__(self, n):
        super().__init__()
        self.n = n

    def __call__(self, url, headers):
        if urllib.parse.urlsplit(url).netloc == "api.semanticscholar.org" and self.n > 0:
            self.n -= 1
            self.urls.append(url)
            raise ls.net.HttpError(url, 429, "Too Many Requests")
        return super().__call__(url, headers)


def s2_calls(web):
    return [u for u in web.urls if "semanticscholar" in u]


class Breaker(Base):
    def setUp(self):
        super().setUp()
        os.environ.pop("SEMANTIC_SCHOLAR_API_KEY", None)      # Base restores the environment
        self.plan.write_text(json.dumps(MANY), encoding="utf-8")

    def queries(self):
        return json.loads((self.run_dir / "queries.json").read_text(encoding="utf-8"))

    def test_three_429_in_a_row_stop_the_source(self):
        web = FakeWeb(fail_hosts=("api.semanticscholar.org",))
        code, out = self.run_search(web)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(s2_calls(web)), ls.BREAKER_429)
        s2 = [q for q in self.queries() if q["source"] in ("s2", "s2-anchor")]
        self.assertGreater(len(s2), ls.BREAKER_429)
        self.assertTrue(all(q["error"] for q in s2))
        skipped = [q for q in s2 if "no se pidió" in q["error"]]
        self.assertEqual(len(skipped), len(s2) - ls.BREAKER_429)
        self.assertTrue(all("SEMANTIC_SCHOLAR_API_KEY" in q["error"] for q in skipped))
        self.assertTrue(any("no se pidió" in x for x in out["lost"]))
        oa = [q for q in self.queries() if q["source"] == "openalex"]
        self.assertTrue(oa and not any(q["error"] for q in oa))     # other sources untouched

    def test_fewer_failures_in_a_row_keep_asking(self):
        web = FlakyS2(ls.BREAKER_429 - 1)
        code, out = self.run_search(web)
        self.assertEqual(code, 0, out)
        s2 = [q for q in self.queries() if q["source"] in ("s2", "s2-anchor")]
        lost = [q for q in s2 if q["error"]]
        self.assertEqual(len(lost), ls.BREAKER_429 - 1)
        self.assertFalse(any("no se pidió" in q["error"] for q in lost))


if __name__ == "__main__":
    import unittest
    unittest.main()
