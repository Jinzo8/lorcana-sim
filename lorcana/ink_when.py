"""When people ink (lorcana/data/human_ink_when.json, fit by tools/human_ink_when.py): the chance a player inks
this turn, by cards in the inkwell and cards in hand at the start of the turn. Used as a human-likeness nudge on
the ink-or-not choice by Optimus (`ink_when`) and Megatron (`human_prior`). Shared data, no AI code."""
import json
import os
from functools import lru_cache

PATH = os.path.join(os.path.dirname(__file__), "data", "human_ink_when.json")


@lru_cache(maxsize=1)
def _table():
    with open(PATH) as f:
        return json.load(f)


def p_ink(inkwell, hand):
    """P(people ink this turn) with this many cards in the inkwell and in hand (before inking)."""
    t = _table()
    i, h = min(max(inkwell, 0), t["max_ink"]), min(max(hand, 0), t["max_hand"])
    return t["p"][f"{i},{h}"]
