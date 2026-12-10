"""Circle Of Life deck report, part 1: cards, mulligans, lore pace and choices for the hero of a
`rust/target/release/circle --events` run.  python tools/circle_deck_cards.py DIR/games.jsonl
"""
import json, sys, collections as C
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
from lorcana.cards import CARDS
def nm(k):
    c = CARDS[k]; return f"{c.name} - {c.version}" if getattr(c, "version", None) else c.name
F = sys.argv[1]
N = 0; W = 0
by = C.defaultdict(lambda: [0, 0])
def add(key, won): by[key][0] += 1; by[key][1] += won
own_lore = {True: C.defaultdict(list), False: C.defaultdict(list)}
opp_lore = {True: C.defaultdict(list), False: C.defaultdict(list)}
ink_av = {True: C.defaultdict(list), False: C.defaultdict(list)}
cardstats = C.defaultdict(lambda: C.Counter())
choice = C.Counter()
for line in open(F):
    g = json.loads(line); h = g["hero"]; won = 1 if g["winner"] == h else 0
    N += 1; W += won
    opp = g["bots"][1 - h]; od = g["decks"][1 - h]
    first = g["first"] == h
    add(("opp", opp), won); add(("oppdeck", od), won); add(("first", first), won)
    ev = [e for e in g["events"] if e[0] == h]
    oev = [e for e in g["events"] if e[0] != h]
    mull = [e for e in ev if e[2] == "mull"][0]
    hand, back = mull[3], mull[4]
    add(("mullN", len(back)), won)
    for k in set(hand):
        cardstats[k]["in7"] += 1; cardstats[k]["in7w"] += won
    for k in back:
        cardstats[k]["back"] += 1
    kept = list(hand)
    for k in back: kept.remove(k)
    for k in set(kept):
        cardstats[k]["kept"] += 1; cardstats[k]["keptw"] += won
    # own turns
    t_own = 0; seen_turn = None; played = {}; inked = set(); first_q = None; first_c = None; nchal = 0; nquest = 0
    lore_at = {}
    for e in ev:
        if e[2] in ("mull", "choice"):
            if e[2] == "choice": choice[(e[3], e[4])] += 1
            continue
        t = e[1]
        if t != seen_turn:
            seen_turn = t; t_own += 1
            ink_av[bool(won)][t_own].append(e[7])
        kind, card = e[2], e[3]
        if kind in ("play", "shift", "sing") and card:
            played.setdefault(card, t_own)
            if kind == "shift": played.setdefault("shift:" + card, t_own)
        if kind == "sing" and card: played.setdefault("sung:" + card, t_own)
        if kind == "ink": inked.add(card); cardstats[card]["ink"] += 1; cardstats[card]["inkw"] += won
        if kind == "quest":
            nquest += 1
            if first_q is None: first_q = t_own
        if kind == "challenge":
            nchal += 1
            if first_c is None: first_c = t_own
        if kind == "end":
            lore_at[t_own] = (e[5], e[6])
    # lore after own turn: take lore at the next event; approximate with lore at end (before end -> same)
    for t, (a, b) in lore_at.items():
        own_lore[bool(won)][t].append(a); opp_lore[bool(won)][t].append(b)
    for k, t in played.items():
        cardstats[k]["played"] += 1; cardstats[k]["playedw"] += won; cardstats[k]["pturn"] += t
        cardstats[k]["pturnw"] += t * won
    add(("firstq", min(first_q, 8) if first_q else None), won)
    add(("nchal", min(nchal, 6)), won)
    add(("turns", min(t_own // 2 * 2, 14)), won)
    add(("col_cast", "9-26" in played or "sung:9-26" in played), won)
    add(("phillip_any", "9-73" in played), won)
    add(("ink_phillip", "9-73" in inked), won)
    add(("ink_col", "9-26" in inked), won)
    add(("ink_milo", "12-82" in inked), won)
    add(("mms", "10-97" in played or "sung:10-97" in played), won)
    t9 = played.get("9-26") or played.get("sung:9-26")
    if t9: add(("col_turn", min(t9, 10)), won)
print(f"games {N}, hero win {100*W/N:.1f}%")
for k in sorted(by, key=lambda x: (x[0], str(x[1]))):
    n, w = by[k]; print(k, n, f"{100*w/n:.1f}")
print("\nlore after own turn (avg) wins | losses: own / opp")
for t in range(1, 13):
    f = lambda d: sum(d[t]) / max(1, len(d[t]))
    print(t, f"{f(own_lore[True]):.1f}/{f(opp_lore[True]):.1f}  |  {f(own_lore[False]):.1f}/{f(opp_lore[False]):.1f}",
          f"ink {f(ink_av[True]):.2f} vs {f(ink_av[False]):.2f}")
print("\ncards: in7 win%, keep rate, kept win%, played rate, played win%, avg play turn, ink rate, inked win%")
for k, s in sorted(cardstats.items(), key=lambda x: -x[1]["played"]):
    if ":" in k: 
        print(k, s["played"], f"{100*s['playedw']/max(1,s['played']):.1f}"); continue
    if k not in CARDS: continue
    def pct(a, b): return f"{100*a/b:.1f}" if b else "-"
    print(f"{k} {nm(k)[:38]:38} in7 {s['in7']:6} w{pct(s['in7w'],s['in7'])} keep {pct(s['kept'],s['in7'])} keptw {pct(s['keptw'],s['kept'])}"
          f" | played {pct(s['played'],N)} w{pct(s['playedw'],s['played'])} t{s['pturn']/max(1,s['played']):.1f}"
          f" | inked {pct(s['ink'],N)} w{pct(s['inkw'],s['ink'])}")
print("\nchoices (top 40)")
for (k, c), n in choice.most_common(40):
    print(k, c, nm(c) if c in CARDS else c, n)
