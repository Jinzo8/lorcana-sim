"""Roadmap step 3: honest coverage levels (lorcana/coverage.py) and per-card regression checks.

- A card may not lose a level it had in docs/card-coverage.json (rerun `python tools/card_coverage.py` to raise
  the snapshot when a change adds levels).
- The parser's output for each card must match tests/golden/parse_card.json (rerun the tool with --golden when a
  parser change is meant to change it, and read the diff).
"""
import json
import os
import sys

from lorcana import coverage as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def test_no_card_loses_a_level():
    snap = json.load(open(os.path.join(ROOT, "docs", "card-coverage.json")))
    now = C.snapshot()
    lost = {k: sorted(set(v) - set(now.get(k, []))) for k, v in snap.items()}
    lost = {k: v for k, v in lost.items() if v}
    assert not lost, f"cards lost coverage levels: {dict(list(lost.items())[:20])}"


def test_parser_output_matches_golden():
    import card_coverage
    gold = json.load(open(os.path.join(ROOT, "tests", "golden", "parse_card.json")))
    now = card_coverage.golden()
    changed = sorted(k for k in gold.keys() | now.keys() if gold.get(k) != now.get(k))
    assert not changed, (f"parser output changed for {len(changed)} cards, e.g. {changed[:10]}; if intended, "
                         "rerun python tools/card_coverage.py --golden and check the diff")


def test_levels_are_honest():
    counts, n, vanilla = C.summary()
    assert n + vanilla == len(C.core_defs())
    # the parser alone is far from 100%: the old report's "1,229 of 1,229 fully working" counted overrides
    assert counts["parser"] < counts["override"] <= n
    assert counts["structured"] <= counts["override"]
    assert counts["verified"] <= counts["override"]


def test_noop_handler_is_not_full():
    from lorcana.coverage import ability_flags
    from lorcana.textparse import Ability
    a = Ability(name="X", trigger=("play",), effects=[("py", lambda g, s, p, c: None)], text="X")
    opaque, noop, partial = ability_flags(a)
    assert opaque and noop and not partial
    b = Ability(name="Y", trigger=("play",), effects=[("draw", "you", 1)], text="Y")
    assert ability_flags(b) == (False, False, False)


def test_sulley_is_no_longer_a_noop():
    lv = C.card_levels("13-128")
    assert lv["override"] and not any("does nothing" in p for p in lv["problems"])
