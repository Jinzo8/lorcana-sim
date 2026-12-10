"""Malicious, Mean, and Scary + To Wither a Flower combo report for a `circle --events` run.
    python tools/circle_combo_report.py DIR/games.jsonl
"""
import json, sys, collections as C
MMS, WIT = "10-97", "13-101"
F = sys.argv[1]
tot = C.defaultdict(lambda: [0, 0]); fire = C.defaultdict(lambda: [0, 0]); nof = C.defaultdict(lambda: [0, 0])
when = C.defaultdict(lambda: [0, 0]); how = C.defaultdict(lambda: [0, 0]); ph = C.defaultdict(lambda: [0, 0])
solo = C.defaultdict(lambda: [0, 0]); kills = C.defaultdict(list); N = W = 0; nf = 0
def add(d, k, w): d[k][0] += 1; d[k][1] += w
for line in open(F):
    g = json.loads(line); h = g["hero"]; won = 1 if g["winner"] == h else 0; od = g["decks"][1 - h]
    N += 1; W += won; add(tot, od, won)
    ev = g["events"]; own = 0; turn = None; seq = []; fired = None; mms_alone = False
    turns = C.defaultdict(list)
    for e in ev:
        if e[0] != h or e[2] in ("mull", "choice"): continue
        if e[1] != turn: turn = e[1]; own += 1
        if e[2] in ("play", "sing") and e[3] in (MMS, WIT): turns[own].append((e[3], e[2], e[6]))
    for t, xs in sorted(turns.items()):
        cards = [c for c, _, _ in xs]
        if MMS in cards and WIT in cards[cards.index(MMS) + 1:]:
            if fired is None:
                fired = t; i = cards.index(MMS); j = cards.index(WIT, i + 1)
                fired_how = xs[i][1] + "+" + xs[j][1]
        elif MMS in cards: mms_alone = True
    if fired:
        nf += 1; add(fire, od, won); add(when, min(fired, 10), won); add(how, fired_how, won)
    else:
        add(nof, od, won)
    if mms_alone and not fired: add(solo, od, won)
print(f"games {N}, hero win {100*W/N:.1f}%, combo fired in {nf} ({100*nf/N:.1f}%)")
print("\nopp deck            win%   fired%  win% fired  win% not  MMS alone (no combo): games win%")
for od in sorted(tot):
    n, w = tot[od]; f = fire[od]; o = nof[od]; s = solo[od]
    pc = lambda x: f"{100*x[1]/x[0]:.1f}" if x[0] else "-"
    print(f"{od:22} {100*w/n:5.1f}  {100*f[0]/n:5.1f}   {pc(f):>6}   {pc(o):>6}   {s[0]:6} {pc(s):>6}")
print("\nfirst combo turn (own turn): games win%")
for k in sorted(when): print(k, when[k][0], f"{100*when[k][1]/when[k][0]:.1f}")
print("\nhow cast (MMS+Wither): games win%")
for k in sorted(how, key=lambda k: -how[k][0]): print(k, how[k][0], f"{100*how[k][1]/how[k][0]:.1f}")
