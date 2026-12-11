"""Compare a league season where some entries were replaced against the original season on the same seed.

python tools/league_swap_compare.py ORIG_DIR NEW_DIR NEW_ENTRIES_JSON
Entries in NEW_ENTRIES_JSON with a "replaces" key took that entry's slot (same deck, same pair seeds).
"""
import json, sys
from collections import defaultdict

orig_dir, new_dir, ent_path = sys.argv[1:4]
ents = json.load(open(ent_path))
rep = {e["name"]: e["replaces"] for e in ents if "replaces" in e}
slot = {e["name"]: rep.get(e["name"], e["name"]) for e in ents}  # new name -> original slot name

def load(d):
    return [json.loads(l) for l in open(f"{d}/games.jsonl") if l.strip()]

def table(games, key=lambda n: n):
    w = defaultdict(float); g = defaultdict(int); lore = defaultdict(int)
    for r in games:
        if r["stage"] != "regular": continue
        a, b = key(r["a"]), key(r["b"])
        w[a] += r["w"]; w[b] += 1 - r["w"]; g[a] += 1; g[b] += 1
        lore[a] += r["lore"][0] - r["lore"][1]; lore[b] += r["lore"][1] - r["lore"][0]
    return w, g, lore

O, N = load(orig_dir), load(new_dir)
wo, go, lo = table(O)
wn, gn, ln = table(N, key=lambda n: slot.get(n, n))
rank = lambda w, l: {s: i + 1 for i, s in enumerate(sorted(w, key=lambda s: (-w[s], -l[s])))}
ro, rn = rank(wo, lo), rank(wn, ln)
inv = {v: k for k, v in rep.items()}
print("| slot (deck) | original entry | orig W-L | orig rank | new entry | new W-L | new rank | change |")
print("|---|---|---|---|---|---|---|---|")
for s in sorted(wn, key=lambda s: (-wn[s], -ln[s])):
    ne = inv.get(s, s)
    print(f"| {s} | {s} | {wo[s]:.0f}-{go[s]-wo[s]:.0f} | {ro[s]} | {ne} | {wn[s]:.0f}-{gn[s]-wn[s]:.0f} | {rn[s]} | {wn[s]-wo[s]:+.0f} |")

# kept entries: record against the four swapped slots, before and after
print("\nKept entries against the four swapped slots (8 games each):\n")
print("| kept entry | vs old four | vs new four |")
print("|---|---|---|")
for s in sorted(wn, key=lambda s: -wn[s]):
    if s in inv: continue
    def vs(games, names):
        w = n = 0
        for r in games:
            if r["stage"] != "regular": continue
            if r["a"] == s and r["b"] in names: w += r["w"]; n += 1
            elif r["b"] == s and r["a"] in names: w += 1 - r["w"]; n += 1
        return f"{w:.0f}-{n-w:.0f}"
    print(f"| {s} | {vs(O, set(rep.values()))} | {vs(N, set(rep))} |")

# new bots head to head and vs kept
print("\nNew entries:\n")
for ne, s in rep.items():
    w = n = 0; wk = nk = 0
    for r in N:
        if r["stage"] != "regular" or ne not in (r["a"], r["b"]): continue
        x = r["w"] if r["a"] == ne else 1 - r["w"]
        opp = r["b"] if r["a"] == ne else r["a"]
        if opp in rep: w += x; n += 1
        else: wk += x; nk += 1
    print(f"- {ne} (on {s}'s deck): {wk:.0f}-{nk-wk:.0f} vs kept entries, {w:.0f}-{n-w:.0f} vs the other new entries")
