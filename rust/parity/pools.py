"""Deck pools for parity runs: every card of a set of cards, 4 copies each, cut into 60-card decks.

    python rust/parity/pools.py handwritten      # prints one "ids:..." deck spec per line
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from lorcana.cards import CARDS, HANDWRITTEN, LEGACY  # noqa: E402


def pool(name):
    if name == "handwritten":
        ids = sorted(HANDWRITTEN)
    elif name == "core":
        ids = sorted({d.id for d in CARDS.values() if d.id not in LEGACY})
    elif name == "ported":
        import subprocess
        here = os.path.dirname(os.path.abspath(__file__))
        miss = subprocess.run([os.path.join(here, "..", "target", "release", "missing")], capture_output=True,
                              text=True, check=True).stdout.split()
        ids = sorted(set(pool("custom")) - set(miss[0::2]))
    elif name in ("generic", "custom"):
        import json
        ab = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "abilities.json")))
        want_fn = name == "custom"
        ids = sorted({d.id for d in CARDS.values() if d.id not in LEGACY and d.id not in HANDWRITTEN
                      and (('"$fn"' in json.dumps(ab.get(d.id, {}))) == want_fn)})
    elif name == "legacy":
        ids = sorted({d.id for d in CARDS.values() if d.id in LEGACY})
    else:
        raise SystemExit("pool: handwritten | core | generic | custom | ported | legacy")
    return ids


def decks(ids, seed=0, size=15):
    """Shuffle the ids (seeded) and cut them into decks of `size` distinct cards x4 (the last one padded)."""
    ids = list(ids)
    random.Random(seed).shuffle(ids)
    out = []
    for i in range(0, len(ids), size):
        chunk = ids[i:i + size]
        if len(chunk) < size:
            chunk += ids[:size - len(chunk)]
        out.append("ids:" + ",".join(f"{c}*4" for c in chunk))
    return out


if __name__ == "__main__":
    for d in decks(pool(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0):
        print(d)
