"""Fit how readily real players ink each card, from tools/human_games.py output.

At every logged ink decision where the inking player's hand is known, the player chose one inkable card out of
the hand. A choice model (multinomial logit: P(card) ~ exp(pref[card]) over the inkable cards in hand) gives each
card a preference: > 0 inked more readily than the average card, < 0 kept. Cards seen rarely stay near 0
(L2 shrinkage). Position features (lorcana/human_ink.py FEATURES: spare copies in hand, cost vs the next ink
level, 7+ cost) get one weight each on top of the card preference. Writes lorcana/data/human_ink.json, read by lorcana/human_ink.py when the AI's "human_ink"
weight is set.

python tools/human_ink.py --data data/human --queue S14
python tools/human_ink.py --holdout 4 --out /tmp/h4.json   # fit without 1 in 4 games, to score the AI on those
"""
import argparse
import json
import math
import zlib
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
OUT = os.path.join(ROOT, "lorcana", "data", "human_ink.json")
from lorcana.human_ink import FEATURES  # noqa: E402


def held_out(game_id, holdout):
    """True for the games kept out of fitting with --holdout N (about 1 in N, fixed by the game id)."""
    return bool(holdout) and zlib.crc32(game_id.encode()) % holdout == 0


def ink_choices(folder, queue="", holdout=0, test=False):
    """[(chosen card, [inkable cards in hand], {card: position features})] from decisions.jsonl.
    holdout N: leave out the held-out games (or, with test=True, keep only them)."""
    from human_games import canon, queue_ok
    from lorcana.cards import CARDS
    from lorcana.human_ink import features
    keep = set()
    with open(os.path.join(folder, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            if queue_ok(g.get("queue"), queue) and held_out(g["game_id"], holdout) == test:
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
                ink = (s.get("players") or [{}, {}])[d["seat"]].get("inkwell_count") or 0
                cost = lambda c: CARDS[c].cost if c in CARDS else 3
                out.append((chosen, opts, {c: features(cost(c), ids.count(c), ink) for c in opts}))
    return out


def fit(choices, l2=0.5, iters=500, lr=2.0, with_features=False):
    """Choice logit. choices: (chosen, options) or (chosen, options, {card: features}).
    Returns {card: preference}, or ({card: preference}, feature weights) with with_features."""
    cards = sorted({c for ch in choices for c in ch[1]})
    u = {c: 0.0 for c in cards}
    nf = len(next(iter(choices[0][2].values()))) if with_features and choices else 0
    w = [0.0] * nf
    n = max(1, len(choices))
    for _ in range(iters):
        grad = {c: -l2 * u[c] / n for c in cards}
        gw = [0.0] * nf
        for ch in choices:
            chosen, opts = ch[0], ch[1]
            sc = {c: u[c] + (sum(a * x for a, x in zip(w, ch[2][c])) if nf else 0.0) for c in opts}
            m = max(sc.values())
            z = sum(math.exp(v - m) for v in sc.values())
            for c in opts:
                pr = math.exp(sc[c] - m) / z
                grad[c] -= pr / n
                for i in range(nf):
                    gw[i] -= pr * ch[2][c][i] / n
            grad[chosen] += 1.0 / n
            for i in range(nf):
                gw[i] += ch[2][chosen][i] / n
        for c in cards:
            u[c] += lr * grad[c]
        for i in range(nf):
            w[i] += lr * gw[i]
    mean = sum(u.values()) / max(1, len(u))
    u = {c: round(v - mean, 3) for c, v in u.items()}
    return (u, [round(x, 3) for x in w]) if with_features else u


def agreement(choices, u, w=None):
    def score(ch, c):
        return u.get(c, 0.0) + (sum(a * x for a, x in zip(w, ch[2][c])) if w else 0.0)
    return sum(max(ch[1], key=lambda c: score(ch, c)) == ch[0] for ch in choices) / max(1, len(choices))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/human")
    ap.add_argument("--queue", default="S14")
    ap.add_argument("--min-seen", type=int, default=5, help="only write cards seen at this many ink decisions")
    ap.add_argument("--holdout", type=int, default=0,
                    help="leave about 1 in N games out of the fit (score them with tools/ai_agreement.py --holdout N)")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    ch = ink_choices(args.data, args.queue, args.holdout)
    if not ch:
        print("no ink decisions with a known hand")
        return
    # held-out check, split by game so one game's choices don't sit on both sides
    tr = [c for i, c in enumerate(ch) if i % 4]
    te = ink_choices(args.data, args.queue, args.holdout, test=True) if args.holdout else ch[::4]
    if not args.holdout:
        tr = ch[1::4] + ch[2::4] + ch[3::4]
    held_card = agreement(te, fit(tr))
    held = agreement(te, *fit(tr, with_features=True))
    u, w = fit(ch, with_features=True)
    seen = Counter(c for _, opts, _f in ch for c in opts)
    pref = {c: v for c, v in u.items() if seen[c] >= args.min_seen}
    from lorcana.cards import CARDS
    json.dump({"_note": "tools/human_ink.py: how readily players ink each card (logit, 0 = average)",
               "source": args.data + (f" ({args.queue} games)" if args.queue else ""), "decisions": len(ch),
               "holdout": args.holdout, "held_out_agreement": round(held, 3),
               "held_out_agreement_card_only": round(held_card, 3),
               "features": list(FEATURES), "feat_w": w, "pref": dict(sorted(pref.items()))},
              open(args.out, "w"), indent=1)
    print(f"{len(ch)} ink decisions, {len(pref)} cards -> {args.out}")
    print(f"held-out: the fitted model picks the player's ink card {held:.0%} of the time "
          f"(card preference alone: {held_card:.0%})")
    print("position weights:", ", ".join(f"{k} {v:+.2f}" for k, v in zip(FEATURES, w)))
    name = lambda c: CARDS[c].full_name if c in CARDS else c
    top = sorted(pref.items(), key=lambda x: -x[1])
    print("inked most readily:", "; ".join(f"{name(c)} {v:+.1f}" for c, v in top[:10]))
    print("kept most:", "; ".join(f"{name(c)} {v:+.1f}" for c, v in top[::-1][:10]))


if __name__ == "__main__":
    main()
