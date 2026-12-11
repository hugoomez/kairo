"""Tests for net.py (retry convention, redaction) and vaultnotes.py (frontmatter).

Run: python -m unittest discover -s scripts/citations -p "test_*.py"
"""

import io
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import net  # noqa: E402
import vaultnotes as vn  # noqa: E402


class FakeResp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, retry_after=None):
    hdrs = {"Retry-After": retry_after} if retry_after else {}
    return urllib.error.HTTPError("https://x.test/", code, "err", hdrs, None)


class TestNet(unittest.TestCase):
    def setUp(self):
        self.sleeps = []
        p = mock.patch.object(net, "sleep", side_effect=self.sleeps.append)
        p.start()
        self.addCleanup(p.stop)
        net._last_call.clear()
        no_jitter = mock.patch.object(net, "rand", lambda: 0.0)   # exact waits, unless a test says
        no_jitter.start()
        self.addCleanup(no_jitter.stop)
        shared = mock.patch.object(net, "SHARED_DIR", None)      # per-process spacing only, unless a test says
        shared.start()
        self.addCleanup(shared.stop)

    def test_spacing_holds_across_processes(self):
        """Two scripts running at once share one host's spacing (arXiv: 3 s)."""
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(net, "SHARED_DIR", Path(d)), \
                mock.patch.object(net, "wallclock", side_effect=iter([500.0, 501.0, 503.0]).__next__), \
                mock.patch("urllib.request.urlopen", side_effect=[FakeResp(b"1"), FakeResp(b"2")]):
            net.get("https://export.arxiv.org/api/query?id_list=1")
            net._last_call.clear()                                   # another process: no memory of the first
            net.get("https://export.arxiv.org/api/query?id_list=2")
        self.assertEqual(self.sleeps, [2.0])

    def test_a_busy_shared_lock_never_skips_the_spacing(self):
        """When the shared lock stays held past its deadline, the request still waits
        the host's full spacing: nothing proves another process did not just call."""
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(net, "SHARED_DIR", Path(d)), \
                mock.patch.object(net.time, "monotonic", side_effect=[0.0, 100.0]), \
                mock.patch("urllib.request.urlopen", side_effect=[FakeResp(b"1")]):
            (Path(d) / "export.arxiv.org.lock").write_text("", encoding="utf-8")   # held by someone else
            net.get("https://export.arxiv.org/api/query?id_list=1")
        self.assertEqual(self.sleeps, [3.0])

    def test_redact(self):
        self.assertEqual(net.redact("https://api.openalex.org/works?api_key=SECRET123&x=1"),
                         "https://api.openalex.org/works?api_key=***&x=1")

    def test_error_message_never_contains_key(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(403)):
            with self.assertRaises(net.HttpError) as cm:
                net.get("https://api.openalex.org/works/doi:10.1/x?api_key=SECRET123")
        self.assertNotIn("SECRET123", str(cm.exception))

    def test_retries_429_then_succeeds(self):
        seq = [http_error(429), http_error(503), FakeResp(b"ok")]
        with mock.patch("urllib.request.urlopen", side_effect=seq):
            self.assertEqual(net.get("https://x.test/a"), b"ok")
        self.assertEqual(self.sleeps, [5.0, 15.0])

    def test_backoff_waits_get_jitter_but_retry_after_does_not(self):
        """Up to 50 % of a backoff wait is added at random, so throttled scripts do not
        retry in lockstep; a server's Retry-After is obeyed as given."""
        seq = [http_error(429), http_error(429, "2"), FakeResp(b"ok")]
        with mock.patch.object(net, "rand", lambda: 0.5), mock.patch("urllib.request.urlopen", side_effect=seq):
            net.get("https://x.test/a")
        self.assertEqual(self.sleeps, [6.25, 2.0])

    def test_three_attempts_then_raise(self):
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(500)] * 3) as m:
            with self.assertRaises(net.HttpError) as cm:
                net.get("https://x.test/a")
        self.assertEqual(m.call_count, 3)
        self.assertEqual(cm.exception.code, 500)

    def test_404_not_retried(self):
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(404)]) as m:
            with self.assertRaises(net.HttpError) as cm:
                net.get("https://x.test/a")
        self.assertEqual(m.call_count, 1)
        self.assertTrue(cm.exception.not_found)

    def test_retry_after_honoured_and_capped(self):
        seq = [http_error(429, "2"), http_error(429, "999"), FakeResp(b"ok")]
        with mock.patch("urllib.request.urlopen", side_effect=seq):
            net.get("https://x.test/a")
        self.assertEqual(self.sleeps, [2.0, 60.0])

    def test_gzip_body_is_bounded_after_decompression(self):
        """A small compressed body that inflates past max_bytes is refused, not kept."""
        import gzip as _gz
        bomb = _gz.compress(b"0" * 5000)
        resp = FakeResp(bomb)
        resp.headers = {"Content-Encoding": "gzip"}
        with mock.patch("urllib.request.urlopen", side_effect=[resp]):
            with self.assertRaises(net.HttpError) as cm:
                net.get("https://x.test/a", max_bytes=1000)
        self.assertIn("decompressed", str(cm.exception))
        ok = FakeResp(_gz.compress(b"hello"))
        ok.headers = {"Content-Encoding": "gzip"}
        with mock.patch("urllib.request.urlopen", side_effect=[ok]):
            self.assertEqual(net.get("https://x.test/a", max_bytes=1000), b"hello")

    def test_host_spacing(self):
        clock = iter([100.0, 100.5, 103.0])
        with mock.patch.object(net, "monotonic", side_effect=lambda: next(clock)), \
             mock.patch("urllib.request.urlopen", side_effect=[FakeResp(b"1"), FakeResp(b"2")]):
            net.get("https://export.arxiv.org/api/query?id_list=1")
            net.get("https://export.arxiv.org/api/query?id_list=2")
        self.assertEqual(self.sleeps, [2.5])


