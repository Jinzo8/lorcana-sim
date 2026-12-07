"""Run many games in parallel and save per-game results as JSON lines.

Usage: python batch.py --deck-a porfiry --deck-b amber-steel-worlds --games 1000 --ai lookahead --out results/x.jsonl
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import time
from collections import Counter

from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS, validate
from lorcana.engine import Game

AIS = {"greedy": GreedyPolicy, "lookahead": LookaheadPolicy}


def play_one(args):
    deck_a, deck_b, ai_a, ai_b, seed, first, kw_a, kw_b = args
    g = Game([DECKS[deck_a], DECKS[deck_b]], [AIS[ai_a](seed * 31 + 1, **kw_a), AIS[ai_b](seed * 31 + 2, **kw_b)],
             seed=seed, first=first)
    # record opening hands after mulligan
    w = g.play_game()
    return {
        "seed": seed, "first": first, "winner": w, "turns": g.turn,
        "lore": [g.players[0].lore, g.players[1].lore],
        "missed_ink": [g.players[0].missed_ink, g.players[1].missed_ink],
        "ink": [len(g.players[0].inkwell), len(g.players[1].inkwell)],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck-a", default="porfiry")
    ap.add_argument("--deck-b", default="amber-steel-worlds")
    ap.add_argument("--ai-a", default="lookahead")
    ap.add_argument("--ai-b", default="lookahead")
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default=None)
    ap.add_argument("--first", type=int, default=-1, help="-1 alternate, 0 deck A first, 1 deck B first")
    ap.add_argument("--kw-a", default="{}")
    ap.add_argument("--kw-b", default="{}")
    a = ap.parse_args()
    validate(DECKS[a.deck_a]); validate(DECKS[a.deck_b])
    kw_a, kw_b = json.loads(a.kw_a), json.loads(a.kw_b)
    jobs = [(a.deck_a, a.deck_b, a.ai_a, a.ai_b, a.seed * 100000 + i, i % 2 if a.first < 0 else a.first, kw_a, kw_b)
            for i in range(a.games)]
    t0 = time.time()
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        partial = open(a.out + ".partial", "w")   # per-game lines as they finish, so a stopped run keeps its data
    with mp.Pool(a.procs) as pool:
        res = []
        for k, r in enumerate(pool.imap(play_one, jobs, chunksize=4)):
            res.append(r)
            if a.out:
                partial.write(json.dumps(r) + "\n"); partial.flush()
            if (k + 1) % 250 == 0:
                print(f"  {k+1} games, {a.deck_a} wins {sum(x['winner'] == 0 for x in res)}", flush=True)
    dt = time.time() - t0
    n = len(res)
    wa = sum(r["winner"] == 0 for r in res)
    wb = sum(r["winner"] == 1 for r in res)
    p = wa / max(1, wa + wb)
    se = math.sqrt(p * (1 - p) / max(1, wa + wb))
    otp = [sum(1 for r in res if r["first"] == s and r["winner"] == s) / max(1, sum(1 for r in res if r["first"] == s)) for s in (0, 1)]
    a_first = sum(1 for r in res if r["first"] == 0 and r["winner"] == 0) / max(1, sum(1 for r in res if r["first"] == 0))
    a_second = sum(1 for r in res if r["first"] == 1 and r["winner"] == 0) / max(1, sum(1 for r in res if r["first"] == 1))
    print(f"{a.deck_a} ({a.ai_a}) vs {a.deck_b} ({a.ai_b}): {n} games in {dt:.0f}s")
    print(f"  {a.deck_a} win rate {100*p:.1f}% +/- {196*se:.1f} (95%)  [{wa}-{wb}, draws {n-wa-wb}]")
    print(f"  {a.deck_a} going first {100*a_first:.1f}%, going second {100*a_second:.1f}%")
    print(f"  avg turns {sum(r['turns'] for r in res)/n:.1f}; avg final lore {sum(r['lore'][0] for r in res)/n:.1f} vs {sum(r['lore'][1] for r in res)/n:.1f}")
    print(f"  missed ink drops (first 6 turns) per game: {sum(r['missed_ink'][0] for r in res)/n:.2f} vs {sum(r['missed_ink'][1] for r in res)/n:.2f}")
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        partial.close()
        os.remove(a.out + ".partial")
        with open(a.out, "w") as f:
            for r in res:
                f.write(json.dumps({"deck_a": a.deck_a, "deck_b": a.deck_b, "ai_a": a.ai_a, "ai_b": a.ai_b,
                                    "kw_a": kw_a, "kw_b": kw_b, **r}) + "\n")


if __name__ == "__main__":
    main()
