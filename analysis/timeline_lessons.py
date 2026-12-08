"""Strategic lessons from per-turn snapshots (series runs with "timeline").
python analysis/timeline_lessons.py results/series-v2"""
import json, math, os, sys
from collections import defaultdict
D = sys.argv[1]
AI = ("megatron", "optimus")
rows = [json.loads(l) for l in open(os.path.join(D, "games.jsonl")) if l.strip()]
rows = [r for r in rows if r["winner"] and r.get("timeline")]
H, CH, BL, INK, LORE, DECK, BC = range(7)


def pct(k, n):
    return f"{100*k/n:.0f}% (n={n})" if n else "-"


def at_round(r, rd):
    """snapshot after both players have had rd turns"""
    tl = [x for x in r["timeline"] if x[0] == 2 * rd]
    return tl[0] if tl else None


print(f"{len(rows)} decided games")
print("\n1. Which predicts the winner best after round N? (leader = better on that measure, ties skipped)")
for rd in (3, 4, 5, 6, 7):
    res = defaultdict(lambda: [0, 0])
    for r in rows:
        s = at_round(r, rd)
        if not s: continue
        w = AI.index(r["winner"])
        a, b = s[2], s[3]
        meas = {"lore banked": (a[LORE], b[LORE]), "lore on board (per turn)": (a[BL], b[BL]),
                "cards in hand": (a[H], b[H]), "characters in play": (a[CH], b[CH]),
                "ink cost of board": (a[BC], b[BC]), "inkwell size": (a[INK], b[INK]),
                "clock: turns to 20 (lower)": (-(20 - a[LORE]) / max(a[BL], .5), -(20 - b[LORE]) / max(b[BL], .5)),
                "lore + 2x board lore": (a[LORE] + 2 * a[BL], b[LORE] + 2 * b[BL]),
                "hand + characters (resources)": (a[H] + a[CH], b[H] + b[CH])}
        for k, (x, y) in meas.items():
            if x == y: continue
            res[k][1] += 1; res[k][0] += w == (0 if x > y else 1)
    print(f"  round {rd}: " + "; ".join(f"{k} {pct(*v)}" for k, v in sorted(res.items(), key=lambda kv: -kv[1][0] / max(kv[1][1], 1))))

print("\n2. Running out of gas: hand size of each player at the end of their turn, by round (winner / loser)")
for rd in range(2, 11):
    wv, lv = [], []
    for r in rows:
        s = at_round(r, rd)
        if not s: continue
        w = AI.index(r["winner"])
        wv.append(s[2 + w][H]); lv.append(s[3 - w][H])
    if len(wv) > 10:
        print(f"  round {rd}: winner {sum(wv)/len(wv):.1f}  loser {sum(lv)/len(lv):.1f}   (n={len(wv)})")
emp = defaultdict(lambda: [0, 0])
for r in rows:
    w = AI.index(r["winner"])
    for q in (0, 1):
        # turns spent at 0-1 cards in hand
        k = sum(1 for x in r["timeline"] if x[1] == q and x[2 + q][H] <= 1)
        emp[min(k, 4)][1] += 1; emp[min(k, 4)][0] += w == q
print("  own turns ending with 0-1 cards in hand -> win rate: " + "  ".join(f"{k}{'+' if k==4 else ''}: {pct(*v)}" for k, v in sorted(emp.items())))

print("\n3. The stall zone: once a player reaches 14+ lore")
st = defaultdict(list); fin = [0, 0]
for r in rows:
    w = AI.index(r["winner"])
    for q in (0, 1):
        hit = [x for x in r["timeline"] if x[2 + q][LORE] >= 14]
        if not hit: continue
        t0 = hit[0][0]
        won = w == q
        fin[1] += 1; fin[0] += won
        own_turns = sum(1 for x in r["timeline"] if x[0] > t0 and x[1] == q) + (1 if won else 0)
        st[won].append((own_turns, hit[0][2 + q][H], hit[0][2 + q][BL], hit[0][3 - q][BL], hit[0][3 - q][LORE]))
print(f"  reaching 14 lore first-or-not -> that player wins {pct(*fin)}")
for won in (True, False):
    v = st[won]
    if v:
        n = len(v)
        print(f"  {'won' if won else 'lost'}: n={n}; own turns after reaching 14: {sum(x[0] for x in v)/n:.1f}; "
              f"hand then {sum(x[1] for x in v)/n:.1f}; own board lore {sum(x[2] for x in v)/n:.1f}; "
              f"opponent board lore {sum(x[3] for x in v)/n:.1f}, opponent lore {sum(x[4] for x in v)/n:.1f}")

print("\n4. Board wipes: a player's board lore drops by 3+ during the opponent's turn")
sw = [0, 0]; who = defaultdict(lambda: [0, 0])
for r in rows:
    w = AI.index(r["winner"]); tl = r["timeline"]
    for a, b in zip(tl, tl[1:]):
        q = 1 - b[1]   # victim = the player who did not act in turn b
        if a[2 + q][BL] - b[2 + q][BL] >= 3:
            sw[1] += 1; sw[0] += w == b[1]
            who[r["deck_" + AI[b[1]]]][1] += 1; who[r["deck_" + AI[b[1]]]][0] += w == b[1]
print(f"  the player who made the swing went on to win {pct(*sw)}")
print("  swings by deck: " + "; ".join(f"{k} {pct(*v)}" for k, v in sorted(who.items(), key=lambda x: -x[1][1])))

print("\n5. Inkwell vs hand: inkwell size at round 6 -> win rate")
ib = defaultdict(lambda: [0, 0])
for r in rows:
    s = at_round(r, 6)
    if not s: continue
    w = AI.index(r["winner"])
    for q in (0, 1):
        ib[s[2 + q][INK]][1] += 1; ib[s[2 + q][INK]][0] += w == q
print("  " + "  ".join(f"{k} ink: {pct(*v)}" for k, v in sorted(ib.items()) if v[1] >= 5))

print("\n6. Style per AI (averages over all own end-of-turn snapshots, rounds 3-8)")
for a in AI:
    q = AI.index(a)
    xs = [x[2 + q] for r in rows for x in r["timeline"] if x[1] == q and 6 <= x[0] <= 16]
    print(f"  {a}: hand {sum(x[H] for x in xs)/len(xs):.1f}, characters {sum(x[CH] for x in xs)/len(xs):.1f}, "
          f"board lore {sum(x[BL] for x in xs)/len(xs):.1f}, inkwell {sum(x[INK] for x in xs)/len(xs):.1f}")
