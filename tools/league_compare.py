"""Compare two league_season runs on the same seed game by game (regular season). Entries are matched by deck, so a
replaced bot's games line up with its predecessor on that deck.
Usage: python tools/league_compare.py OLD_DIR NEW_DIR"""
import json, sys
from collections import defaultdict

def load(d):
    g = [json.loads(l) for l in open(f"{d}/games.jsonl") if l.strip()]
    return g

old, new = load(sys.argv[1]), load(sys.argv[2])
def key(r): return (r["deck_a"], r["deck_b"], r["g"])
om = {key(r): r for r in old if r["stage"] == "regular"}
nm = {key(r): r for r in new if r["stage"] == "regular"}
deck_old = {}; deck_new = {}
for r in old: deck_old[r["deck_a"]] = r["a"]; deck_old[r["deck_b"]] = r["b"]
for r in new: deck_new[r["deck_a"]] = r["a"]; deck_new[r["deck_b"]] = r["b"]
changed = {d for d in deck_new if deck_new[d] != deck_old.get(d)}
same = diff = 0; kk = [0, 0]
per = defaultdict(lambda: [0.0, 0.0, 0])  # deck: old score, new score, games
for k, n in nm.items():
    o = om.get(k)
    if not o: continue
    both_kept = k[0] not in changed and k[1] not in changed
    if both_kept:
        kk[1] += 1; kk[0] += o["w"] == n["w"]
    for side, deck in ((0, k[0]), (1, k[1])):
        so = o["w"] if side == 0 else 1 - o["w"]; sn = n["w"] if side == 0 else 1 - n["w"]
        per[deck][0] += so; per[deck][1] += sn; per[deck][2] += 1
print(f"Games between two kept bots with the same result as before: {kk[0]} of {kk[1]}")
print("\n| deck | old entry | new entry | old score | new score | change |\n|---|---|---|---|---|---|")
for d, (so, sn, g) in sorted(per.items(), key=lambda x: -(x[1][1] - x[1][0])):
    print(f"| {d} | {deck_old[d]} | {deck_new[d]}{' (new)' if d in changed else ''} | {so:g}/{g} | {sn:g}/{g} | {sn-so:+g} |")
