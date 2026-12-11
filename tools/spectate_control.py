"""Control decks in the spectated human games: label each seat, then compare human control play with the bot.

    python tools/spectate_control.py DIR            # DIR has games.jsonl, decisions.jsonl, turns-vs-bot.jsonl
    python tools/spectate_control.py DIR --audit results/control-audit

Labels (per seat, from the distinct cards it showed; seats with < 5 distinct cards are "unknown"):
  control  - shows 2+ of the sweeper / hard-removal / inevitability cards in CORE, or 1 of them with an average
             shown cost >= 3.4
  aggro    - Amber/Steel, or closest proven list is Amber/Steel or Princess Aggro (>= 40% of shown cards), or
             mono Amber / Emerald-Steel with average shown cost <= 2.8
  midrange - everything else (Detectives, Porfiry, Amethyst/Steel Merlin's Shop, ...)
Prints: label counts and records, per-cast removal of the sweepers, ink share of used cards next to the sim's
control audit, songs sung vs paid, and challenge targets human vs bot (turns-vs-bot positions).
"""
import argparse
import collections
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lorcana.decks import DECKS  # noqa: E402

CARDS = {}
for fn in ("legacy_cards.json", "core_cards.json"):
    for c in json.load(open(os.path.join(ROOT, "lorcana", "data", fn), encoding="utf-8"))["cards"]:
        for i in [c["id"]] + (c.get("alt") or []):
            CARDS[i] = c

CORE = {"Malicious, Mean, and Scary", "To Wither a Flower", "Circle of Life", "The Leviathan", "Milo Thatch",
        "Aladdin & Genie", "Don Karnage", "Chernabog", "Raging Storm", "Strange Things", "Prince Phillip",
        "Three Arrows", "He Hurled His Thunderbolt", "Windstorm", "Red Moon Ritual", "Retro Evolution Device"}
SIM_DECK = {"amber/emerald": "circle-of-life-worlds", "amethyst/emerald": "emerald-amethyst-red",
            "emerald/ruby": "emerald-ruby-worlds"}


def canon(x):
    return CARDS[x]["id"] if x in CARDS else x


def name(x):
    c = CARDS.get(canon(x))
    if not c:
        return x
    return c["name"] + (" - " + c["version"] if c.get("version") else "")


NAMES = {n: {canon(x) for x in d} for n, d in DECKS.items()}


def archetype(seen):
    ds = {canon(x) for x in seen if x in CARDS}
    if len(ds) < 5:
        return "unknown", ""
    cols = collections.Counter(col for x in ds for col in CARDS[x]["colors"])
    inks = "/".join(sorted(k for k, _ in cols.most_common(2)))
    cost = sum(CARDS[x]["cost"] for x in ds) / len(ds)
    core = set()
    for x in ds:
        c = CARDS[x]
        if c["name"] in CORE and not (c["name"] == "Don Karnage" and c["cost"] < 4) and not (c["name"] == "Milo Thatch" and c["cost"] < 7):
            core.add(x)
        if c["name"] == "Olaf" and c["cost"] >= 9:
            core.add(x)
    best = max(NAMES, key=lambda n: len(ds & NAMES[n]))
    ov = len(ds & NAMES[best]) / len(ds)
    if len(core) >= 2 or (len(core) == 1 and cost >= 3.4):
        return "control", inks
    if inks == "amber/steel" or (best in ("princess-aggro-worlds", "amber-steel-worlds") and ov >= 0.4) \
            or (inks in ("amber", "emerald/steel") and cost <= 2.8):
        return "aggro", inks
    return "midrange", inks


def load(d):
    games = {}
    for line in open(os.path.join(d, "games.jsonl")):
        g = json.loads(line)
        games[g["game_id"][:8]] = g
    arch = {k: [archetype(p["deck_seen"]) for p in g["players"]] for k, g in games.items()}
    seq = collections.defaultdict(list)
    for line in open(os.path.join(d, "decisions.jsonl")):
        x = json.loads(line)
        seq[x["game_id"][:8]].append(x)
    for v in seq.values():
        v.sort(key=lambda x: x["i"])
    turns = [json.loads(line) for line in open(os.path.join(d, "turns-vs-bot.jsonl"))]
    turns = [t for t in turns if "bot" in t and t["complete"] and t["game"] in arch]
    return games, arch, seq, turns


