"""Analyse best-of-3 match files from match.py.

Usage: python analyze_bo3.py results/bo3/bo3-100.jsonl [more.jsonl ...] [--json out.json]
Prints matchup tables, going-first effects, game-3 and comeback rates, mulligans, and key cards
(win rate when a card was in the kept opening hand vs not, and lore quested per card).
"""
import json
import math
import sys
from collections import Counter, defaultdict

from lorcana.cards import CARDS

SHORT = {"porfiry": "Porfiry", "porfiry-v1": "Porfiry v1", "amber-steel-worlds": "Amber/Steel (W#6)",
         "lilo-stitch-songs": "Lilo&Stitch Songs", "circle-of-life-worlds": "Circle of Life (W#1)",
         "detectives-worlds": "Detectives (W#4)",
         "princess-aggro-worlds": "Princess Aggro (W#3)", "emerald-ruby-worlds": "Emerald/Ruby (W#6)",
         "emerald-amethyst-red": "Emerald/Amethyst RED (London #4)"}


def ci(k, n):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    return p, 1.96 * math.sqrt(p * (1 - p) / n)


def load(paths):
    ms = []
    for p in paths:
        ms += [json.loads(l) for l in open(p)]
    return ms


def games_of(m):
    return [g for g in m["games"] if g["winner"] is not None]


