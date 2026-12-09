"""Tune the AI's `race` weight for every deck the same way (the per-deck setting only Circle of Life had).

For each deck and each candidate value, the deck (AI with w={"race": value}) plays every other deck (AI with
default weights) on the SAME seeds as every other candidate, both play orders, so deal and seat luck cancel
(paired games). A candidate replaces the default only if its paired gain over the default clears --z standard
errors. Results are appended to --out as they finish, so a stopped run picks up where it left off.

python tools/deck_weights.py --ai greedy --grid 4.0,5.0,6.0,7.0,8.0 --games 100 --out results/deck-weights/greedy.jsonl
python tools/deck_weights.py --decks circle-of-life-worlds --grid 5.5,6.0 --games 8 --out results/deck-weights/lookahead.jsonl
python tools/deck_weights.py --out results/deck-weights/games.jsonl --report            # pick values
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import sys
import time
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

BASE_KW = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all"}   # match.py's AI


def one(job):
    from lorcana.ai import GreedyPolicy, LookaheadPolicy
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    deck, race, opp, first, seed, kw = job
    if kw.get("ai") == "greedy":
        me = GreedyPolicy(seed * 31 + 1, w={"race": race}, feat="all")
        them = GreedyPolicy(seed * 31 + 2, feat="all")
    else:
        me = LookaheadPolicy(seed * 31 + 1, **dict(kw, w={"race": race}))
        them = LookaheadPolicy(seed * 31 + 2, **kw)
    g = Game([DECKS[deck], DECKS[opp]], [me, them], seed=seed, first=first)
    w = g.play_game()
    return {"deck": deck, "race": race, "opp": opp, "first": first, "seed": seed,
            "score": 0.5 if w is None else (1.0 if w == 0 else 0.0), "turns": g.turn}


def jobs_for(decks, grid, games, seed, kw):
    from lorcana.decks import DECKS
    out = []
    for d in decks:
        for k, opp in enumerate(x for x in DECKS if x != d):
            for i in range(games):
                s = seed + 1000 * k + i
                for race in grid:
                    out.append((d, race, opp, i % 2, s, kw))
    return out


def report(rows, default, z):
    by = defaultdict(dict)      # deck -> race -> {(opp, seed): score}
    for r in rows:
        by[r["deck"]].setdefault(r["race"], {})[(r["opp"], r["seed"])] = r["score"]
    picks = {}
    for d, races in by.items():
        base = races.get(default, {})
        print(f"\n{d}")
        best, best_gain = default, 0.0
        for race in sorted(races):
            sc = races[race]
            mean = sum(sc.values()) / max(1, len(sc))
            if race == default:
                print(f"  race {race:<4} {100 * mean:5.1f}%  (default, {len(sc)} games)")
                continue
            keys = [k for k in sc if k in base]
            diffs = [sc[k] - base[k] for k in keys]
            n = len(diffs)
            if n < 2:
                continue
            m = sum(diffs) / n
            se = math.sqrt(sum((x - m) ** 2 for x in diffs) / (n - 1) / n)
            ok = se > 0 and m / se >= z
            print(f"  race {race:<4} {100 * mean:5.1f}%  paired gain {100 * m:+5.1f} ± {100 * se:.1f} ({n} pairs){'  <- clears z' if ok else ''}")
            if ok and m > best_gain:
                best, best_gain = race, m
        picks[d] = best
    print("\npicked:", json.dumps(picks))
    return picks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/deck-weights/games.jsonl")
    ap.add_argument("--decks", default="all")
    ap.add_argument("--grid", default="5.0,6.0,7.0")
    ap.add_argument("--default", type=float, default=6.0)
    ap.add_argument("--games", type=int, default=8, help="per opponent per candidate (alternating play order)")
    ap.add_argument("--seed", type=int, default=3100000)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--budget", type=float, default=0, help="stop starting new games after this many seconds (0 = no limit)")
    ap.add_argument("--samples", type=int, default=BASE_KW["samples"])
    ap.add_argument("--z", type=float, default=2.0)
    ap.add_argument("--ai", default="lookahead", help="lookahead (match.py's AI) or greedy (fast screen)")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.out)] if os.path.exists(a.out) else []
    if a.report:
        report(rows, a.default, a.z)
        return
    from lorcana.decks import DECKS
    decks = list(DECKS) if a.decks == "all" else a.decks.split(",")
    grid = [float(x) for x in a.grid.split(",")]
    kw = dict(BASE_KW, samples=a.samples) if a.ai == "lookahead" else {"ai": "greedy"}
    done = {(r["deck"], r["race"], r["opp"], r["seed"]) for r in rows}
    todo = [j for j in jobs_for(decks, grid, a.games, a.seed, kw) if (j[0], j[1], j[2], j[4]) not in done]
    print(f"{len(done)} games done, {len(todo)} to play", flush=True)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0 = time.time()
    n = 0
    with open(a.out, "a") as f, mp.Pool(a.procs) as pool:
        it = pool.imap_unordered(one, todo, chunksize=1)
        for r in it:
            f.write(json.dumps(r) + "\n")
            f.flush()
            n += 1
            if a.budget and time.time() - t0 > a.budget:
                pool.terminate()
                break
    print(f"played {n} in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
