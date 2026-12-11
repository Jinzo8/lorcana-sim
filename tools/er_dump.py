"""Compact, name-free dump of the Emerald/Ruby seats' moves (tools/er_subset.py output) for study away from the raw data.

    python tools/er_dump.py data/human-er results/er-human/er-moves.jsonl.gz

One line per Emerald/Ruby seat: game id, seat, won, went first, quality flags, queue, rating, the cards both seats
showed, and every move of that seat as [raw turn, kind, cards, the mover's hand size and ink (ready/total) before the
move]; mulligan moves also carry the hand before. No player names.
"""
import gzip
import json
import os
import sys
from collections import defaultdict


def zone(state, p, key):
    try:
        return state["players"][p].get(key)
    except Exception:
        return None


def ids(cards):
    return [c.get("id") or c.get("cardId") for c in cards or [] if isinstance(c, dict)]


def main():
    src, dst = sys.argv[1], sys.argv[2]
    games = {}
    for line in open(os.path.join(src, "games.jsonl")):
        r = json.loads(line)
        games[r["game_id"]] = r
    moves = defaultdict(list)
    for line in open(os.path.join(src, "decisions.jsonl")):
        d = json.loads(line)
        a, st, p = d["action"], d.get("state") or {}, d.get("seat")
        hand = zone(st, p, "hand")
        ink = zone(st, p, "inkwell")
        m = {"t": d.get("turn"), "k": a.get("kind"), "c": a.get("cards"), "src": a.get("source"),
             "hand_n": len(hand) if isinstance(hand, list) else None,
             "ink_n": len(ink) if isinstance(ink, list) else None,
             "chosen": a.get("chosen"), "sim": d.get("sim_check")}
        if a.get("kind") == "mulligan":
            m["hand"] = ids(hand)
        moves[(d["game_id"], p)].append(m)
    n = 0
    with gzip.open(dst, "wt") as out:
        for gid, r in games.items():
            for p in r.get("er_seats", []):
                pl, op = r["players"][p], r["players"][1 - p]
                out.write(json.dumps({
                    "game_id": gid, "seat": p, "won": None if r.get("winner") not in (0, 1) else r["winner"] == p,
                    "first": r.get("first") == p if r.get("first") in (0, 1) else None,
                    "quality": r.get("quality"), "queue": r.get("queue"), "source": r.get("source"),
                    "rating": pl.get("rating"), "opp_rating": op.get("rating"), "focus": pl.get("focus"),
                    "deck_seen": pl.get("deck_seen"), "opp_seen": op.get("deck_seen"), "opp_label": op.get("deck_label"),
                    "turns": r.get("turns"), "moves": moves.get((gid, p), [])}) + "\n")
                n += 1
    print(f"{n} seats -> {dst}")


if __name__ == "__main__":
    main()