def analyse(ms):
    out = {}
    decks = sorted({m["deck_a"] for m in ms} | {m["deck_b"] for m in ms}, key=list(SHORT).index)
    # ---- matchups (from each deck's side)
    mw = defaultdict(lambda: [0, 0])   # (deck, opp) -> [match wins, matches]
    gw = defaultdict(lambda: [0, 0])   # (deck, opp) -> [game wins, games]
    for m in ms:
        sides = (m["deck_a"], m["deck_b"])
        for s in (0, 1):
            k = (sides[s], sides[1 - s])
            mw[k][1] += 1; mw[k][0] += m["winner"] == s
            for g in games_of(m):
                gw[k][1] += 1; gw[k][0] += g["winner"] == s
    out["decks"] = decks
    out["match_matrix"] = {f"{a}|{b}": mw[(a, b)] for a in decks for b in decks if mw[(a, b)][1]}
    out["game_matrix"] = {f"{a}|{b}": gw[(a, b)] for a in decks for b in decks if gw[(a, b)][1]}
    overall = {}
    for d in decks:
        w = sum(v[0] for (a, _), v in mw.items() if a == d); n = sum(v[1] for (a, _), v in mw.items() if a == d)
        gwn = sum(v[0] for (a, _), v in gw.items() if a == d); gn = sum(v[1] for (a, _), v in gw.items() if a == d)
        overall[d] = {"match": [w, n], "game": [gwn, gn]}
    out["overall"] = overall
    # ---- going first
    first = Counter(); per_deck_first = defaultdict(Counter)
    for m in ms:
        sides = (m["deck_a"], m["deck_b"])
        for i, g in enumerate(games_of(m)):
            tag = "g1" if i == 0 else "g2+"
            first[tag + "_n"] += 1; first[tag + "_w"] += g["winner"] == g["first"]
            d = sides[g["first"]]; e = sides[1 - g["first"]]
            per_deck_first[d]["first_n"] += 1; per_deck_first[d]["first_w"] += g["winner"] == g["first"]
            per_deck_first[e]["second_n"] += 1; per_deck_first[e]["second_w"] += g["winner"] != g["first"]
    out["first"] = dict(first)
    out["first_by_deck"] = {d: dict(v) for d, v in per_deck_first.items()}
    # ---- game 3, sweeps, comebacks, coin flip
    n = len(ms)
    g3 = sum(len(games_of(m)) == 3 for m in ms)
    comeback = sum(games_of(m)[0]["winner"] != m["winner"] for m in ms)
    g1_winner_wins = n - comeback
    coin = sum(games_of(m)[0]["first"] == m["winner"] for m in ms)
    g3_first = [0, 0]
    for m in ms:
        gs = games_of(m)
        if len(gs) == 3:
            g3_first[1] += 1; g3_first[0] += gs[2]["winner"] == gs[2]["first"]
    out["series"] = {"matches": n, "game3": g3, "comebacks": comeback, "g1_winner_wins_match": g1_winner_wins,
                     "coin_winner_wins_match": coin, "game3_first_player": g3_first}
    # ---- game length / lore / mulligans / ink
    lens = defaultdict(list)
    mull = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    missed = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for m in ms:
        sides = (m["deck_a"], m["deck_b"])
        key = "|".join(sorted(sides))
        for g in games_of(m):
            lens[key].append(g["turns"])
            for s in (0, 1):
                k = min(2, g["mulligan"][s])
                mull[sides[s]][k][1] += 1; mull[sides[s]][k][0] += g["winner"] == s
                mi = min(2, g["missed_ink"][s])
                missed[sides[s]][mi][1] += 1; missed[sides[s]][mi][0] += g["winner"] == s
    out["length"] = {k: sum(v) / len(v) for k, v in lens.items()}
    out["mulligan"] = {d: {k: v for k, v in x.items()} for d, x in mull.items()}
    out["missed_ink"] = {d: {k: v for k, v in x.items()} for d, x in missed.items()}
    # ---- key cards: opening hand presence, played at all, lore by card
    cards = {}
    for d in decks:
        inhand = defaultdict(lambda: [0, 0]); notin = defaultdict(lambda: [0, 0])
        played = defaultdict(lambda: [0, 0]); lore = Counter(); total_lore = 0; ng = 0
        for m in ms:
            sides = (m["deck_a"], m["deck_b"])
            for s in (0, 1):
                if sides[s] != d:
                    continue
                for g in games_of(m):
                    ng += 1
                    won = g["winner"] == s
                    hand = set(g["opening"][s])
                    pl = {c for _, c in g["plays"][s]}
                    for cid in set(_deck(d)):
                        tgt = inhand if cid in hand else notin
                        tgt[cid][1] += 1; tgt[cid][0] += won
                        if cid in pl:
                            played[cid][1] += 1; played[cid][0] += won
                    for cid, v in g["quest_lore"][s].items():
                        lore[cid] += v; total_lore += v
        rows = []
        for cid in set(_deck(d)):
            a, b = inhand[cid], notin[cid]
            ra = a[0] / a[1] if a[1] else float("nan"); rb = b[0] / b[1] if b[1] else float("nan")
            rows.append({"id": cid, "name": CARDS[cid].full_name, "in_hand": a, "not_in_hand": b,
                         "delta": ra - rb if a[1] and b[1] else None, "played": played[cid],
                         "lore_per_game": lore[cid] / max(1, ng), "lore_share": lore[cid] / max(1, total_lore)})
        cards[d] = sorted(rows, key=lambda r: -(r["delta"] if r["delta"] is not None else -9))
    out["cards"] = cards
    return out


_DECKS = None


def _deck(d):
    global _DECKS
    if _DECKS is None:
        from lorcana.decks import DECKS
        _DECKS = DECKS
    return _DECKS[d]


def pct(v):
    return f"{100 * v[0] / v[1]:.0f}% ({v[0]}/{v[1]})" if v[1] else "-"