def chars(st, s):
    return {x["ref"] for x in st["players"][s]["play"] if CARDS.get(canon(x["id"]), {}).get("type") == "character"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--audit", default=os.path.join(ROOT, "results", "control-audit"))
    a = ap.parse_args()
    games, arch, seq, turns = load(a.dir)

    print("## Labels (seats)")
    lab = collections.defaultdict(collections.Counter)
    for v in arch.values():
        for k, inks in v:
            lab[k][inks] += 1
    for k, v in sorted(lab.items()):
        print(f"  {k:9s} {sum(v.values()):4d}  " + ", ".join(f"{i or '?'} {n}" for i, n in v.most_common()))
    rec = collections.defaultdict(lambda: [0, 0])
    for k, g in games.items():
        if g["winner"] is None:
            continue
        for s in (0, 1):
            rec[(arch[k][s][0], arch[k][1 - s][0])][0 if g["winner"] == s else 1] += 1
    print("  control record by opponent: " + ", ".join(f"vs {o} {w}-{l}" for (m, o), (w, l) in sorted(rec.items()) if m == "control"))
    ct = [t for t in turns if arch[t["game"]][t["seat"]][0] == "control"]
    print(f"  complete control turns with a bot line: {len(ct)}, of them vs aggro: "
          f"{sum(1 for t in ct if arch[t['game']][1 - t['seat']][0] == 'aggro')}")

    print("\n## Opposing characters gone after each sweeper/removal cast by a control seat (snapshot diff)")
    rem, rem_a = collections.defaultdict(list), collections.defaultdict(list)
    for k, L in seq.items():
        if k not in arch:
            continue
        for x, y in zip(L, L[1:]):
            act = x["action"]
            s = act["seat"]
            if act["kind"] != "play" or not act["cards"] or s is None or arch[k][s][0] != "control":
                continue
            c = CARDS.get(canon(act["cards"][0]))
            if not c or c["name"] not in CORE:
                continue
            gone = len(chars(x["state"], 1 - s) - chars(y["state"], 1 - s))
            rem[name(act["cards"][0])].append(gone)
            if arch[k][1 - s][0] == "aggro":
                rem_a[name(act["cards"][0])].append(gone)
    for n, v in sorted(rem.items(), key=lambda kv: -len(kv[1])):
        w = rem_a.get(n, [])
        print(f"  {n:44s} casts {len(v):3d}  removed/cast {sum(v) / len(v):.2f}   vs aggro {len(w):2d} casts"
              + (f" {sum(w) / len(w):.2f}" if w else ""))

    print("\n## Ink share of used cards (inked / (inked + played)), human control seats vs sim control audit (MOOO)")
    sim = {}
    for deck in sorted(set(SIM_DECK.values())):
        f = os.path.join(a.audit, f"a_mooo_{deck}.json")
        if not os.path.exists(f):
            continue
        out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "control_audit_show.py"), f],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            m = re.match(r"\s+(.+?)\s{2,}(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)$", line)
            if m:
                sim[(deck, m.group(1).strip())] = (int(m.group(3)), int(m.group(4)))
    cnt = collections.defaultdict(lambda: [0, 0])
    for k, L in seq.items():
        for x in L:
            act = x["action"]
            s = act["seat"]
            if k not in arch or s is None or arch[k][s][0] != "control" or arch[k][s][1] not in SIM_DECK:
                continue
            if act["kind"] in ("ink", "play") and act["cards"]:
                cnt[(SIM_DECK[arch[k][s][1]], name(act["cards"][0]))][0 if act["kind"] == "ink" else 1] += 1
    rows = []
    for key, (i, p) in cnt.items():
        if key in sim and i + p >= 8:
            si, sp = sim[key]
            rows.append((key[0], key[1], i, i + p, 100 * i / (i + p), 100 * si / max(1, si + sp)))
    for r in sorted(rows, key=lambda r: (r[0], r[4] - r[5])):
        print(f"  {r[0][:12]:12s} {r[1][:40]:40s} human {r[2]:3d}/{r[3]:3d} = {r[4]:3.0f}%   sim {r[5]:3.0f}%")

    print("\n## Songs by control seats: sung (no ink spent) vs paid")
    hs = collections.defaultdict(collections.Counter)
    for k, L in seq.items():
        for x, y in zip(L, L[1:]):
            act = x["action"]
            s = act["seat"]
            if k not in arch or s is None or arch[k][s][0] != "control" or act["kind"] != "play" or not act["cards"] \
                    or y["turn"] != x["turn"]:
                continue
            c = CARDS.get(canon(act["cards"][0]))
            if not c or not c["song"]:
                continue
            ia, ib = x["state"]["players"][s].get("ink_ready"), y["state"]["players"][s].get("ink_ready")
            if ia is None or ib is None:
                continue
            hs[c["name"]]["sung" if ia - ib <= 0 else "paid"] += 1
    bs = collections.defaultdict(collections.Counter)
    for t in ct:
        for k2, cs in t["bot"]:
            c = CARDS.get(canon(cs[0])) if cs else None
            if k2 in ("play", "sing") and c and c["song"]:
                bs[c["name"]]["sung" if k2 == "sing" else "paid"] += 1
    for n in sorted(hs, key=lambda n: -sum(hs[n].values()))[:6]:
        print(f"  {n:30s} human sung {hs[n]['sung']:3d} paid {hs[n]['paid']:3d}   bot sung {bs[n]['sung']:3d} paid {bs[n]['paid']:3d}")

    print("\n## Challenges by control seats, same positions (turns-vs-bot)")
    for scope in ("aggro", "other"):
        out = {"human": [], "bot": []}
        for t in ct:
            if (arch[t["game"]][1 - t["seat"]][0] == "aggro") != (scope == "aggro"):
                continue
            for who in out:
                for k2, cs in t[who]:
                    if k2 != "challenge" or len(cs) < 2:
                        continue
                    at, df = CARDS.get(canon(cs[0])), CARDS.get(canon(cs[1]))
                    if at and df and df["type"] == "character":
                        out[who].append(((df["l"] or 0), df["cost"], (df["s"] or 0) >= (at["w"] or 0)))
        for who, v in out.items():
            if v:
                print(f"  vs {scope:5s} {who:5s} n={len(v):3d}  target lore {sum(x[0] for x in v) / len(v):.2f}  "
                      f"target cost {sum(x[1] for x in v) / len(v):.2f}  attacker dies {sum(x[2] for x in v) / len(v):.2f}")


if __name__ == "__main__":
    main()
