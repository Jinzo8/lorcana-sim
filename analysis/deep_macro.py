"""Macro study of tools/deep_bo3.py runs (Megatron = seat 0, Optimus = seat 1).

python analysis/deep_macro.py results/deep-bo3 [--examples]

Sections: results, tempo curves, inking, card economy, quest vs challenge, punished questers, visible lethal,
missed wins, and a logistic fit of "what a resource is worth in lore" from end-of-turn snapshots.
"""
import gzip, json, math, os, re, sys
from collections import Counter, defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.cards import CARDS

AI = ["megatron", "optimus"]
NAME = {}
for d in CARDS.values():
    NAME[f"{d.name} - {d.version}" if d.version else d.name] = d
HDR = re.compile(r"^T(\d+) P([01]): (.*)$")
CH = re.compile(r"^(.*) challenges (.*): deals (\d+), takes (\d+)$")
QU = re.compile(r"^quests with (.*) \(\+(\d+), now (\d+)\)$")
STAT = ["hand", "chars", "blore", "ink", "lore", "deck", "bcost", "discard"]


def parse(path):
    """-> list of events (turn, player, kind, data)."""
    ev = []
    last_ch = None
    for ln in gzip.open(path, "rt").read().split("\n"):
        m = HDR.match(ln)
        if not m:
            continue
        t, p, s = int(m[1]), int(m[2]), m[3]
        st = s.strip()
        if st.startswith("inks "):
            ev.append((t, p, "ink", st[5:])); last_ch = None
        elif st.startswith("plays ") or st.startswith("shifts "):
            ev.append((t, p, "play", st)); last_ch = None
        elif st.startswith("sings") or " sings " in st:
            ev.append((t, p, "sing", st)); last_ch = None
        elif QU.match(st):
            q = QU.match(st)
            ev.append((t, p, "quest", (q[1], int(q[2]), int(q[3])))); last_ch = None
        elif CH.match(st):
            c = CH.match(st)
            last_ch = [c[1], c[2], int(c[3]), int(c[4]), False, False]
            ev.append((t, p, "challenge", last_ch))
        elif st.endswith(" is banished"):
            nm = st[:-len(" is banished")]
            if last_ch is not None and nm == last_ch[0] and not last_ch[4]:
                last_ch[4] = True
            elif last_ch is not None and nm == last_ch[1] and not last_ch[5]:
                last_ch[5] = True
            ev.append((t, p, "banish", nm))
        elif "GAME OVER" in st:
            ev.append((t, p, "over", st))
    return ev


def load(d):
    ms = [json.loads(l) for l in open(os.path.join(d, "matches.jsonl")) if l.strip()]
    games = []
    for m in ms:
        for g in m["games"]:
            g = dict(g)
            g["match"] = m["match"]; g["decks"] = [m["deck_megatron"], m["deck_optimus"]]
            g["log"] = os.path.join(d, "logs", f"m{m['match']:04d}_g{g['g']}.log.gz")
            g["fseat"] = 0 if g["first"] == "megatron" else 1
            g["wseat"] = {"megatron": 0, "optimus": 1, None: None}[g["winner"]]
            games.append(g)
    return ms, games


def pct(a, b):
    return f"{100*a/b:.1f}%" if b else "-"


def ci(k, n):
    if not n:
        return "-"
    p = k / n
    return f"{100*p:.1f}% ± {196*math.sqrt(p*(1-p)/n):.1f}"


def own_rows(g, p):
    """end-of-own-turn snapshots for seat p, numbered 1.. (k = p's k-th turn)."""
    out = []
    for r in g["timeline"]:
        if r[1] == p:
            out.append(r)
    return out


def snap(r, p):
    return dict(zip(STAT, r[3 + p]))


