"""Offline parts of tools/draft_ir.py (no API call)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import draft_ir  # noqa: E402
from lorcana.cards import card  # noqa: E402


def test_gap_lines_and_prompt():
    gaps = draft_ir.gap_lines()
    assert gaps and all(p in ("unparsed", "rider dropped") for _, _, p in gaps)
    d, line, problem = gaps[0]
    text = draft_ir.prompt(d, line, problem, draft_ir.parsed_examples())
    assert line in text and "->" in text


def test_check_accepts_parser_dialect_and_rejects_nonsense():
    d = card("9-13")
    ok, detail = draft_ir.check(d, "When you play this character, draw 2 cards.")
    assert ok, detail
    ok, detail = draft_ir.check(d, "Juggle the moon until it hums.")
    assert not ok and "error" in detail
    assert draft_ir.check(d, "")[0] is False
