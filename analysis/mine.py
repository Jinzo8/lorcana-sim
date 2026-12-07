"""Mine sim100 logs for playbook facts: per deck, which cards played (and by when) go with wins,
how often the deck wins going first/second, mulligan size vs win, lore pace."""
import sys, re, json
from collections import defaultdict, Counter

def games(path):
    txt = open(path).read()
    for block in txt.split("===== game ")[1:]:
        head, *lines = block.split("\n")
        m = re.match(r"(\d+): (\S+) \(P0\) vs (\S+) \(P1\), P(\d) first, winner P(\S+)", head)
        yield {"decks": [m.group(2), m.group(3)], "first": int(m.group(4)),
               "winner": None if m.group(5) == "None" else int(m.group(5)), "lines": lines}

def main(paths):
    played = defaultdict(lambda: defaultdict(lambda: [0, 0]))   # deck -> card -> [games played & won, games played]
    early = defaultdict(lambda: defaultdict(lambda: [0, 0]))    # played by own turn 4
    inked = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    games_n = defaultdict(lambda: [0, 0]); first = defaultdict(lambda: [0, 0, 0, 0])
    mull = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    lore5 = defaultdict(list)
    match = defaultdict(lambda: [0, 0])
    for path in paths:
        for g in games(path):
            for p in (0, 1):
                d = g["decks"][p]; won = g["winner"] == p
                if g["decks"][0] == g["decks"][1] and p == 1:
                    pass
                games_n[d][0] += won; games_n[d][1] += 1
                f = g["first"] == p
                first[d][0 if f else 2] += won; first[d][1 if f else 3] += 1
                if g["decks"][0] != g["decks"][1]:
                    match[(d, g["decks"][1 - p])][0] += won; match[(d, g["decks"][1 - p])][1] += 1
                seen, seen_e, seen_i = set(), set(), set()
                turns = 0
                for l in g["lines"]:
                    mm = re.match(r"T0 P\d: P%d mulligans (\d+)" % p, l)
                    if mm: mull[d][int(mm.group(1))][0] += won; mull[d][int(mm.group(1))][1] += 1
                    m = re.match(r"T(\d+) P(\d): (.*)", l)
                    if not m or int(m.group(2)) != p: continue
                    t, txt = int(m.group(1)), m.group(3)
                    own_turn = (t + (1 if g["first"] == p else 0)) // 2
                    mm = re.match(r"(?:plays|sings|shifts) (.+?)(?: for \d+| with .*| onto .*)?$", txt)
                    if mm and "from discard" not in txt:
                        seen.add(mm.group(1))
                        if own_turn <= 4: seen_e.add(mm.group(1))
                    mm = re.match(r"inks (.+)$", txt)
                    if mm: seen_i.add(mm.group(1))
                for c in seen: played[d][c][0] += won; played[d][c][1] += 1
                for c in seen_e: early[d][c][0] += won; early[d][c][1] += 1
                for c in seen_i: inked[d][c][0] += won; inked[d][c][1] += 1
    out = {}
    for d in games_n:
        w, n = games_n[d]
        out[d] = {"games": n, "win": round(w / n, 3),
                  "first": [first[d][0], first[d][1]], "second": [first[d][2], first[d][3]],
                  "mulligan": {k: v for k, v in sorted(mull[d].items())},
                  "played": sorted(((c, v[0], v[1]) for c, v in played[d].items() if v[1] >= 5), key=lambda x: -x[1] / x[2]),
                  "early": sorted(((c, v[0], v[1]) for c, v in early[d].items() if v[1] >= 5), key=lambda x: -x[1] / x[2]),
                  "inked": sorted(((c, v[0], v[1]) for c, v in inked[d].items() if v[1] >= 5), key=lambda x: -x[1] / x[2])}
    out["matchups"] = {f"{a} vs {b}": v for (a, b), v in match.items()}
    print(json.dumps(out, indent=1))

main(sys.argv[1:])
