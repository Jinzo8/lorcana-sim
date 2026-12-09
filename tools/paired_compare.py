"""Paired comparison of two batch.py runs on the same seeds (e.g. a new bot on deck A vs the baseline bot there).

python tools/paired_compare.py BASE.jsonl NEW.jsonl [--seat 0]

Each game is matched by seed; the difference in deck-`seat` wins is averaged over the shared seeds, with a 95% interval
from the per-seed differences. Also prints per-turn play habits (quests, challenges, characters played) for both runs.
"""
import argparse
import json
import math


def load(path):
    return {r["seed"]: r for r in map(json.loads, open(path))}


def habits(rs, seat):
    q = c = n = t = 0
    for r in rs:
        for qq, cc, nn, _ in r["turn_stats"][seat]:
            q, c, n, t = q + qq, c + cc, n + nn, t + 1
    return q / max(1, t), c / max(1, t), n / max(1, t), q / max(1, q + c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base"); ap.add_argument("new")
    ap.add_argument("--seat", type=int, default=0)
    a = ap.parse_args()
    b, n = load(a.base), load(a.new)
    seeds = sorted(set(b) & set(n))
    win = lambda r: 1.0 if r["winner"] == a.seat else 0.0 if r["winner"] is not None else 0.5
    d = [win(n[s]) - win(b[s]) for s in seeds]
    m = sum(d) / len(d)
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / max(1, len(d) - 1))
    wb = sum(win(b[s]) for s in seeds) / len(seeds)
    wn = sum(win(n[s]) for s in seeds) / len(seeds)
    print(f"{len(seeds)} shared seeds, seat {a.seat}: base {100*wb:.1f}%, new {100*wn:.1f}%, "
          f"paired diff {100*m:+.1f} +/- {196*sd/math.sqrt(len(d)):.1f} points")
    print(f"  changed results: {sum(x > 0 for x in d)} gained, {sum(x < 0 for x in d)} lost")
    for name, src in (("base", b), ("new", n)):
        hq, hc, hn, share = habits([src[s] for s in seeds], a.seat)
        print(f"  {name}: per turn quests {hq:.2f}, challenges {hc:.2f}, characters played {hn:.2f}, quest share {share:.2f}")


if __name__ == "__main__":
    main()
