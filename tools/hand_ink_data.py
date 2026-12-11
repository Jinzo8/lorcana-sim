"""Ink and mulligan decisions with the whole hand, from duels.ink replays (mulligan-study openers.jsonl).

    python tools/hand_ink_data.py openers.jsonl --out /tmp/hand

openers.jsonl (one line per replay, from the replay POV player's logs; see results/hand-ink/README.md) holds the
dealt hand, the cards sent back and drawn, and the POV player's CARD_DRAWN / CARD_PLAYED / CARD_INKED /
CARD_PUT_INTO_INKWELL events in order. This walks those events to rebuild the hand at every ink:
  hand = dealt - sent back + drawn; + each draw; - each card played or inked.
Moves the logs don't name (discards, cards returned to hand) make the rebuilt hand drift, so a game is cut at the
first ink of a card that isn't in the rebuilt hand, and only the first `--max-ink` inks of a game are used.

Writes ink.jsonl (one ink decision: hand, chosen card, ink before, round, on the play) and mull.jsonl (one
opening hand: dealt 7, sent back, on the play, won). Card ids are canonical (rust/data/cards.json aliases).
"""
import argparse
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = json.load(open(os.path.join(ROOT, "rust", "data", "cards.json")))
CARDS = {c["id"]: c for c in DB["cards"]}
ALIAS = DB["aliases"]


def canon(i):
    for _ in range(5):
        if i not in ALIAS:
            break
        i = ALIAS[i]
    return i


def take(hand, c):
    """Remove one c from the hand list; False if it isn't there."""
    try:
        hand.remove(c)
        return True
    except ValueError:
        return False


def walk(r, max_ink):
    """(ink decisions, stats) for one replay record."""
    st = Counter()
    if not r.get("hand") or len(r["hand"]) != 7:
        st["no_hand"] += 1
        return [], st
    hand = [canon(c) for c in r["hand"]]
    for c in r.get("back") or []:
        take(hand, canon(c))
    hand += [canon(c) for c in r.get("drew") or []]
    play = r.get("first") == r.get("me")
    out, ink = [], 0
    for ev in r.get("ev", []):
        rnd, who, kind, refs = ev[0], ev[1], ev[2], ev[3]
        if who != 1:
            continue
        c = canon(refs[0]) if refs and refs[0] else None
        if kind == "CARD_DRAWN":
            if c:
                hand.append(c)
        elif kind == "CARD_PLAYED":
            if c and not take(hand, c):
                st["play_missing"] += 1
        elif kind == "CARD_PUT_INTO_INKWELL":
            if c:
                take(hand, c)
            ink += 1
        elif kind == "CARD_INKED":
            if not c or c not in hand:
                st["cut"] += 1
                break
            if ink < max_ink and all(h in CARDS for h in hand):
                opts = sorted({h for h in hand if CARDS[h]["inkable"]})
                if len(opts) >= 2:
                    out.append({"g": r["id"], "hand": sorted(hand), "c": c, "ink": ink, "rnd": rnd, "play": play,
                                "won": r.get("winner") == r.get("me"),
                                "deck": sorted(canon(x) for x in r.get("deck") or [])})
                    st["ink_ok"] += 1
                else:
                    st["one_option"] += 1
            elif ink < max_ink:
                st["unknown_card"] += 1
            take(hand, c)
            ink += 1
    return out, st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("openers")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-ink", type=int, default=8)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    st = Counter()
    seen = set()
    with open(a.openers) as f, open(os.path.join(a.out, "ink.jsonl"), "w") as fi, \
            open(os.path.join(a.out, "mull.jsonl"), "w") as fm:
        for line in f:
            r = json.loads(line)
            if r.get("err") or not r.get("id") or r["id"] in seen or r.get("pg"):
                st["skip"] += 1
                continue
            seen.add(r["id"])
            st["games"] += 1
            dec, s = walk(r, a.max_ink)
            st.update(s)
            for d in dec:
                fi.write(json.dumps(d) + "\n")
            if r.get("hand") and len(r["hand"]) == 7 and r.get("back") is not None:
                hand = [canon(c) for c in r["hand"]]
                back = [canon(c) for c in r["back"]]
                if all(h in CARDS for h in hand):
                    fm.write(json.dumps({"g": r["id"], "hand": sorted(hand), "back": sorted(back),
                                         "play": r.get("first") == r.get("me"),
                                         "won": r.get("winner") == r.get("me"),
                                         "deck": sorted(canon(c) for c in r.get("deck") or [])}) + "\n")
                    st["mull_ok"] += 1
    print(dict(st), file=sys.stderr)


if __name__ == "__main__":
    main()
