"""Summarise double-elimination runs: placings, aggro v control records. Usage: de_report.py ENTRIES RUN_DIR..."""
import json, sys

CONTROL = {"circle-of-life-worlds", "emerald-amethyst-red", "emerald-ruby-portugal", "emerald-ruby-sky"}
SHORT = {"amber-steel-worlds": "Amber/Steel", "princess-aggro-worlds": "Princess", "emerald-steel-mexico": "Emerald/Steel",
         "circle-of-life-worlds": "Circle of Life", "emerald-amethyst-red": "Emerald/Amethyst",
         "emerald-ruby-portugal": "E/R Portugal", "emerald-ruby-sky": "E/R Sky"}


def series_of(path):
    ser = {}
    for line in open(path):
        g = json.loads(line)
        ser.setdefault((g["stage"], g["a"], g["b"]), []).append(g)
    out = []
    for (st, a, b), gs in ser.items():
        wa = sum(g["w"] == 1 for g in gs)
        wb = sum(g["w"] == 0 for g in gs)
        out.append((st, a, b, wa, wb, gs))
    return out


def main():
    E = {e["name"]: e for e in json.load(open(sys.argv[1]))}
    kind = lambda n: "control" if E[n]["deck"] in CONTROL else "aggro"
    for d in sys.argv[2:]:
        S = series_of(d + "/games.jsonl")
        champ = open(d + "/standings.md").read().split("**Champion: ")[1].split(" (")[0]
        cs = [0, 0]
        cg = [0, 0]
        r1 = [0, 0]
        first = [0, 0]
        for st, a, b, wa, wb, gs in S:
            if kind(a) == kind(b):
                continue
            c_is_a = kind(a) == "control"
            cw, aw = (wa, wb) if c_is_a else (wb, wa)
            cs[0] += cw > aw
            cs[1] += aw > cw
            cg[0] += cw
            cg[1] += aw
            if st == "wb1":
                r1[0] += cw > aw
                r1[1] += aw > cw
        allg = [g for s in S for g in s[5]]
        fw = sum((g["a_first"] and g["w"] == 1) or (not g["a_first"] and g["w"] == 0) for g in allg)
        # placing: elimination stage of each entry (second series loss)
        losses = {}
        last = {}
        order = ["wb1", "lb1", "wb2", "lb2", "wb3", "lb3", "wb4", "lb4", "lb5", "lb6", "grand-final", "grand-final-reset"]
        for st, a, b, wa, wb, gs in sorted(S, key=lambda s: order.index(s[0])):
            loser = b if wa > wb else a
            losses[loser] = losses.get(loser, 0) + 1
            if losses[loser] == 2 or st.startswith("grand"):
                last.setdefault(loser, st)
        gfs = sorted([x for x in S if x[0].startswith("grand")], key=lambda x: x[0])
        g = gfs[-1]
        runner_up = [g[2] if g[3] > g[4] else g[1]]
        print(f"## {d.rstrip('/').split('/')[-1]}\n")
        print(f"Champion **{champ}** ({E[champ]['bot']}, {SHORT[E[champ]['deck']]}, {kind(champ)}); "
              f"runner-up {', '.join(runner_up)}.")
        print(f"Control v aggro: series {cs[0]}-{cs[1]}, games {cg[0]}-{cg[1]} ({cg[0] / max(1, sum(cg)):.0%}); "
              f"round 1 (aggro on the play in game 1) {r1[0]}-{r1[1]}. Going first won {fw} of {len(allg)} games.\n")
        print("| round | winner | loser | score |\n|---|---|---|---|")
        for st, a, b, wa, wb, gs in sorted(S, key=lambda s: order.index(s[0])):
            w, l, sw, sl = (a, b, wa, wb) if wa > wb else (b, a, wb, wa)
            print(f"| {st} | {w} ({SHORT[E[w]['deck']]}) | {l} ({SHORT[E[l]['deck']]}) | {sw}-{sl} |")
        print()


main()
