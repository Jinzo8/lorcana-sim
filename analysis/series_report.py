"""Analyse the Megatron vs Optimus 3,000-game series (tools/series3000.py).
python analysis/series_report.py results/series3000 > results/series3000/REPORT.txt
Writes features.jsonl next to the results (one row per played game, both play orders)."""
import gzip, json, math, os, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.cards import CARDS
from lorcana.decks import DECKS

D = sys.argv[1]
BYNAME = {}
for c in CARDS.values():
    BYNAME[f"{c.name} - {c.version}" if c.version else c.name] = c
AI = ("megatron", "optimus")
SHORT = {"porfiry": "Porfiry", "porfiry-v1": "Porfiry v1", "amber-steel-worlds": "Amber/Steel",
         "circle-of-life-worlds": "Circle of Life", "detectives-worlds": "Detectives",
         "princess-aggro-worlds": "Princess Aggro", "emerald-ruby-worlds": "Emerald/Ruby",
         "emerald-amethyst-red": "Em/Am Red"}

LINE = re.compile(r"^T(\d+) P([01]): (.*)$")


def ci(k, n, z=1.96):
    if n == 0:
        return "  -  "
    p = k / n
    return f"{100*p:5.1f}% ±{100*z*math.sqrt(max(p*(1-p),1e-9)/n):4.1f} (n={n})"


def parse(r):
    tag = f"g{r['i']:04d}_{'M' if r['first']=='megatron' else 'O'}"
    lines = gzip.open(os.path.join(D, "logs", tag + ".log.gz"), "rt").read().splitlines()
    P = [dict(mull=0, inks={}, plays=[], played_names=set(), inked_names=[], quests=0, quest_lore=0,
              challenges=0, kills=0, lost=0, lore_at={}, spent={}, first_quest=None, sings=0, shifts=0)
         for _ in (0, 1)]
    last_chal = None
    lore = [0, 0]
    maxturn = 0
    for ln in lines:
        ln = ln.split("GAME OVER")[0] if "GAME OVER" in ln and not ln.startswith("GAME") else ln
        m = LINE.match(ln)
        if not m:
            continue
        t, p, s = int(m.group(1)), int(m.group(2)), m.group(3)
        maxturn = max(maxturn, t)
        me = P[p]
        st = s.strip()
        if st.startswith("P") and " mulligans " in st:
            q = int(st[1]); P[q]["mull"] = int(st.split()[-1]); continue
        if s.startswith("inks "):
            me["inks"][t] = 1; me["inked_names"].append(s[5:])
        elif s.startswith("plays ") and " for " in s:
            nm, cost = s[6:].rsplit(" for ", 1)
            me["plays"].append((t, nm, int(cost))); me["played_names"].add(nm)
            me["spent"][t] = me["spent"].get(t, 0) + int(cost)
        elif s.startswith("shifts "):
            nm = s[7:].split(" onto ")[0]; cost = int(s.rsplit(" for ", 1)[1])
            me["plays"].append((t, nm, cost)); me["played_names"].add(nm); me["shifts"] += 1
            me["spent"][t] = me["spent"].get(t, 0) + cost
        elif s.startswith("sings "):
            nm = s[6:].split(" with ")[0]
            me["plays"].append((t, nm, 0)); me["played_names"].add(nm); me["sings"] += 1
        elif s.startswith("quests with "):
            mm = re.search(r"\(\+(\d+), now (\d+)\)$", s)
            me["quests"] += 1; me["quest_lore"] += int(mm.group(1)); lore[p] = int(mm.group(2))
            if me["first_quest"] is None:
                me["first_quest"] = t
        elif " challenges " in s and ": deals " in s:
            a, rest = s.split(" challenges ", 1)
            last_chal = (p, a, rest.split(": deals")[0]); me["challenges"] += 1
        elif s.endswith(" is banished"):
            nm = s[:-12].strip()
            if last_chal and nm == last_chal[2]:
                P[1 - last_chal[0]]["lost"] += 1; P[last_chal[0]]["kills"] += 1
            elif last_chal and nm == last_chal[1]:
                P[last_chal[0]]["lost"] += 1; P[1 - last_chal[0]]["kills"] += 1
        else:
            continue
        for q in (0, 1):
            P[q]["lore_at"][t] = lore[q]
    return P, maxturn


