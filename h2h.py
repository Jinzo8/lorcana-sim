"""Head-to-head test of two AI configurations on both decks and both seats.

python h2h.py '{"kw":{"crn":true}}' '{"kw":{}}' --games 400
Each config: {"ai": "lookahead"|"greedy", "kw": {policy options}, "w": {evaluation weights}}.
Game i: new config plays deck A or B (alternating every 2 games), first player alternates.
Prints the new config's score (0.5 = equal). Same seeds for every comparison.
"""
import argparse, json, math, multiprocessing as mp
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

AIS = {"greedy": GreedyPolicy, "lookahead": LookaheadPolicy}
A = None


def make(cfg, seed):
    return AIS[cfg.get("ai", "lookahead")](seed, w=cfg.get("w"), **cfg.get("kw", {}))


def one(i):
    new, old = json.loads(A.new), json.loads(A.old)
    swap = (i // 2) % 2
    decks = [DECKS[A.deck_a], DECKS[A.deck_b]]
    pols = [make(new, i * 13 + 1), make(old, i * 13 + 2)]
    if swap:
        pols = pols[::-1]
    g = Game(decks, pols, seed=A.seed + i // 2 * 2 + (i % 2), first=i % 2)
    w = g.play_game()
    new_seat = 1 if swap else 0
    return (1.0 if w == new_seat else 0.0 if w is not None else 0.5), swap


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("new"); ap.add_argument("old")
    ap.add_argument("--games", type=int, default=400)
    ap.add_argument("--deck-a", default="porfiry"); ap.add_argument("--deck-b", default="amber-steel-worlds")
    ap.add_argument("--seed", type=int, default=900000)
    A = ap.parse_args()
    with mp.Pool() as p:
        r = p.map(one, range(A.games), chunksize=4)
    sc = sum(x for x, _ in r) / len(r)
    pa = sum(x for x, s in r if s == 0) / max(1, sum(1 for _, s in r if s == 0))
    pb = sum(x for x, s in r if s == 1) / max(1, sum(1 for _, s in r if s == 1))
    print(f"new {A.new} vs old {A.old}: score {100*sc:.1f}% +/- {196*math.sqrt(0.25/len(r)):.1f} "
          f"(as {A.deck_a} {100*pa:.1f}%, as {A.deck_b} {100*pb:.1f}%)", flush=True)


if __name__ == "__main__":
    main()
