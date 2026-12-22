"""check_sota never checks `## Verificación independiente` as part of the map:
verifications.py appends the verifiers' findings there, and their quoted
figures and locators are not the synthesis's claims. Invented text only."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_sota as cs  # noqa: E402

TEXT = """## Lo establecido vs. lo debatido
*as of 2031-01-01, 1 papers*

- The invented decoder is reported.

## Verificación independiente

- 2031-01-02 · kairo/fresh-verifier@1.1.0 · errors_found · section:Lo establecido
  - **menor** — Afirmación 1 (P-0401 §3): the source gives 4127 ms and 83 bytes — P-0401 §3
"""


class VerificationSectionIsNotTheMap(unittest.TestCase):
    def test_its_lines_are_not_blocks(self):
        texts = [b[2] for b in cs.blocks(TEXT)]
        self.assertFalse([t for t in texts if "4127" in t], texts)

    def test_the_map_prose_is_still_a_block(self):
        self.assertTrue([b for b in cs.blocks(TEXT) if "invented decoder" in b[2]])


if __name__ == "__main__":
    unittest.main()
