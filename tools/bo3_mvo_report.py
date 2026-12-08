"""Summarise tools/bo3_mvo.py output. python tools/bo3_mvo_report.py results/bo3-mvo/matches.jsonl"""
import json, math, sys
from collections import defaultdict, Counter


def ci(k, n):
    if not n:
        return "n/a"
    p = k / n
    return f"{100*p:.1f}% ± {196*math.sqrt(p*(1-p)/n):.1f} ({k}/{n})"


ms = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
games = [(m, g) for m in ms for g in m["games"] if g["winner"]]
print(f"Matches: {len(ms)}, games: {len(games)}, draws: {sum(1 for m in ms for g in m['games'] if not g['winner'])}")
print("Megatron match wins:", ci(sum(m["winner"] == "megatron" for m in ms), len(ms)))
print("Megatron game wins: ", ci(sum(g["winner"] == "megatron" for _, g in games), len(games)))
sc = Counter(f"{m['score']['megatron']}-{m['score']['optimus']}" for m in ms)
print("Scores (Megatron-Optimus):", dict(sc.most_common()))
print("Went to game 3:", ci(sum(len([g for g in m['games'] if g['winner']]) == 3 for m in ms), len(ms)))
g1 = [m["games"][0] for m in ms if m["games"][0]["winner"]]
print("Game-1 winner won match:", ci(sum(g["winner"] == m["winner"] for m, g in zip(ms, g1)), len(g1)))
print("First player won game:", ci(sum(g["winner"] == g["first"] for _, g in games), len(games)))
for ai in ("megatron", "optimus"):
    sub = [g for _, g in games if g["first"] == ai]
    print(f"  {ai} on the play: {ci(sum(g['winner'] == ai for g in sub), len(sub))}")
mir = [m for m in ms if m["deck_megatron"] == m["deck_optimus"]]
print("Mirror matches, Megatron:", ci(sum(m["winner"] == "megatron" for m in mir), len(mir)))
print("Avg turns per game:", round(sum(g["turns"] for _, g in games) / len(games), 1),
      " avg secs per game:", round(sum(g["secs"] for _, g in games) / len(games), 1))
print("Deck-outs:", sum(any(g["deck_out"]) for _, g in games))

print("\nBy AI's deck (match wins of the AI holding it):")
by = defaultdict(lambda: {"megatron": [0, 0], "optimus": [0, 0]})
for m in ms:
    for ai in ("megatron", "optimus"):
        r = by[m[f"deck_{ai}"]][ai]
        r[1] += 1; r[0] += m["winner"] == ai
for d in sorted(by):
    print(f"  {d:24s} Megatron {ci(*by[d]['megatron']):28s} Optimus {ci(*by[d]['optimus'])}")

print("\nDeck vs deck, match wins (non-mirror, either AI):")
dd = defaultdict(lambda: [0, 0])
dg = defaultdict(lambda: [0, 0])
for m in ms:
    a, b = m["deck_megatron"], m["deck_optimus"]
    if a == b:
        continue
    wd = a if m["winner"] == "megatron" else b
    for d in (a, b):
        dd[d][1] += 1; dd[d][0] += wd == d
print("  " + "\n  ".join(f"{d:24s} {ci(*dd[d])}" for d in sorted(dd, key=lambda d: -dd[d][0] / dd[d][1])))
