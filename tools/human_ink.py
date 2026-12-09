"""Fit how readily real players ink each card, from tools/human_games.py output.

At every logged ink decision where the inking player's hand is known, the player chose one inkable card out of
the hand. A choice model (multinomial logit: P(card) ~ exp(pref[card]) over the inkable cards in hand) gives each
card a preference: > 0 inked more readily than the average card, < 0 kept. Cards seen rarely stay near 0
(L2 shrinkage). Writes lorcana/data/human_ink.json, read by lorcana/human_ink.py when the AI's "human_ink"
weight is set.

python tools/human_ink.py --data data/human --queue S14
"""
import argparse
import json
import math
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
OUT = os.path.join(ROOT, "lorcana", "data", "human_ink.json")


def ink_choices(folder, queue=""):
    """[(chosen card, [inkable cards in hand])] from decisions.jsonl."""
    from human_games import canon, queue_ok
    from lorcana.cards import CARDS
    keep = set()
    with open(os.path.join(folder, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            if queue_ok(g.get("queue"), queue):
                keep.add(g["game_id"])
    out = []
    with open(os.path.join(folder, "decisions.jsonl"), encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            a = d["action"]
            if a["kind"] != "ink" or d["game_id"] not in keep or not a.get("cards") or not a["cards"][0]:
                continue
            s = d.get("state") or {}
            if s.get("me") != d.get("seat"):
                continue
            hand = (s.get("players") or [{}, {}])[d["seat"]].get("hand")
            if not isinstance(hand, list):
                continue
            ids = [canon(x if isinstance(x, str) else (x or {}).get("id")) for x in hand]
            if not all(ids):
                continue
            opts = sorted({c for c in ids if CARDS.get(c) is None or CARDS[c].inkable})
            chosen = canon(a["cards"][0])
            if chosen in opts and len(opts) >= 2:
                out.append((chosen, opts))
    return out


def fit(choices, l2=0.5, iters=500, lr=2.0):
    cards = sorted({c for _, opts in choices for c in opts})
    u = {c: 0.0 for c in cards}
    n = max(1, len(choices))
    for _ in range(iters):
        grad = {c: -l2 * u[c] / n for c in cards}
        for chosen, opts in choices:
            m = max(u[c] for c in opts)
            z = sum(math.exp(u[c] - m) for c in opts)
            for c in opts:
                grad[c] -= math.exp(u[c] - m) / z / n
            grad[chosen] += 1.0 / n
        for c in cards:
            u[c] += lr * grad[c]
    mean = sum(u.values()) / max(1, len(u))
    return {c: round(v - mean, 3) for c, v in u.items()}


def agreement(choices, u):
    return sum(max(opts, key=lambda c: u.get(c, 0.0)) == chosen for chosen, opts in choices) / max(1, len(choices))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/human")
    ap.add_argument("--queue", default="S14")
    ap.add_argument("--min-seen", type=int, default=5, help="only write cards seen at this many ink decisions")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    ch = ink_choices(args.data, args.queue)
    if not ch:
        print("no ink decisions with a known hand")
        return
    train, test = ch[::2] + ch[3::4], ch[1::4]
    held = agreement(test, fit(train))
    u = fit(ch)
    seen = Counter(c for _, opts in ch for c in opts)
    pref = {c: v for c, v in u.items() if seen[c] >= args.min_seen}
    from lorcana.cards import CARDS
    json.dump({"_note": "tools/human_ink.py: how readily players ink each card (logit, 0 = average)",
               "source": args.data + (f" ({args.queue} games)" if args.queue else ""), "decisions": len(ch),
               "held_out_agreement": round(held, 3), "pref": dict(sorted(pref.items()))},
              open(args.out, "w"), indent=1)
    print(f"{len(ch)} ink decisions, {len(pref)} cards -> {args.out}")
    print(f"held-out: the fitted preference picks the player's ink card {held:.0%} of the time")
    name = lambda c: CARDS[c].full_name if c in CARDS else c
    top = sorted(pref.items(), key=lambda x: -x[1])
    print("inked most readily:", "; ".join(f"{name(c)} {v:+.1f}" for c, v in top[:10]))
    print("kept most:", "; ".join(f"{name(c)} {v:+.1f}" for c, v in top[::-1][:10]))


if __name__ == "__main__":
    main()
