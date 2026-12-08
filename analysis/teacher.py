"""Find systematic decision errors: at sampled decisions, score every candidate with a deeper, wider
search (the "teacher": more samples, one extra turn) and record when the normal AI's choice is clearly
worse. python analysis/teacher.py --games 40"""
import argparse, itertools, json, multiprocessing as mp, random, sys
from collections import Counter, defaultdict
sys.path.insert(0, ".")
from lorcana.ai import LookaheadPolicy, evaluate
from lorcana.decks import DECKS
from lorcana.engine import Game

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]
A = None


def label(g, a):
    if a[0] in ("end",):
        return "end"
    n = g.cr(a[1]).d.full_name
    if a[0] == "challenge":
        return f"challenge {n} -> {g.cr(a[2]).d.full_name}"
    return f"{a[0]} {n}"


class Probe(LookaheadPolicy):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.records = []
        self.prng = random.Random(k.get("seed", 0))

    def _choose_action(self, g, p, actions):
        choice = super()._choose_action(g, p, actions)
        if self.simulating or choice[0] == "ink" or self.prng.random() > A.rate:
            return choice
        cands = [a for a in actions if a[0] != "ink"]
        if len(cands) < 2:
            return choice
        self.simulating = False
        old = (self.extra_turns, self.samples)
        self.extra_turns = A.extra
        seeds = [self.prng.random() for _ in range(A.samples)]
        sc = {}
        for a in cands:
            vals = [self.rollout(g, p, a, s) for s in seeds]
            if a[0] != "end":
                alt = [self.rollout(g, p, a, s, cont=False) for s in seeds]
                if sum(alt) > sum(vals):
                    vals = alt
            sc[a] = sum(min(max(v, -300), 300) for v in vals) / len(vals)
        self.extra_turns, self.samples = old
        best = max(sc, key=sc.get)
        gap = sc[best] - sc[choice]
        self.records.append({"gap": gap, "chose": label(g, choice), "best": label(g, best),
                             "kinds": f"{choice[0]}->{best[0]}", "turn": g.turn, "deck": g.deck_names[p],
                             "lore": [g.players[p].lore, g.players[1 - p].lore]})
        return choice


def one(i):
    block, k = divmod(i, 2)
    da, db = PAIRS[block % len(PAIRS)]
    pols = [Probe(seed=i * 3 + 1, w=json.loads(A.w), **json.loads(A.kw)), Probe(seed=i * 3 + 2, w=json.loads(A.w), **json.loads(A.kw))]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + block, first=k)
    g.deck_names = [da, db]
    g.play_game()
    return pols[0].records + pols[1].records


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=40)
    ap.add_argument("--seed", type=int, default=31000)
    ap.add_argument("--rate", type=float, default=0.25)
    ap.add_argument("--samples", type=int, default=6)
    ap.add_argument("--extra", type=int, default=1)
    ap.add_argument("--out", default="/tmp/teacher.jsonl")
    ap.add_argument("--kw", default="{}", help="LookaheadPolicy options of the AI being checked")
    ap.add_argument("--w", default="{}", help="evaluation weight overrides of the AI being checked")
    A = ap.parse_args()
    with mp.Pool() as p:
        recs = [r for rs in p.map(one, range(A.games), chunksize=1) for r in rs]
    with open(A.out, "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    big = [r for r in recs if r["gap"] > 8]
    print(f"{len(recs)} probed decisions; teacher disagrees by >8: {len(big)}; mean gap {sum(r['gap'] for r in recs)/len(recs):.2f}")
    c = Counter(r["kinds"] for r in big)
    g = defaultdict(float)
    for r in recs:
        g[r["kinds"]] += r["gap"]
    for k, v in sorted(g.items(), key=lambda x: -x[1])[:15]:
        print(f"  {k:22s} total gap {v:8.1f}  big disagreements {c[k]}")
    for r in sorted(big, key=lambda r: -r["gap"])[:25]:
        print(f"   {r['gap']:6.1f} {r['deck'][:8]} T{r['turn']} {r['lore']} chose [{r['chose']}] teacher [{r['best']}]")
