"""Build opening-hand tables from keep-7 games (gen_openers.py) -> lorcana/mull_tables.json.

For each card: how many points a player's win rate goes up or down when that card is in their opening 7,
compared with the same deck's games without it. Tables, each split by going first / second:
  general  - every deck, every opponent (game 1: opponent unknown). Keyed by card id, so it works for any
             deck that plays the card.
  vs[opp]  - only games against that opponent deck (games 2/3: opponent known), shrunk toward the general
             value when there are few games (SHRINK games' worth of weight on the general value).
python build_mull_tables.py results/round4/keep7-all-decks.jsonl
"""
import json, sys
from collections import defaultdict

SHRINK = 150


def diffs(rows):
    """rows: (deck, card_set, won). Returns card -> (points diff, n with card), averaged over decks."""
    by_deck = defaultdict(list)
    for d, hand, w in rows:
        by_deck[d].append((hand, w))
    acc = defaultdict(lambda: [0.0, 0])   # card -> weighted diff sum, weight
    for d, rs in by_deck.items():
        cards = {c for h, _ in rs for c in h}
        for c in cards:
            a = [w for h, w in rs if c in h]; b = [w for h, w in rs if c not in h]
            if len(a) < 10 or len(b) < 10:
                continue
            diff = 100 * (sum(a) / len(a) - sum(b) / len(b))
            acc[c][0] += diff * len(a); acc[c][1] += len(a)
    return {c: (s / n, n) for c, (s, n) in acc.items()}


def main():
    games = [json.loads(l) for l in open(sys.argv[1])]
    rows = defaultdict(list)   # (seat, opp or None) -> rows
    for gm in games:
        if gm["winner"] is None:
            continue
        for p in (0, 1):
            seat = "first" if gm["first"] == p else "second"
            r = (gm["decks"][p], frozenset(gm["dealt"][p]), gm["winner"] == p)
            rows[(seat, None)].append(r)
            rows[(seat, gm["decks"][1 - p])].append(r)
    out = {"general": {}, "vs": defaultdict(dict), "games": len(games)}
    for seat in ("first", "second"):
        gen = diffs(rows[(seat, None)])
        out["general"][seat] = {c: round(v, 1) for c, (v, n) in gen.items()}
        for (s, opp), rs in rows.items():
            if s != seat or opp is None:
                continue
            m = diffs(rs)
            out["vs"][opp][seat] = {c: round((v * n + gen.get(c, (0, 0))[0] * SHRINK) / (n + SHRINK), 1)
                                    for c, (v, n) in m.items()}
    json.dump(out, open("lorcana/mull_tables.json", "w"), indent=1, sort_keys=True)
    print(f"tables from {len(games)} games: general + {len(out['vs'])} opponents")


if __name__ == "__main__":
    main()
