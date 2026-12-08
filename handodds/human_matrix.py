"""Sim matchup table next to human (duels.ink) matchup win rates.

python -m handodds.human_matrix results/handodds/pilot-matrix-greedy.jsonl [results/mulligan/keep7-all.jsonl ...]
Human numbers: lorcana/data/duels_matchups.json (archetype level; see its notes).
"""
import json, math, os, sys
from collections import defaultdict

H = json.load(open(os.path.join(os.path.dirname(__file__), "..", "lorcana", "data", "duels_matchups.json")))


def human(a, b):
    A, B = H["map"][a]["archetype"], H["map"][b]["archetype"]
    if A == B:
        return None
    k = H["archetype_matchups"].get(f"{A}|{B}")
    if k:
        return k[0] / k[1], k[1]
    k = H["archetype_matchups"].get(f"{B}|{A}")
    return (1 - k[0] / k[1], k[1]) if k else None


def sim_table(path):
    t = defaultdict(lambda: [0, 0])
    for l in open(path):
        r = json.loads(l)
        if r["winner"] is None:
            continue
        a, b = r["decks"]
        if a == b:
            continue
        t[a, b][0] += r["winner"] == 0; t[a, b][1] += 1
        t[b, a][0] += r["winner"] == 1; t[b, a][1] += 1
    return t


def main(paths):
    tabs = [(os.path.basename(p), sim_table(p)) for p in paths]
    rows = []
    decks = list(H["map"])
    for i, a in enumerate(decks):
        for b in decks[i + 1:]:
            h = human(a, b)
            if not h:
                continue
            sims = []
            for _, t in tabs:
                w, n = t.get((a, b), (0, 0))
                sims.append((w / n, n) if n else None)
            rows.append((a, b, h, sims))
    print("Row deck's win rate vs column deck. Human = duels.ink Bo1 (archetype level).")
    print(f"{'deck':24s}{'vs':24s}{'human':>14s}" + "".join(f"{n[:22]:>24s}" for n, _ in tabs))
    for a, b, (hp, hn), sims in rows:
        line = f"{a:24s}{b:24s}{100*hp:7.1f} ±{196*math.sqrt(hp*(1-hp)/hn):<4.1f}"
        for s in sims:
            line += f"{'-':>24s}" if not s else f"{100*s[0]:15.1f} ±{196*math.sqrt(max(s[0]*(1-s[0]),.01)/s[1]):<4.0f}   "
        print(line)
    for k, (n, _) in enumerate(tabs):
        pr = [(h[0], s[k][0]) for _, _, h, s in rows if s[k]]
        if len(pr) < 3:
            continue
        x = [p[0] for p in pr]; y = [p[1] for p in pr]
        mx, my = sum(x) / len(x), sum(y) / len(y)
        r = sum((u - mx) * (v - my) for u, v in pr) / math.sqrt(sum((u - mx) ** 2 for u in x) * sum((v - my) ** 2 for v in y))
        mae = sum(abs(u - v) for u, v in pr) / len(pr)
        print(f"\n{n}: {len(pr)} matchups, correlation with human r = {r:+.2f}, mean gap {100*mae:.1f} pts, "
              f"sim spread (sd) {100*math.sqrt(sum((v-0.5)**2 for v in y)/len(y)):.1f} pts vs human {100*math.sqrt(sum((u-0.5)**2 for u in x)/len(x)):.1f}")


if __name__ == "__main__":
    main(sys.argv[1:])