def lore_after(pl, t):
    v = 0
    for k in sorted(pl["lore_at"]):
        if k <= t:
            v = pl["lore_at"][k]
    return v


def main():
    rows = [json.loads(l) for l in open(os.path.join(D, "games.jsonl")) if l.strip()]
    by = {(r["i"], r["first"]): r for r in rows}
    out = []
    pr = lambda *a: out.append(" ".join(str(x) for x in a))

    # ---------------- official series (loser goes first, Megatron starts) ----------------
    series, first = [], "megatron"
    i = 0
    while (i, first) in by:
        r = by[(i, first)]; series.append(r)
        w = r["winner"]
        if w is None:
            pass   # draw: same player goes first again
        else:
            first = "optimus" if w == "megatron" else "megatron"
        i += 1
    n = len(series)
    mw = sum(r["winner"] == "megatron" for r in series)
    ow = sum(r["winner"] == "optimus" for r in series)
    pr(f"=== OFFICIAL SERIES: {n} games (loser goes first, Megatron first in game 1) ===")
    pr(f"Megatron {mw}  Optimus {ow}  draws {n-mw-ow}   Megatron win rate {ci(mw, n)}")
    for f in AI:
        s = [r for r in series if r["first"] == f]
        pr(f"  games with {f} first: {len(s)}; first player won {ci(sum(r['winner']==f for r in s), len(s))}")
    streak = best = 0; cur = None; bests = {a: 0 for a in AI}
    for r in series:
        streak = streak + 1 if r["winner"] == cur else 1; cur = r["winner"]
        if cur: bests[cur] = max(bests[cur], streak)
    pr(f"  longest win streaks: {bests}   avg turns {sum(r['turns'] for r in series)/max(n,1):.1f}")
    for k in range(0, n, 500):
        s = series[k:k+500]
        pr(f"  games {k+1}-{k+len(s)}: Megatron {ci(sum(r['winner']=='megatron' for r in s), len(s))}")

    # ---------------- all games, both orders ----------------
    pairs = [(by[(i, "megatron")], by[(i, "optimus")]) for i in sorted({r["i"] for r in rows})
             if (i, "megatron") in by and (i, "optimus") in by]
    allg = [g for p in pairs for g in p]
    pr(f"\n=== ALL GAMES, both play orders: {len(allg)} games ({len(pairs)} complete pairs) ===")
    fw = sum(r["winner"] == r["first"] for r in allg)
    pr(f"First player wins {ci(fw, len(allg))}")
    for a in AI:
        s = [r for r in allg if r["first"] == a]
        pr(f"  {a} on the play wins {ci(sum(r['winner']==a for r in s), len(s))}; "
           f"on the draw wins {ci(sum(r['winner']==a for r in allg if r['first']!=a), len(s))}")
    mtot = sum(r["winner"] == "megatron" for r in allg)
    pr(f"Megatron overall {ci(mtot, len(allg))}")
    same = sum(a["winner"] == b["winner"] for a, b in pairs)
    pr(f"Pairs (same decks+shuffles, both orders): same winner both ways {ci(same, len(pairs))}; "
       f"the play order decided the game in {ci(sum(a['winner']=='megatron' and b['winner']=='optimus' for a,b in pairs), len(pairs))}, "
       f"the second player won both ways in {ci(sum(a['winner']=='optimus' and b['winner']=='megatron' for a,b in pairs), len(pairs))}")

    # deck strength (pooled over both AIs)
    pr("\n--- Deck win rates (both AIs pooled, mirrors excluded) ---")
    dk = defaultdict(lambda: [0, 0]); dkf = defaultdict(lambda: [0, 0, 0, 0])
    for r in allg:
        if r["deck_megatron"] == r["deck_optimus"]:
            continue
        for a in AI:
            d = r["deck_" + a]; dk[d][1] += 1; dk[d][0] += r["winner"] == a
            j = 0 if r["first"] == a else 2
            dkf[d][j+1] += 1; dkf[d][j] += r["winner"] == a
    for d, (w, t) in sorted(dk.items(), key=lambda x: -x[1][0]/x[1][1]):
        a = dkf[d]
        gap = 100*(a[0]/max(a[1],1) - a[2]/max(a[3],1))
        pr(f"  {SHORT[d]:15s} {ci(w,t)}   on play {100*a[0]/max(a[1],1):5.1f}%  on draw {100*a[2]/max(a[3],1):5.1f}%  play edge {gap:+5.1f}")

    pr("\n--- Matchup matrix: row deck's win rate vs column deck (both AIs, both orders) ---")
    decks = sorted(dk, key=lambda d: -dk[d][0]/dk[d][1])
    mm = defaultdict(lambda: [0, 0])
    for r in allg:
        for a in AI:
            b = AI[1 - AI.index(a)]
            mm[(r["deck_"+a], r["deck_"+b])][1] += 1; mm[(r["deck_"+a], r["deck_"+b])][0] += r["winner"] == a
    pr(" " * 16 + "".join(f"{SHORT[d][:9]:>10s}" for d in decks))
    for d in decks:
        pr(f"{SHORT[d]:16s}" + "".join(f"{(100*mm[(d,e)][0]/mm[(d,e)][1]) if mm[(d,e)][1] else float('nan'):9.0f}%" for e in decks))

    pr("\n--- Megatron win rate by its own deck (vs Optimus, all orders) ---")
    for d in decks:
        s = [r for r in allg if r["deck_megatron"] == d]
        s2 = [r for r in allg if r["deck_optimus"] == d]
        pr(f"  {SHORT[d]:15s} Megatron with it {ci(sum(r['winner']=='megatron' for r in s), len(s))}   "
           f"Optimus with it {ci(sum(r['winner']=='optimus' for r in s2), len(s2))}")

    # ---------------- game dynamics from logs ----------------
    feats = []
    for r in allg:
        P, mt = parse(r)
        f0 = 0 if r["first"] == "megatron" else 1    # seat of the first player
        w = None if r["winner"] is None else AI.index(r["winner"])
        feats.append((r, P, f0, w))
    with open(os.path.join(D, "features.jsonl"), "w") as fo:
        for r, P, f0, w in feats:
            fo.write(json.dumps({"i": r["i"], "first": r["first"], "winner": r["winner"], "turns": r["turns"],
                                 "players": [{k: (sorted(v) if isinstance(v, set) else v) for k, v in p.items()
                                              if k not in ("lore_at", "spent", "inks")} for p in P]}) + "\n")

    pr("\n=== TEMPO AND THE LORE RACE (all games) ===")
    pr("Win chance of the player AHEAD in lore after each round (ties excluded), and the lead needed:")
    for rd in (2, 3, 4, 5, 6, 7, 8):
        t = 2 * rd
        ahead = tot = 0; bylead = defaultdict(lambda: [0, 0])
        for r, P, f0, w in feats:
            if w is None or r["turns"] < t:
                continue
            l = [lore_after(P[0], t), lore_after(P[1], t)]
            d = l[0] - l[1]
            if d == 0:
                continue
            lead = 0 if d > 0 else 1
            tot += 1; ahead += w == lead
            b = min(abs(d), 6) if abs(d) < 6 else 6
            bylead[b][1] += 1; bylead[b][0] += w == lead
        pr(f"  after round {rd}: leader wins {ci(ahead, tot)}  | by lead " +
           " ".join(f"{k}{'+' if k==6 else ''}:{100*v[0]/v[1]:.0f}%" for k, v in sorted(bylead.items()) if v[1] >= 20))

    pr("\nFirst to quest:")
    k = t_ = 0; early = defaultdict(lambda: [0, 0])
    for r, P, f0, w in feats:
        if w is None: continue
        q = [P[0]["first_quest"] or 999, P[1]["first_quest"] or 999]
        if q[0] == q[1]: continue
        fq = 0 if q[0] < q[1] else 1
        t_ += 1; k += w == fq
        early[("first player" if fq == f0 else "second player")][1] += 1
        early[("first player" if fq == f0 else "second player")][0] += w == fq
    pr(f"  the player who quests first wins {ci(k, t_)}; " + "; ".join(f"when that's the {a}: {ci(*v)}" for a, v in early.items()))

    pr("\nInk spent on cards by end of round N (board development), win chance of the bigger spender:")
    for rd in (2, 3, 4, 5, 6):
        t = 2 * rd; k = n_ = 0
        for r, P, f0, w in feats:
            if w is None or r["turns"] < t: continue
            s = [sum(v for tt, v in P[q]["spent"].items() if tt <= t) for q in (0, 1)]
            if s[0] == s[1]: continue
            n_ += 1; k += w == (0 if s[0] > s[1] else 1)
        pr(f"  round {rd}: {ci(k, n_)}")

    pr("\nInkwell: missed ink drops in the first 5 own turns (turn index <= 10), win rate:")
    mb = defaultdict(lambda: [0, 0])
    for r, P, f0, w in feats:
        if w is None: continue
        for q in (0, 1):
            own = [t for t in range(1, 11) if (t % 2 == 1) == (q == f0)]
            miss = sum(1 for t in own if t not in P[q]["inks"] and t <= r["turns"])
            mb[min(miss, 3)][1] += 1; mb[min(miss, 3)][0] += w == q
    pr("  " + "  ".join(f"{k}{'+' if k==3 else ''} missed: {ci(*v)}" for k, v in sorted(mb.items())))
    ik = defaultdict(lambda: [0, 0])
    for r, P, f0, w in feats:
        if w is None: continue
        for q in (0, 1):
            n_ink = len(P[q]["inks"]); ik[min(n_ink // 2 * 2, 12)][1] += 1; ik[min(n_ink // 2 * 2, 12)][0] += w == q
    pr("  total cards inked over the game -> win rate: " + "  ".join(f"{k}-{k+1}:{100*v[0]/v[1]:.0f}% (n={v[1]})" for k, v in sorted(ik.items()) if v[1] >= 30))

    pr("\nQuesting vs challenging (per player per game):")
    for lab, key in (("quests", "quests"), ("challenges made", "challenges"), ("characters banished by challenges", "kills"),
                     ("own characters lost in challenges", "lost")):
        wv = [P[w][key] for r, P, f0, w in feats if w is not None]
        lv = [P[1-w][key] for r, P, f0, w in feats if w is not None]
        pr(f"  {lab:38s} winner avg {sum(wv)/len(wv):5.2f}   loser avg {sum(lv)/len(lv):5.2f}")
    kd = defaultdict(lambda: [0, 0])
    for r, P, f0, w in feats:
        if w is None: continue
        d = (P[0]["kills"] - P[0]["lost"]) - (P[1]["kills"] - P[1]["lost"])
        if d == 0: continue
        b = min(abs(d), 4)
        kd[b][1] += 1; kd[b][0] += w == (0 if d > 0 else 1)
    pr("  winning the challenge trade (net banishes) by k -> win rate: " + "  ".join(f"{k}{'+' if k==4 else ''}:{ci(*v)}" for k, v in sorted(kd.items())))
    for a in AI:
        q = AI.index(a)
        c = [P[q]["challenges"] for r, P, f0, w in feats]; qu = [P[q]["quests"] for r, P, f0, w in feats]
        pr(f"  {a}: {sum(qu)/len(qu):.1f} quests and {sum(c)/len(c):.1f} challenges per game; "
           f"shifts {sum(P[q]['shifts'] for r,P,f0,w in feats)/len(feats):.2f}, songs sung {sum(P[q]['sings'] for r,P,f0,w in feats)/len(feats):.2f}")

    pr("\nMulligans (cards sent back) -> win rate:")
    mb = defaultdict(lambda: [0, 0])
    for r, P, f0, w in feats:
        if w is None: continue
        for q in (0, 1):
            mb[min(P[q]["mull"], 5)][1] += 1; mb[min(P[q]["mull"], 5)][0] += w == q
    pr("  " + "  ".join(f"{k}{'+' if k==5 else ''}: {ci(*v)}" for k, v in sorted(mb.items())))

    pr("\nGame length vs first-player win rate:")
    gl = defaultdict(lambda: [0, 0])
    for r in allg:
        if r["winner"] is None: continue
        b = min(r["turns"] // 4 * 4, 28)
        gl[b][1] += 1; gl[b][0] += r["winner"] == r["first"]
    pr("  " + "  ".join(f"T{k}-{k+3}: {100*v[0]/v[1]:.0f}% (n={v[1]})" for k, v in sorted(gl.items()) if v[1] >= 20))

    # ---------------- cards ----------------
    pr("\n=== CARDS: win-rate lift when a card is played (vs its deck's average), all games ===")
    base = defaultdict(lambda: [0, 0]); cp = defaultdict(lambda: [0, 0]); cpe = defaultdict(lambda: [0, 0])
    cinked = defaultdict(lambda: [0, 0])
    for r, P, f0, w in feats:
        if w is None: continue
        for q in (0, 1):
            d = r["deck_" + AI[q]]; won = w == q
            base[d][1] += 1; base[d][0] += won
            for nm in P[q]["played_names"]:
                cp[(d, nm)][1] += 1; cp[(d, nm)][0] += won
            for t, nm, c in P[q]["plays"]:
                if t <= 6:
                    cpe[(d, nm)][1] += 1; cpe[(d, nm)][0] += won
            for nm in set(P[q]["inked_names"]):
                cinked[(d, nm)][1] += 1; cinked[(d, nm)][0] += won
    for d in decks:
        b = base[d][0] / base[d][1]
        rowsd = [(nm, v) for (dd, nm), v in cp.items() if dd == d and v[1] >= 40]
        rowsd.sort(key=lambda x: -(x[1][0]/x[1][1]))
        pr(f"\n{SHORT[d]} (deck win rate {100*b:.1f}%, {base[d][1]} games). Lift when played / when inked:")
        for nm, v in rowsd[:6] + [("...", None)] + rowsd[-4:]:
            if v is None: pr("    ..."); continue
            c = BYNAME.get(nm); ck = cinked.get((d, nm), [0, 0])
            il = f"{100*(ck[0]/ck[1]-b):+5.1f} (n={ck[1]})" if ck[1] >= 30 else "   -"
            pr(f"    {nm[:42]:42s} cost {c.cost if c else '?'}  played {100*v[1]/base[d][1]:4.0f}% of games  lift {100*(v[0]/v[1]-b):+5.1f}   inked lift {il}")

    # cost-curve: early plays
    pr("\nEarly board: number of cards played by the end of own turn 3 -> win rate (all decks):")
    eb = defaultdict(lambda: [0, 0])
    for r, P, f0, w in feats:
        if w is None: continue
        for q in (0, 1):
            lim = 5 if q == f0 else 6
            k_ = sum(1 for t, nm, c in P[q]["plays"] if t <= lim)
            eb[min(k_, 5)][1] += 1; eb[min(k_, 5)][0] += w == q
    pr("  " + "  ".join(f"{k}{'+' if k==5 else ''}: {ci(*v)}" for k, v in sorted(eb.items())))

    print("\n".join(out))


if __name__ == "__main__":
    main()
