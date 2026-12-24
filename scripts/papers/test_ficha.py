"""Tests for ficha.py: a paper's reading card keeps only items whose quote is the
paper's own text under its locator. Invented fixture paper P-0901 only."""

from __future__ import annotations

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
sys.path.insert(0, str(HERE.parent / "ledger"))
import ficha  # noqa: E402
from test_verifier_scripts import build_fixture  # noqa: E402

REPLY = {"paper": "P-0901", "items": [
    {"kind": "resultado", "claim": "Boosting the precursor speeds the transition by about 30%.",
     "quote": "Boosting the precursor speeds up the transition by ~30% (Table 1).", "locator": "§3.2"},
    {"kind": "resultado", "claim": "The lead time follows a power law.",
     "quote": "The precursor rises before the transition; lead time follows a power law", "locator": "§3.1"},
    {"kind": "resultado", "claim": "It speeds the transition by 45%.",
     "quote": "Boosting the precursor speeds up the transition by ~30% (Table 1).", "locator": "§3.2"},
    {"kind": "método", "claim": "Invented method.", "quote": "We invented a decoder that nobody wrote here",
     "locator": "§3.1"},
    {"kind": "resultado", "claim": "Wrong place.",
     "quote": "Boosting the precursor speeds up the transition by ~30% (Table 1).", "locator": "§3.1"},
    {"kind": "opinión", "claim": "x", "quote": "y y y y y y", "locator": "§3.1"}]}