class TestUserAgent(unittest.TestCase):
    def test_the_agent_names_the_project_and_a_contact_when_there_is_one(self):
        with mock.patch.dict("os.environ", {"KAIRO_MAILTO": "lab@example.invalid"}):
            ua = net.user_agent("kairo-test/1.0")
        self.assertTrue(ua.startswith("kairo-test/1.0 (+https://github.com/hugoomez/kairo"), ua)
        self.assertIn("mailto:lab@example.invalid", ua)
        self.assertNotIn("Mozilla", ua)
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertNotIn("mailto", net.user_agent("kairo-test/1.0"))


class TestVaultNotes(unittest.TestCase):
    NOTE = ('---\nid: P-0001\ntitle: "Hello: world"\nauthors: ["Doe, Jane", "Roe, R."]\n'
            'doi:\nlinked_papers: [P-0001, P-0002]\n---\n\n## Body\ntext\n')

    def test_split_and_get(self):
        fm, body = vn.split_frontmatter(self.NOTE)
        self.assertEqual(vn.fm_get(fm, "title"), "Hello: world")
        self.assertIsNone(vn.fm_get(fm, "doi"))
        self.assertIsNone(vn.fm_get(fm, "absent"))
        self.assertIn("## Body", body)

    def test_flow_list(self):
        self.assertEqual(vn.parse_flow_list('["Doe, Jane", "Roe, R."]'), ["Doe, Jane", "Roe, R."])
        self.assertEqual(vn.parse_flow_list("[P-0001, P-0002]"), ["P-0001", "P-0002"])
        self.assertEqual(vn.parse_flow_list("[]"), [])
        self.assertEqual(vn.parse_flow_list(None), [])

    def test_send_never_variants(self):
        for ln in ("send: never", "send: NEVER", 'send: "never"', "send: 'Never'  # private",
                   "Send : never", "send:never"):
            self.assertTrue(vn.is_send_never([ln]), ln)
        for ln in ("send: always", "send:", "send: never-ever", "resend: never", "# send: never"):
            self.assertFalse(vn.is_send_never([ln]), ln)

    def test_send_never_agrees_with_send_guard(self):
        # found at integration review: the two detectors diverged, so a note send_guard
        # blocks could still have its title / DOI sent to OpenAlex
        import send_guard  # on sys.path via vaultnotes
        texts = ["---\nsend: \"never'\n---\n", "---\nid: P-0001\nsend: never\n",
                 "---\nsend: never\n---\n", "---\nsend: always\n---\n", "no frontmatter\n"]
        for t in texts:
            self.assertEqual(vn.text_is_send_never(t), send_guard.frontmatter_says_never(t), t)
        self.assertTrue(vn.text_is_send_never("---\nid: P-0001\nsend: never\n"))   # unterminated

    def test_set_fields_replaces_and_appends(self):
        text = vn.set_fields(self.NOTE, {"resolved": True, "openalex_id": "W1", "doi": ""})
        fm, body = vn.split_frontmatter(text)
        self.assertIn("resolved: true", fm)
        self.assertIn("openalex_id: W1", fm)
        self.assertIn("doi:", fm)
        self.assertEqual(sum(1 for ln in fm if ln.startswith("doi")), 1)
        self.assertEqual(body, vn.split_frontmatter(self.NOTE)[1])
        again = vn.set_fields(text, {"resolved": False, "openalex_id": ""})
        fm2, _ = vn.split_frontmatter(again)
        self.assertIn("resolved: false", fm2)
        self.assertIn("openalex_id:", fm2)
        self.assertEqual(sum(1 for ln in fm2 if ln.startswith("resolved")), 1)

    def test_set_fields_quotes(self):
        text = vn.set_fields(self.NOTE, {"resolution_evidence": 'a "b": c'})
        self.assertIn("resolution_evidence: \"a 'b': c\"", text)

    def test_append_revision_creates_section(self):
        out = vn.append_revision_line(self.NOTE, "- 2026-01-01 — x")
        self.assertTrue(out.startswith(self.NOTE.rstrip("\n")))
        self.assertTrue(out.rstrip().endswith("## Revisión de vigencia\n\n- 2026-01-01 — x"))

    def test_append_revision_existing_section_is_append_only(self):
        base = self.NOTE + "\n## Revisión de vigencia\n\n- 2025-01-01 — old\n\n## Otra\nzzz\n"
        out = vn.append_revision_line(base, "- 2026-01-01 — new")
        self.assertIn("- 2025-01-01 — old\n- 2026-01-01 — new\n\n## Otra\nzzz", out)
        self.assertEqual(out.replace("- 2026-01-01 — new\n", ""), base)


if __name__ == "__main__":
    unittest.main()