def main():
    d = sys.argv[1]
    want_ex = "--examples" in sys.argv
    ms, games = load(d)
    games = [g for g in games if g["wseat"] is not None]
    P = print
    P(f"# Deep Bo3 macro report: {len(ms)} matches, {len(games)} decided games\n")

    # ---------------- results
    mw = Counter(m["winner"] for m in ms)
    P("## Results")
    P(f"- Matches: Megatron {mw['megatron']}, Optimus {mw['optimus']} (Megatron {ci(mw['megatron'], len(ms))})")
    gw = Counter(g["winner"] for g in games)
    P(f"- Games: Megatron {gw['megatron']}, Optimus {gw['optimus']} (Megatron {ci(gw['megatron'], len(games))})")
    fw = sum(g["wseat"] == g["fseat"] for g in games)
    P(f"- First player wins {ci(fw, len(games))} of games")
    for a in (0, 1):
        on = [g for g in games if g["fseat"] == a]; off = [g for g in games if g["fseat"] != a]
        P(f"  - {AI[a]}: on the play {ci(sum(g['wseat']==a for g in on), len(on))}, "
          f"on the draw {ci(sum(g['wseat']==a for g in off), len(off))}")
    g3 = [m for m in ms if len([g for g in m["games"] if g["winner"]]) == 3]
    g1conv = sum(m["games"][0]["winner"] == m["winner"] for m in ms if m["games"][0]["winner"])
    P(f"- Game 3 reached in {pct(len(g3), len(ms))} of matches; game 1 winner takes the match {pct(g1conv, len(ms))}")
    mirror = [m for m in ms if m["deck_megatron"] == m["deck_optimus"]]
    P(f"- Mirror matches: {len(mirror)}, Megatron wins {pct(sum(m['winner']=='megatron' for m in mirror), len(mirror))}")
    tl = Counter(g["turns"] for g in games)
    P(f"- Game length: median {sorted(g['turns'] for g in games)[len(games)//2]} turns (both players)")
    # deck table
    dw = defaultdict(lambda: [0, 0])
    for g in games:
        for s in (0, 1):
            dw[g["decks"][s]][1] += 1; dw[g["decks"][s]][0] += g["wseat"] == s
    P("\n| Deck | Game win rate (both AIs) | Games |\n|---|---|---|")
    for k, v in sorted(dw.items(), key=lambda kv: -kv[1][0] / kv[1][1]):
        P(f"| {k} | {pct(*v)} | {v[1]} |")

    # ---------------- parse logs
    EV = {}
    for g in games:
        try:
            EV[id(g)] = parse(g["log"])
        except Exception:
            EV[id(g)] = []

    # ---------------- tempo curves
    P("\n## Tempo: end of own turn k (averages)")
    P("Columns: ink, unspent ink, cards in hand, characters, board lore, lore. W/L = that AI's winning vs losing games.\n")
    P("| AI | play/draw | k | ink | unspent | hand | chars | board lore | lore | lore (W) | lore (L) | board lore (W) | board lore (L) |")
    P("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for a in (0, 1):
        for onplay in (True, False):
            for k in range(1, 9):
                rows = []
                for g in games:
                    if (g["fseat"] == a) != onplay:
                        continue
                    own = own_rows(g, a)
                    if len(own) >= k:
                        r = own[k - 1]; s = snap(r, a)
                        rows.append((s, r[2], g["wseat"] == a))
                if len(rows) < 30:
                    continue
                av = lambda f: sum(f(x) for x in rows) / len(rows)
                W = [x for x in rows if x[2]]; L = [x for x in rows if not x[2]]
                avw = lambda xs, key: sum(x[0][key] for x in xs) / len(xs) if xs else float("nan")
                P(f"| {AI[a]} | {'play' if onplay else 'draw'} | {k} | {av(lambda x: x[0]['ink']):.2f} | {av(lambda x: x[1]):.2f} | "
                  f"{av(lambda x: x[0]['hand']):.2f} | {av(lambda x: x[0]['chars']):.2f} | {av(lambda x: x[0]['blore']):.2f} | "
                  f"{av(lambda x: x[0]['lore']):.2f} | {avw(W,'lore'):.1f} | {avw(L,'lore'):.1f} | {avw(W,'blore'):.2f} | {avw(L,'blore'):.2f} |")

    # ---------------- inking
    P("\n## Inking")
    for a in (0, 1):
        inks = []; cost = Counter(); lore2 = 0; nk = 0; late = 0; lates = 0; skip = 0; skipn = 0
        typ = Counter()
        for g in games:
            ev = EV[id(g)]
            own_turns = sorted({t for t, p, *_ in ev if p == a})
            ti = {t: i + 1 for i, t in enumerate(own_turns)}
            n = 0
            inked_turn = set()
            for t, p, kind, x in ev:
                if p == a and kind == "ink":
                    n += 1; inked_turn.add(t)
                    dd = NAME.get(x)
                    if dd:
                        cost[min(dd.cost, 7)] += 1; nk += 1
                        typ[dd.type] += 1
                        if dd.type == "character" and dd.lore >= 2:
                            lore2 += 1
                    if ti.get(t, 0) >= 8:
                        late += 1
            inks.append(n)
            for t in own_turns[:6]:
                skipn += 1; skip += t not in inked_turn
        P(f"- {AI[a]}: {sum(inks)/len(inks):.2f} cards inked per game; skipped inking in {pct(skip, skipn)} of own turns 1-6; "
          f"inks on own turn 8+: {late/len(games):.2f} per game")
        P(f"  - inked card cost mix: " + ", ".join(f"{c}{'+' if c==7 else ''}: {pct(cost[c], nk)}" for c in sorted(cost)))
        P(f"  - inked card types: " + ", ".join(f"{k} {pct(v, nk)}" for k, v in typ.most_common()) +
          f"; characters with 2+ lore: {pct(lore2, nk)}")
    # ink lead vs win
    P("\nInk lead at the end of each side's 5th turn vs result (winner's view):")
    for a in (0, 1):
        c = Counter()
        for g in games:
            oa, ob = own_rows(g, a), own_rows(g, 1 - a)
            if len(oa) >= 5 and len(ob) >= 5:
                diff = snap(oa[4], a)["ink"] - snap(ob[4], 1 - a)["ink"]
                c[(max(-2, min(2, diff)), g["wseat"] == a)] += 1
        P(f"- {AI[a]}: " + ", ".join(f"ink {'+' if k>0 else ''}{k}: wins {pct(c[(k,True)], c[(k,True)]+c[(k,False)])} (n={c[(k,True)]+c[(k,False)]})" for k in range(-2, 3)))

    # ---------------- quest vs challenge
    P("\n## Quest vs challenge")
    P("| AI | quests/game | challenges/game | clean kills | trades | chip (nobody dies) | attacker dies only | quester banished on opp's next turn |")
    P("|---|---|---|---|---|---|---|---|")
    ck_diff = Counter()
    for a in (0, 1):
        q = ch = 0; out = Counter(); qn = qb = 0
        for g in games:
            ev = EV[id(g)]
            quested = defaultdict(set)
            for t, p, kind, x in ev:
                if kind == "quest" and p == a:
                    q += 1; quested[t].add(x[0]); qn += 1
                if kind == "challenge" and p == a:
                    ch += 1
                    out[("kill" if x[5] and not x[4] else "trade" if x[5] and x[4] else "chip" if not x[4] else "suicide")] += 1
            # questers of a banished in a challenge during a's opponent's next turn
            for t, names in quested.items():
                hit = set()
                for tt, p, kind, x in ev:
                    if tt == t + 1 and p != a and kind == "challenge" and x[5] and x[1] in names:
                        hit.add(x[1])
                qb += len(hit)
        tot = sum(out.values()) or 1
        P(f"| {AI[a]} | {q/len(games):.1f} | {ch/len(games):.2f} | {pct(out['kill'], tot)} | {pct(out['trade'], tot)} | "
          f"{pct(out['chip'], tot)} | {pct(out['suicide'], tot)} | {pct(qb, qn)} |")
    # clean-kill differential vs win
    c = Counter()
    for g in games:
        k = [0, 0]
        for t, p, kind, x in EV[id(g)]:
            if kind == "challenge" and x[5] and not x[4]:
                k[p] += 1
        dlt = k[0] - k[1]
        if dlt:
            c[(dlt > 0) == (g["wseat"] == 0)] += 1
    P(f"\nThe side with more clean kills won {pct(c[True], c[True]+c[False])} of games where kills differed (n={c[True]+c[False]}).")

    # challenge rate by race position
    P("\nChallenges per own turn by race position at the start of that turn (clock = turns needed to reach 20 at current board lore):")
    P("| AI | far behind (clock 2+ slower) | behind | even | ahead | far ahead |\n|---|---|---|---|---|---|")
    for a in (0, 1):
        bucket = defaultdict(lambda: [0, 0])
        for g in games:
            ev = EV[id(g)]
            chs = Counter(t for t, p, kind, x in ev if kind == "challenge" and p == a)
            tl = g["timeline"]
            for i, r in enumerate(tl):
                if r[1] == a or i + 1 >= len(tl):
                    continue      # we need the state at the end of the opponent's turn, then a's turn
                nxt = tl[i + 1]
                if nxt[1] != a:
                    continue
                s, o = snap(r, a), snap(r, 1 - a)
                clk = lambda z: math.ceil((20 - z["lore"]) / z["blore"]) if z["blore"] else 99
                diff = min(clk(o), 9) - min(clk(s), 9)   # >0: we are faster
                b = "far behind" if diff <= -2 else "behind" if diff == -1 else "even" if diff == 0 else "ahead" if diff == 1 else "far ahead"
                bucket[b][0] += chs[nxt[0]]; bucket[b][1] += 1
        P(f"| {AI[a]} | " + " | ".join(f"{bucket[b][0]/bucket[b][1]:.2f} (n={bucket[b][1]})" if bucket[b][1] else "-"
                                       for b in ("far behind", "behind", "even", "ahead", "far ahead")) + " |")
    P("\nGame win rate by what the player did that turn, per race position (both AIs; 'race' = quested with at least "
      "half the available lore and made no challenge, 'fight' = at least one challenge):")
    P("| position | race: win % (n) | fight: win % (n) |\n|---|---|---|")
    res = defaultdict(lambda: [0, 0])
    for g in games:
        ev = EV[id(g)]
        chs = Counter((t, p) for t, p, kind, x in ev if kind == "challenge")
        ql = Counter()
        for t, p, kind, x in ev:
            if kind == "quest":
                ql[(t, p)] += x[1]
        st = {(r[0], r[1]): r for r in g.get("starts", [])}
        tl = g["timeline"]
        for i, r in enumerate(tl[:-1]):
            nxt = tl[i + 1]; a = nxt[1]
            if r[1] == a or (nxt[0], a) not in st:
                continue
            q = st[(nxt[0], a)][3]
            s, o = snap(r, a), snap(r, 1 - a)
            clk = lambda z: math.ceil((20 - z["lore"]) / z["blore"]) if z["blore"] else 99
            diff = min(clk(o), 9) - min(clk(s), 9)
            b = "far behind" if diff <= -2 else "behind" if diff == -1 else "even" if diff == 0 else "ahead" if diff == 1 else "far ahead"
            if chs[(nxt[0], a)]:
                kind = "fight"
            elif q and ql[(nxt[0], a)] * 2 >= q:
                kind = "race"
            else:
                continue
            res[(b, kind)][1] += 1; res[(b, kind)][0] += g["wseat"] == a
    for b in ("far behind", "behind", "even", "ahead", "far ahead"):
        P(f"| {b} | {pct(*res[(b,'race')])} ({res[(b,'race')][1]}) | {pct(*res[(b,'fight')])} ({res[(b,'fight')][1]}) |")

    P("\n## On-board lethal")
    # exact check from start-of-turn rows (legal quests after readying), when recorded
    P("\nExact on-board lethal (start of turn, after readying: lore + lore of every character that can legally quest >= 20):")
    for a in (0, 1):
        n = miss = lost = 0; exs = []
        for g in games:
            for t, p, lore, q, cast, hand in g.get("starts", []):
                if p == a and lore + q >= 20:
                    n += 1
                    if not (g["wseat"] == a and g["turns"] == t):
                        miss += 1; lost += g["wseat"] != a; exs.append((g["match"], g["g"], t))
        P(f"- {AI[a]}: {n} turns started with lethal on board; did not win that turn in {miss} ({pct(miss, n)}), "
          f"and went on to lose {lost} of those games")
        if want_ex and exs:
            P("  - examples (match, game, turn): " + ", ".join(map(str, exs[:15])))

    # ---------------- holding back: lore available at the start of the turn vs lore quested
    P("\n## Quest or hold back (start-of-turn quest lore available vs lore actually quested that turn)")
    P("Only exerted characters can be challenged, so a character left ready is safe; one that quests is exposed.\n")
    P("| AI | phase | turns | share of available lore quested | turns questing everything | turns questing nothing | challenges/turn |")
    P("|---|---|---|---|---|---|---|")
    for a in (0, 1):
        for ph, lo, hi in (("early (round 1-4)", 1, 4), ("mid (5-8)", 5, 8), ("late (9+)", 9, 99)):
            av = got = n = allq = none = chs = 0
            for g in games:
                ql = Counter(); cc = Counter()
                for t, p, kind, x in EV[id(g)]:
                    if p == a and kind == "quest":
                        ql[t] += x[1]
                    if p == a and kind == "challenge":
                        cc[t] += 1
                for t, p, lore, q, cast, hand in g.get("starts", []):
                    if p != a or q <= 0 or not (lo <= (t + 1) // 2 <= hi):
                        continue
                    n += 1; av += q; got += min(q, ql[t]); allq += ql[t] >= q; none += ql[t] == 0; chs += cc[t]
            if n:
                P(f"| {AI[a]} | {ph} | {n} | {pct(got, av)} | {pct(allq, n)} | {pct(none, n)} | {chs/n:.2f} |")

    # ---------------- lore pacing: first to X
    P("\n## Lore race: whoever reaches X lore first wins ...")
    for X in (5, 10, 15):
        c = Counter()
        for g in games:
            first = None
            for r in g["timeline"]:
                for q in (0, 1):
                    if first is None and snap(r, q)["lore"] >= X:
                        first = q
            if first is not None:
                c[(AI[first], g["wseat"] == first)] += 1
        P(f"- {X} lore: " + ", ".join(f"{ai} first {pct(c[(ai,True)], c[(ai,True)]+c[(ai,False)])} (n={c[(ai,True)]+c[(ai,False)]})" for ai in AI))
    c = Counter()
    for g in games:
        oa, ob = own_rows(g, 0), own_rows(g, 1)
        if len(oa) >= 4 and len(ob) >= 4:
            la, lb = snap(oa[3], 0), snap(ob[3], 1)
            bd = la["blore"] - lb["blore"]; ld = la["lore"] - lb["lore"]
            if bd and ld and (bd > 0) != (ld > 0):     # one side leads on lore, the other on board lore
                c[(bd > 0) == (g["wseat"] == 0)] += 1
    P(f"- After both sides' 4th turn, when one side leads in lore and the other in board lore, the board-lore side won "
      f"{pct(c[True], c[True]+c[False])} (n={c[True]+c[False]})")

    # ---------------- card economy
    P("\n## Card economy: cards in hand + characters, difference at end of both sides' 5th turn")
    for a in (0, 1):
        c = Counter()
        for g in games:
            oa, ob = own_rows(g, a), own_rows(g, 1 - a)
            if len(oa) >= 5 and len(ob) >= 5:
                sa, sb = snap(oa[4], a), snap(ob[4], 1 - a)
                diff = (sa["hand"] + sa["chars"]) - (sb["hand"] + sb["chars"])
                c[(max(-3, min(3, diff)), g["wseat"] == a)] += 1
        P(f"- {AI[a]}: " + ", ".join(f"{'+' if k>0 else ''}{k}: {pct(c[(k,True)], c[(k,True)]+c[(k,False)])} (n={c[(k,True)]+c[(k,False)]})" for k in range(-3, 4)))

    # ---------------- exchange rates
    P("\n## What each resource is worth, in lore (logistic fit on end-of-turn snapshots)")
    P("Win chance of the player who just ended a turn, from differences (me minus opponent). Coefficients divided by the lore coefficient.\n")
    feats = ["lore", "blore", "hand", "chars", "ink", "bcost"]
    for lo, hi in ((1, 4), (5, 8), (9, 30)):
        X, y = [], []
        for g in games:
            for r in g["timeline"]:
                a = r[1]
                k = (r[0] + 1) // 2
                if not (lo <= k <= hi):
                    continue
                s, o = snap(r, a), snap(r, 1 - a)
                X.append([s[f] - o[f] for f in feats] + [1.0 if a == g["fseat"] else 0.0])
                y.append(1.0 if g["wseat"] == a else 0.0)
        if len(X) < 200:
            continue
        X = np.array(X, float); y = np.array(y)
        Xb = np.hstack([X, np.ones((len(X), 1))])
        w = np.zeros(Xb.shape[1])
        for _ in range(300):                 # Newton steps, small ridge
            pz = 1 / (1 + np.exp(-Xb @ w))
            gr = Xb.T @ (y - pz) - 0.01 * w
            H = -(Xb.T * (pz * (1 - pz))) @ Xb - 0.01 * np.eye(len(w))
            w -= np.linalg.solve(H, gr)
        acc = ((1 / (1 + np.exp(-Xb @ w)) > 0.5) == (y > 0.5)).mean()
        base = w[0]
        P(f"- turns {lo}-{hi} (n={len(y)}, accuracy {100*acc:.1f}%): " + ", ".join(
            f"{f} {w[i]/base:.2f}" for i, f in enumerate(feats)) + f"; on-the-play seat {w[len(feats)]/base:.2f}")


if __name__ == "__main__":
    main()
