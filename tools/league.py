"""P13: test an AI change against a league of opponents, not one rival.

A change that only beats a copy of itself can hide a blind spot (self-play overfitting). This plays NEW against
every member of a league with the h2h_all.py paired format (every deck pairing, both seats, both play orders,
shared shuffles) and reports the score against each member and the league average (equal weight per member).

python tools/league.py NEW --games 120                       # default league
python tools/league.py '{"ai":"optimus","kw":{"tcg":true}}' --games 120
python tools/league.py NEW --league tools/my_league.json     # {"name": config, ...}

Default league: today's Optimus, the round 0 Optimus (results/loop/round0-config.json), Megatron, and Optimus
playing against fixed opponent styles (racer, control, holder) from lorcana/styles.py.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import h2h_all  # noqa: E402


def default_league():
    league = {"optimus": {"ai": "optimus"}, "megatron": {"ai": "megatron"}}
    r0 = os.path.join(ROOT, "results", "loop", "round0-config.json")
    if os.path.exists(r0):
        try:
            league["optimus-round0"] = json.load(open(r0))
        except ValueError:
            pass
    for st in ("racer", "control", "holder"):
        from lorcana.styles import STYLES
        league[f"style-{st}"] = {"ai": "optimus", "w": dict(STYLES[st]["w"])}
    return league


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("new")
    ap.add_argument("--league", help="JSON file {name: config}")
    ap.add_argument("--games", type=int, default=120, help="games per league member (multiple of 4)")
    ap.add_argument("--seed", type=int, default=881000)
    ap.add_argument("--decks", help="comma-separated deck pool")
    ap.add_argument("--out", help="write one JSON line per game here (with the member name)")
    args = ap.parse_args()
    league = json.load(open(args.league)) if args.league else default_league()
    rows = []
    for name, cfg in league.items():
        A = argparse.Namespace(new=args.new, old=json.dumps(cfg), seed=args.seed, decks=args.decks, only=None)
        h2h_all.A = A
        if args.decks:
            import itertools
            names = args.decks.split(",")
            h2h_all.PAIRS[:] = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
        with mp.Pool(initializer=h2h_all._init, initargs=(A,)) as p:
            r = p.map(h2h_all.one, range(args.games), chunksize=2)
        m, paired, _, nb = h2h_all.summarize(r)
        rows.append((name, m, paired, len(r)))
        print(f"  vs {name:16s} {100 * m:5.1f}% +/- {100 * paired:4.1f} ({len(r)} games)", flush=True)
        if args.out:
            with open(args.out, "a") as f:
                for x in r:
                    f.write(json.dumps(dict(x, member=name)) + "\n")
    avg = sum(m for _, m, _, _ in rows) / len(rows)
    worst = min(rows, key=lambda x: x[1])
    print(f"league average {100 * avg:.1f}%; weakest result vs {worst[0]} ({100 * worst[1]:.1f}%)")


if __name__ == "__main__":
    main()
