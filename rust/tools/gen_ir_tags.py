"""Export every card's IR feature tags (lorcana/ir.py tags(card_ir(id)), roadmap step 7) for the Rust bots:

    python rust/tools/gen_ir_tags.py [--out PATH]

Writes rust/data/ir_tags.json: {"tags": ir.TAGS, "abil_w": ai.ABIL_W, "cards": {card id: [[tag, weight], ...]}}.
Each card's tags keep the order Python's dict builds them in, because ai.ability_value sums over that order and
the Rust port (src/bot/irtags.rs) must add the same floats in the same order. Cards with no tags (or whose IR
can't be built) are left out. Run it again after a card or parser change, like gen_abilities.py.
"""
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from lorcana import ai, ir  # noqa: E402
from lorcana.cards import CARDS  # noqa: E402


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "rust", "data", "ir_tags.json"))
    args = ap.parse_args()
    cards = {}
    for cid in sorted(CARDS):
        t = ai._tags(cid)
        if t:
            cards[cid] = [[k, float(v)] for k, v in t.items()]
    out = {"tags": list(ir.TAGS), "abil_w": ai.ABIL_W, "cards": cards}
    path = args.out
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"), sort_keys=False)
        f.write("\n")
    print(f"{len(cards)} cards with tags -> {path}")


if __name__ == "__main__":
    main()
