"""Hold-back check on spectated turns: when the bot quests with a character but the human left it ready, was the
character exposed to a free kill on the opponent's next turn?

    python tools/spectate_holdback.py data/human/decisions.jsonl results/spectate-2026-12-10/turns-evening.jsonl

"Exposed" = some opposing character has strength >= its remaining willpower and survives the hit back (printed stats,
keywords such as Evasive, Bodyguard and Resist ignored). Runs on the output of tools/spectate_vs_bot.py.
"""
import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = {}
for f in ("core_cards.json", "legacy_cards.json"):
    for c in json.load(open(os.path.join(ROOT, "lorcana", "data", f), encoding="utf-8"))["cards"]:
        for i in [c["id"]] + (c.get("alt") or []):
            CARDS[i] = c


def card(i):
    return CARDS.get(i) or {}


def main(dec_path, turns_path):
    first = {}
    for line in open(dec_path):
        d = json.loads(line)
        first.setdefault((d["game_id"][:8], d["turn"], d["seat"]), d["state"])
    rows = [json.loads(line) for line in open(turns_path)]
    rows = [r for r in rows if "bot" in r and r["complete"]]
    stats, exposed_n = collections.Counter(), collections.Counter()
    for r in rows:
        st = first.get((r["game"], r["turn"], r["seat"]))
        if not st:
            continue
        me, op = st["players"][r["seat"]], st["players"][1 - r["seat"]]
        opp = [card(c["id"]) for c in op["play"] if card(c["id"]).get("type") == "character"]
        hq = collections.Counter(cs[0] for k, cs in r["human"] if k == "quest")
        bq = collections.Counter(cs[0] for k, cs in r["bot"] if k == "quest")
        used = collections.Counter(cs[0] for k, cs in r["human"]
                                   if cs and k in ("challenge", "move", "ability", "gen_ability"))
        for c in me["play"]:
            d = card(c["id"])
            if d.get("type") != "character" or c["exerted"] or not c.get("dry", True) or not d.get("l"):
                continue
            i = c["id"]
            if bq[i] <= 0:
                continue
            bq[i] -= 1
            if hq[i] > 0:
                hq[i] -= 1
                cat = "both quested"
            elif used[i] > 0:
                used[i] -= 1
                cat = "human used it otherwise"
            else:
                cat = "human held it back"
            left = (d.get("w") or 0) - c["damage"]
            exposed = any((o.get("s") or 0) >= left and (d.get("s") or 0) < (o.get("w") or 0) for o in opp)
            stats[cat] += 1
            exposed_n[cat] += exposed
    print("Characters the bot quested with, by what the human did:")
    for k, n in stats.most_common():
        print(f"  {k}: {n}, exposed to a free kill {exposed_n[k]} ({100 * exposed_n[k] / n:.0f}%)")


if __name__ == "__main__":
    main(*sys.argv[1:3])
