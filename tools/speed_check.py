"""Engine speed + determinism check for ISMCTS self-play.

  py tools/speed_check.py --games 12 --iters 25     # time and fingerprint (hash of every move and visit share)

The fingerprint must not change when the engine is only made faster: same seeds -> same games. Run it with
CPython and with PyPy (or before/after a change) and compare both the hash and the seconds.
"""
import argparse
import hashlib
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lorcana.decks import DECKS  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana.ismcts import ISMCTSPolicy  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=12)
    ap.add_argument("--iters", type=int, default=25)
    ap.add_argument("--horizon", type=int, default=4)
    ap.add_argument("--vmix", type=float, default=0.5)
    ap.add_argument("--value", default=os.path.join(ROOT, "results/human-nets/value.json"))
    ap.add_argument("--prior", default=os.path.join(ROOT, "results/az-run1/gen_4-policy.json"))
    args = ap.parse_args()
    h = hashlib.sha256()
    orig_do = Game.do

    def do(self, a, *k, **kw):
        h.update(repr(a).encode())
        return orig_do(self, a, *k, **kw)

    Game.do = do
    kw = dict(value=args.value, prior=args.prior or None, horizon=args.horizon, vmix=args.vmix, iters=args.iters)
    names = sorted(DECKS)
    t = time.time()
    decisions = 0
    for seed in range(args.games):
        rng = random.Random(seed)
        da, db = rng.choice(names), rng.choice(names)
        pols = [ISMCTSPolicy(seed * 3 + 1, record=True, temp_turns=4, **kw),
                ISMCTSPolicy(seed * 3 + 2, record=True, temp_turns=4, **kw)]
        g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=seed % 2)
        g.play_game()
        decisions += sum(len(p.data) for p in pols)
        h.update(repr([r["pi"] for p in pols for r in p.data]).encode())
    dt = time.time() - t
    print(f"{sys.implementation.name} {sys.version.split()[0]}: {args.games} games, {decisions} decisions, "
          f"{dt:.1f}s ({dt / args.games:.2f}s/game) fingerprint {h.hexdigest()[:16]}")


if __name__ == "__main__":
    main()