def report(o):
    L = []
    s = o["series"]
    L.append(f"Matches: {s['matches']}")
    L.append("\nOverall (match win %, game win %):")
    for d in o["decks"]:
        v = o["overall"][d]
        L.append(f"  {SHORT[d]:22s} matches {pct(v['match']):16s} games {pct(v['game'])}")
    L.append("\nMatch win % (row deck vs column deck):")
    L.append(" " * 22 + "".join(f"{SHORT[d][:12]:>14s}" for d in o["decks"]))
    for a in o["decks"]:
        row = f"{SHORT[a][:20]:22s}"
        for b in o["decks"]:
            v = o["match_matrix"].get(f"{a}|{b}")
            row += f"{(f'{100*v[0]/v[1]:.0f}% n={v[1]}' if v else '-'):>14s}"
        L.append(row)
    L.append("\nGame win % (row vs column):")
    for a in o["decks"]:
        row = f"{SHORT[a][:20]:22s}"
        for b in o["decks"]:
            v = o["game_matrix"].get(f"{a}|{b}")
            row += f"{(f'{100*v[0]/v[1]:.0f}% n={v[1]}' if v else '-'):>14s}"
        L.append(row)
    f = o["first"]
    L.append(f"\nGoing first wins: game 1 (coin flip) {pct([f['g1_w'], f['g1_n']])}; "
             f"games 2-3 (loser picks first) {pct([f['g2+_w'], f['g2+_n']])}")
    L.append(f"Game 3 played in {pct([s['game3'], s['matches']])} of matches; game-3 first player wins {pct(s['game3_first_player'])}")
    L.append(f"Game 1 winner takes the match {pct([s['g1_winner_wins_match'], s['matches']])}; "
             f"coin-flip winner takes the match {pct([s['coin_winner_wins_match'], s['matches']])}")
    L.append("\nGoing first vs second by deck (game win %):")
    for d in o["decks"]:
        v = o["first_by_deck"][d]
        L.append(f"  {SHORT[d]:22s} first {pct([v.get('first_w', 0), v.get('first_n', 0)]):16s} second {pct([v.get('second_w', 0), v.get('second_n', 0)])}")
    L.append("\nAverage game length (turns, both players):")
    for k, v in sorted(o["length"].items(), key=lambda x: x[1]):
        a, b = k.split("|")
        L.append(f"  {SHORT[a]} vs {SHORT[b]}: {v:.1f}")
    L.append("\nWin % by mulligan size (0 / 1 / 2+ cards):")
    for d in o["decks"]:
        v = o["mulligan"][d]
        L.append(f"  {SHORT[d]:22s} " + "  ".join(pct(v[k]) if k in v else "-" for k in (0, 1, 2)))
    L.append("\nWin % by missed ink drops in first 6 turns (0 / 1 / 2+):")
    for d in o["decks"]:
        v = o["missed_ink"][d]
        L.append(f"  {SHORT[d]:22s} " + "  ".join(pct(v[k]) if k in v else "-" for k in (0, 1, 2)))
    L.append("\nKey cards (win % with the card in the kept opening hand minus without; top lore earners)")
    for d in o["decks"]:
        rows = [r for r in o["cards"][d] if r["delta"] is not None and r["in_hand"][1] >= 15]
        L.append(f"  {SHORT[d]}:")
        for r in rows[:3]:
            L.append(f"    + {r['name']:42s} {100*r['delta']:+.0f} pts (in hand {pct(r['in_hand'])})")
        for r in rows[-3:]:
            L.append(f"    - {r['name']:42s} {100*r['delta']:+.0f} pts (in hand {pct(r['in_hand'])})")
        top = sorted(o["cards"][d], key=lambda r: -r["lore_per_game"])[:3]
        L.append("    lore: " + "; ".join(f"{r['name']} {r['lore_per_game']:.1f}/game ({100*r['lore_share']:.0f}%)" for r in top))
    return "\n".join(L)


def main():
    args = sys.argv[1:]
    jout = None
    if "--json" in args:
        i = args.index("--json"); jout = args[i + 1]; args = args[:i] + args[i + 2:]
    ms = load(args)
    if any("match_points" in m for m in ms):
        # tournament runs (match.py --swiss / --single-elim, P10): expected match points per deck
        pts = defaultdict(lambda: [0, 0, 0])   # deck -> [points, matches, draws]
        for m in ms:
            for s, d in enumerate((m["deck_a"], m["deck_b"])):
                pts[d][0] += m.get("match_points", [0, 0])[s]
                pts[d][1] += 1
                pts[d][2] += m["winner"] is None
        print("Match points per match (win 3, draw 1, loss 0):")
        for d, (p, n, dr) in sorted(pts.items(), key=lambda x: -x[1][0] / x[1][1]):
            print(f"  {SHORT.get(d, d):34s} {p / n:.2f} ({n} matches, {dr} drawn)")
        print()
    ms = [m for m in ms if m["winner"] is not None and games_of(m)]
    o = analyse(ms)
    print(report(o))
    if jout:
        json.dump(o, open(jout, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
