"""Run many games in parallel and save per-game results as JSON lines.

Usage: python batch.py --deck-a porfiry --deck-b amber-steel-worlds --games 1000 --ai lookahead --out results/x.jsonl

--deck-pool changes the decks every game: each game draws two different decks at random from the pool
("all" = every deck in DECKS, or a comma list), instead of replaying deck A vs deck B. The draw is seeded, so
the same --seed gives the same sequence of matchups. Summary is then per deck.
    python batch.py --deck-pool all --games 500 --out results/pool.jsonl
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import random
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
        "deck_a": deck_a, "deck_b": deck_b, "seed": seed, "first": first, "winner": w, "turns": g.turn,
        "lore": [g.players[0].lore, g.players[1].lore],
        "missed_ink": [g.players[0].missed_ink, g.players[1].missed_ink],
        "ink": [len(g.players[0].inkwell), len(g.players[1].inkwell)],
        "opening": g.opening,
    }


def pick_pairs(pool, games, seed):
    """A fresh random matchup (two different decks) for every game, reproducible from the seed."""
    names = list(DECKS) if pool == "all" else [d.strip() for d in pool.split(",") if d.strip()]
    for d in names:
        if d not in DECKS:
            raise SystemExit(f"unknown deck in --deck-pool: {d} (known: {', '.join(DECKS)})")
    if len(names) < 2:
        raise SystemExit("--deck-pool needs at least 2 decks")
    rng = random.Random(seed * 7919 + 17)
    return [tuple(rng.sample(names, 2)) for _ in range(games)]


def pool_summary(res, dt):
    games, wins = Counter(), Counter()
    for r in res:
        for s, d in enumerate((r["deck_a"], r["deck_b"])):
            games[d] += 1
            wins[d] += r["winner"] == s
    print(f"{len(res)} games, random matchup every game, in {dt:.0f}s")
    for d in sorted(games, key=lambda d: -wins[d] / games[d]):
        print(f"  {d:28s} {100 * wins[d] / games[d]:5.1f}%  ({wins[d]}/{games[d]})")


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
    ap.add_argument("--deck-pool", default=None,
                    help='change decks every game: "all" or comma list of deck names; each game picks 2 at random')
    a = ap.parse_args()
    kw_a, kw_b = json.loads(a.kw_a), json.loads(a.kw_b)
    pairs = pick_pairs(a.deck_pool, a.games, a.seed) if a.deck_pool else [(a.deck_a, a.deck_b)] * a.games
    for d in {d for pr in pairs for d in pr}:
        validate(DECKS[d])
    jobs = [(x, y, a.ai_a, a.ai_b, a.seed * 100000 + i, i % 2 if a.first < 0 else a.first, kw_a, kw_b)
            for i, (x, y) in enumerate(pairs)]
    t0 = time.time()
    out = None
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        out = open(a.out, "a")   # one line per game, written as each game finishes
    with mp.Pool(a.procs) as pool:
        res = []
        for k, r in enumerate(pool.imap_unordered(play_one, jobs, chunksize=2)):
            res.append(r)
            if out:
                out.write(json.dumps({"ai_a": a.ai_a, "ai_b": a.ai_b,
                                      "kw_a": kw_a, "kw_b": kw_b, **r}) + "\n")
                out.flush()
            if (k + 1) % 250 == 0 and not a.deck_pool:
                print(f"  {k+1} games, {a.deck_a} wins {sum(x['winner'] == 0 for x in res)}", flush=True)
    dt = time.time() - t0
    n = len(res)
    if a.deck_pool:
        pool_summary(res, dt)
        if out:
            out.close()
        return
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
    if out:
        out.close()


if __name__ == "__main__":
    main()
