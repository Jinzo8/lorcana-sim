"""Hold-back check on spectated turns: for every character the bot quested with, what did the human do with it?

    python tools/spectate_holdback.py data/human/decisions.jsonl results/spectate-2026-12-10/turns-evening.jsonl

Categories, from the human's logged moves that turn and the next turn's first snapshot: quest, challenge, move,
ability, sing (duels.ink names the singers of a sung song; importer field "singers"), "exerted, not logged" (exerted
by the end of the turn with no logged move, e.g. an effect), "left play" (shifted onto, bounced or banished) and
"stayed ready" (a real hold-back). Needs the next turn's snapshot, so a game's last turn is skipped.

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


def exposed(c, d, opp):
    left = (d.get("w") or 0) - c["damage"]
    return any((o.get("s") or 0) >= left and (d.get("s") or 0) < (o.get("w") or 0) - oc["damage"] for o, oc in opp)


def main(dec_path, turns_path):
    by = collections.defaultdict(list)
    for line in open(dec_path):
        d = json.loads(line)
        by[(d["game_id"][:8], d["turn"])].append(d)
    rows = [json.loads(line) for line in open(turns_path)]
    rows = [r for r in rows if "bot" in r and r["complete"]]
    stats, exposed_n = collections.Counter(), collections.Counter()
    for r in rows:
        ds = [d for d in by.get((r["game"], r["turn"]), []) if d["seat"] == r["seat"]]
        nxt = by.get((r["game"], r["turn"] + 1))
        if not ds or not nxt:
            continue
        me, op = ds[0]["state"]["players"][r["seat"]], ds[0]["state"]["players"][1 - r["seat"]]
        after = {x.get("ref"): x for x in nxt[0]["state"]["players"][r["seat"]]["play"]}
        opp = [(card(c["id"]), c) for c in op["play"] if card(c["id"]).get("type") == "character"]
        did = collections.defaultdict(list)
        for d in ds:
            a = d["action"]
            if a["kind"] in ("quest", "challenge", "ability", "move") and a.get("refs"):
                did[a["refs"][0]].append(a["kind"])
            for s in a.get("singers") or []:
                did[s].append("sing")
        bq = collections.Counter(cs[0] for k, cs in r["bot"] if k == "quest")
        for c in me["play"]:
            d = card(c["id"])
            if d.get("type") != "character" or c["exerted"] or not c.get("dry", True) or bq[c["id"]] <= 0:
                continue
            bq[c["id"]] -= 1
            k = did.get(c.get("ref"))
            if k:
                cat = k[0]
            elif c.get("ref") not in after:
                cat = "left play"
            elif after[c["ref"]]["exerted"]:
                cat = "exerted, not logged"
            else:
                cat = "stayed ready"
            stats[cat] += 1
            exposed_n[cat] += exposed(c, d, opp)
    total = sum(stats.values())
    print(f"Characters the bot quested with ({total}), by what the human did:")
    for k, n in stats.most_common():
        print(f"  {k}: {n} ({100 * n / total:.0f}%), exposed to a free kill {exposed_n[k]} ({100 * exposed_n[k] / n:.0f}%)")


if __name__ == "__main__":
    main(*sys.argv[1:3])
