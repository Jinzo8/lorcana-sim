"""Self-improvement loop helper: play N Optimus-vs-Optimus games of one matchup with full logs.

python tools/selfimprove_sim.py --deck-a emerald-amethyst-red --deck-b circle-of-life-worlds --games 50 --out results/selfimprove/r1
Writes <out>.jsonl (one line per game) and <out>-logs.txt (every game's log), prints win rates.
"""
import argparse, json, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

A = None


def one(i):
    seed = A.seed + i
    g = Game([DECKS[A.deck_a], DECKS[A.deck_b]], [LookaheadPolicy(seed * 31 + 1), LookaheadPolicy(seed * 31 + 2)],
             seed=seed, first=i % 2, log=True)
    w = g.play_game()
    return {"i": i, "seed": seed, "first": i % 2, "winner": w, "turns": g.turn,
            "lore": [g.players[0].lore, g.players[1].lore]}, g.log_lines


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck-a", default="emerald-amethyst-red")
    ap.add_argument("--deck-b", default="circle-of-life-worlds")
    ap.add_argument("--games", type=int, default=50)
    ap.add_argument("--seed", type=int, default=500000)
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    with mp.Pool() as p:
        res = p.map(one, range(A.games), chunksize=1)
    with open(A.out + ".jsonl", "w") as f, open(A.out + "-logs.txt", "w") as lf:
        for r, log in res:
            f.write(json.dumps(r) + "\n")
            lf.write(f"===== game {r['i']} seed {r['seed']} first P{r['first']} winner P{r['winner']} "
                     f"lore {r['lore']} turns {r['turns']}\n" + "\n".join(log) + "\n\n")
    n = len(res)
    wa = sum(r["winner"] == 0 for r, _ in res)
    fa = [r for r, _ in res if r["first"] == 0]
    print(f"{A.deck_a} (P0) vs {A.deck_b} (P1): {wa}/{n} = {100*wa/n:.0f}% for P0; "
          f"P0 on play {sum(r['winner']==0 for r in fa)}/{len(fa)}, on draw {sum(r['winner']==0 for r,_ in res if r['first']==1)}/{n-len(fa)}; "
          f"avg turns {sum(r['turns'] for r,_ in res)/n:.1f}")


if __name__ == "__main__":
    main()