class Ficha(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kairo-ficha-"))
        self.vault = build_fixture(self.tmp)["vault"]
        self.note = next((self.vault / "Papers").glob("P-0901*.md"))
        self.note.write_text(self.note.read_text(encoding="utf-8").replace(
            "title: A synthetic", "fulltext: full\nprojects: [PROJ-900]\ntitle: A synthetic"), encoding="utf-8")
        self.reply = self.tmp / "reply.txt"
        self.reply.write_text("Card.\n```json\n" + json.dumps(REPLY) + "\n```\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ficha.main(list(args))
        return code, json.loads(buf.getvalue())

    def test_only_items_with_the_papers_own_words_under_their_locator_are_kept(self):
        code, out = self.cli("write", "--vault", str(self.vault), "--id", "P-0901", "--reply", str(self.reply),
                             "--model", "claude-sonnet-5-5")
        self.assertEqual((code, out["kept"]), (0, 2), out)
        reasons = " | ".join(d["why"] for d in out["dropped"])
        self.assertIn("45", reasons)                                  # a number the quote does not hold
        self.assertIn("no aparece literalmente", reasons)             # invented / wrong locator
        self.assertIn("tipo desconocido", reasons)
        card = (self.vault / "Papers" / "_fichas" / "P-0901.md").read_text(encoding="utf-8")
        self.assertIn("citable: false", card)
        self.assertIn("— P-0901 §3.2", card)
        self.assertIn("## Descartados por el script", card)
        self.assertNotIn("We invented a decoder", card.split("## Descartados")[0])

    def test_status_finds_missing_current_and_stale_cards(self):
        code, out = self.cli("status", "--vault", str(self.vault), "--project", "PROJ-900")
        self.assertEqual([x["state"] for x in out["to_card"]], ["falta"])
        self.cli("write", "--vault", str(self.vault), "--id", "P-0901", "--reply", str(self.reply),
                 "--model", "m")
        self.assertEqual(self.cli("status", "--vault", str(self.vault), "--ids", "P-0901")[1]["vigentes"], 1)
        self.note.write_text(self.note.read_text(encoding="utf-8").replace("Appendix paragraph.", "Rebuilt text."),
                             encoding="utf-8")
        self.assertEqual(self.cli("status", "--vault", str(self.vault), "--ids", "P-0901")[1]["to_card"][0]["state"],
                         "caducada")

    def test_abstract_only_and_send_never_notes_get_no_card(self):
        self.note.write_text(self.note.read_text(encoding="utf-8").replace("fulltext: full", "fulltext: abstract-only"),
                             encoding="utf-8")
        code, out = self.cli("write", "--vault", str(self.vault), "--id", "P-0901", "--reply", str(self.reply),
                             "--model", "m")
        self.assertEqual(code, 2)
        self.note.write_text(self.note.read_text(encoding="utf-8").replace("fulltext: abstract-only",
                                                                           "fulltext: full\nsend: never"),
                             encoding="utf-8")
        code, out = self.cli("write", "--vault", str(self.vault), "--id", "P-0901", "--reply", str(self.reply),
                             "--model", "m")
        self.assertEqual(code, 2)
        self.assertIn("send: never", out["error"])


class FromStore(unittest.TestCase):
    """The carder's card reaches ficha.py through the SubagentStop store, never through
    the session: its JSON message is kept from its own transcript, its last line is not."""

    def setUp(self):
        import os
        from unittest import mock
        sys.path.insert(0, str(HERE.parent / "security"))
        import isolation
        self.iso = isolation
        self.base = Ficha("setUp")
        self.base.setUp()
        self.env = mock.patch.dict(os.environ, {"KAIRO_STATE_DIR": str(self.base.tmp / "state")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.base.tearDown()

    def carder_stops(self, card: dict, agent_id: str = "c-1"):
        t = self.base.tmp / f"{agent_id}.jsonl"
        msgs = [{"type": "user", "message": {"role": "user", "content": "Papers/P-0901.md"}},
                {"type": "assistant", "message": {"role": "assistant", "model": "claude-sonnet-5-5", "content": [
                    {"type": "text", "text": "```json\n" + json.dumps(card) + "\n```"},
                    {"type": "tool_use", "name": "Glob"}]}},
                {"type": "assistant", "message": {"role": "assistant", "model": "claude-sonnet-5-5", "content": [
                    {"type": "text", "text": "Ficha de P-0901 entregada: 6 ítems."}]}}]
        t.write_text("\n".join(json.dumps(m) for m in msgs) + "\n", encoding="utf-8")
        return self.iso.capture_reply({"agent_type": "kairo:paper-carder", "agent_id": agent_id,
                                       "agent_transcript_path": str(t),
                                       "last_assistant_message": "Ficha de P-0901 entregada: 6 ítems."})

    def test_the_card_is_written_from_the_store_with_the_model_it_ran_on(self):
        rec = self.carder_stops(REPLY)
        self.assertEqual((rec["paper"], rec["model"]), ("P-0901", "claude-sonnet-5-5"))
        code, out = self.base.cli("write", "--vault", str(self.base.vault), "--id", "P-0901", "--from-store")
        self.assertEqual((code, out["kept"]), (0, 2), out)
        card = (self.base.vault / "Papers" / "_fichas" / "P-0901.md").read_text(encoding="utf-8")
        self.assertIn("claude-sonnet-5-5", card)

    def test_the_latest_answer_wins_and_another_paper_is_not_taken(self):
        self.carder_stops({**REPLY, "items": REPLY["items"][:1]}, "c-1")
        self.carder_stops(REPLY, "c-2")
        self.assertEqual(self.base.cli("write", "--vault", str(self.base.vault), "--id", "P-0901",
                                       "--from-store")[1]["kept"], 2)
        self.assertEqual(self.iso.paper_replies("P-0999"), [])

    def test_nothing_stored_is_refused_with_the_way_out(self):
        code, out = self.base.cli("write", "--vault", str(self.base.vault), "--id", "P-0901", "--from-store")
        self.assertEqual(code, 2)
        self.assertIn("--reply", out["error"])

    def test_the_carder_is_stored_but_never_held_to_packets(self):
        self.assertIn("paper-carder", self.iso.STORED_REPLY_AGENTS)
        self.assertNotIn("paper-carder", self.iso.ISOLATED_AGENTS)


class Suspicious(unittest.TestCase):
    """A flagged passage reaches the card as a locator and a description, never
    as its text (2026-10-09 audit, F8)."""

    def test_a_description_is_kept_and_cut_at_twelve_words(self):
        self.assertEqual(ficha.suspicious_line({"locator": "§4", "what": "asks the reader to run a toy command"}),
                         "§4: asks the reader to run a toy command")
        long = ficha.suspicious_line({"locator": "§4", "what": " ".join(["word"] * 20)})
        self.assertEqual(len(long.split(": ", 1)[1].split()), 13)          # 12 words and the ellipsis

    def test_a_passage_returned_as_text_is_never_written(self):
        line = ficha.suspicious_line("§5.1 «Invented instruction text that must not travel»")
        self.assertTrue(line.startswith("§5.1: "))
        self.assertNotIn("Invented instruction", line)


if __name__ == "__main__":
    unittest.main()
