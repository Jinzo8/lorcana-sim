"""Score a seed-paired A/B leaf test from bo3_league --ab (entrants named "X*" run the new leaf).

    python tools/ab_score.py results/value-model/ab-1.jsonl [more.jsonl ...]

Prints the new leaf's share of games and of matches, per deck (as the starred side), and a 95% interval from a
bootstrap over seed pairs (both matches of one seed resampled together)."""
import json
import sys
from collections import defaultdict

import numpy as np

games = [json.loads(l) for f in sys.argv[1:] for l in open(f) if l.strip()]
by_match = defaultdict(list)
for g in games:
    by_match[(g.get("_f", 0), g["match"])].append(g)
pairs = defaultdict(lambda: [0, 0, 0, 0])  # seed -> new games won, games, new matches won, matches
deck = defaultdict(lambda: [0, 0])
opp = defaultdict(lambda: [0, 0])
for (_, m), gs in by_match.items():
    players = gs[0]["players"]
    star = 0 if players[0].endswith("*") else 1
    new = players[star]
    w = sum(g["winner"] == new for g in gs)
    l = sum(g["winner"] == players[1 - star] for g in gs)
    p = pairs[gs[0]["seed"]]
    p[0] += w
    p[1] += w + l
    p[2] += (w > l) + 0.5 * (w == l)
    p[3] += 1
    deck[new][0] += w
    deck[new][1] += w + l
    opp[players[1 - star]][0] += w
    opp[players[1 - star]][1] += w + l
P = np.array(list(pairs.values()), float)
share = P[:, 0].sum() / P[:, 1].sum()
r = np.random.default_rng(0)
bs = []
for _ in range(4000):
    k = r.integers(0, len(P), len(P))
    bs.append(P[k, 0].sum() / P[k, 1].sum())
lo, hi = np.percentile(bs, [2.5, 97.5])
print(f"{len(by_match)} matches, {int(P[:, 1].sum())} games on {len(P)} seeds")
print(f"new leaf: {share:.1%} of games (95% {lo:.1%} to {hi:.1%}), {P[:, 2].sum() / P[:, 3].sum():.1%} of matches")
print("as the new side:  " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(deck.items())))
print("against (old):    " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(opp.items())))
