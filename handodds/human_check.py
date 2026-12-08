"""Compare the sim's per-card hand effects with duels.ink human opener stats (lorcana/data/duels_openers.json).

python -m handodds.human_check results/handodds/pilot-porfiry-vs-amber-steel.jsonl
Sim: average win rate of kept hands holding the card minus hands without it (fixed-hand replays).
Human: win rate when the card was kept minus when it was tossed, and how often humans keep it.
The two measure related but different things: humans choose what to keep (selection), the sim's hands were
kept by the sim's own mulligan, and humans face the whole meta rather than one opponent.
"""
import json, math, os, sys
from collections import defaultdict
from lorcana.cards import CARDS

DUELS = os.path.join(os.path.dirname(__file__), "..", "lorcana", "data", "duels_openers.json")


def ranks(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); r = [0] * len(v)
    for k, i in enumerate(o):
        r[i] = k
    return r


def corr(x, y):
    n = len(x); mx = sum(x) / n; my = sum(y) / n
    s = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return s / math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))


def main(path):
    meta = json.load(open(path.replace(".jsonl", "-hands.json")))
    deck = meta["deck"]
    H = {h["hand_id"]: h["kept"] for h in meta["hands"]}
    st = defaultdict(lambda: [0, 0])
    for l in open(path):
        r = json.loads(l)
        if r["winner"] is not None:
            st[r["hand_id"]][0] += r["winner"] == 0; st[r["hand_id"]][1] += 1
    p = {h: w / n for h, (w, n) in st.items()}
    D = json.load(open(DUELS))
    hum = D["decks"].get(deck)
    if not hum:
        sys.exit(f"no duels.ink data for {deck}")
    print(f"{deck} (sim vs {meta['opp']}, {len(p)} hands) vs duels.ink archetype {D['archetypes'][deck][0]}\n")
    rows = []
    for c, v in hum.items():
        if c not in CARDS:
            continue
        a = [p[h] for h in p if c in H[h]]; b = [p[h] for h in p if c not in H[h]]
        if len(a) < 5 or len(b) < 5:
            continue
        sim = sum(a) / len(a) - sum(b) / len(b)
        sd = math.sqrt(sum((x - sum(a) / len(a)) ** 2 for x in a) / len(a) / len(a) +
                       sum((x - sum(b) / len(b)) ** 2 for x in b) / len(b) / len(b))
        on, kept, keptw, tossed, tossedw = [v[1] + v[7], v[2] + v[8], v[3] + v[9], v[4] + v[10], v[5] + v[11]]
        if kept < 100 or tossed < 100:
            continue
        hd = keptw / kept - tossedw / tossed
        rows.append((CARDS[c].full_name, CARDS[c].cost, sim, sd, hd, kept / on, kept))
    rows.sort(key=lambda r: -r[2])
    print(f"{'card':44s}{'cost':>5s}{'sim with-without':>18s}{'human kept-tossed':>19s}{'human keep rate':>17s}")
    for n, cost, s, sd, hd, kr, k in rows:
        print(f"{n[:43]:44s}{cost:5d}{100*s:+11.1f} ±{196*sd:<4.0f}{100*hd:+15.1f}    {100*kr:13.0f}%")
    S = [r[2] for r in rows]; Hd = [r[4] for r in rows]; Kr = [r[5] for r in rows]
    print(f"\n{len(rows)} cards. Rank correlation (Spearman) of the sim's effect with")
    print(f"  human kept-minus-tossed win rate: {corr(ranks(S), ranks(Hd)):+.2f}")
    print(f"  human keep rate:                  {corr(ranks(S), ranks(Kr)):+.2f}")
    print(f"  (human keep rate vs human kept-minus-tossed: {corr(ranks(Kr), ranks(Hd)):+.2f})")


if __name__ == "__main__":
    main(sys.argv[1])
