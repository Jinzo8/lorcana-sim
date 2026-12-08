"""Reports for handodds.sim output.

python -m handodds.report matrix results/handodds/pilot-matrix-greedy.jsonl
python -m handodds.report hands  results/handodds/pilot-porfiry-vs-amber-steel.jsonl
"""
import json, math, sys
from collections import defaultdict
from lorcana.cards import CARDS


def ci(w, n):
    return 196 * math.sqrt(max(w * (n - w), 1) / n ** 3) if n else 0


def matrix(path):
    rows = [json.loads(l) for l in open(path)]
    # keep-7 files from mulligan.gen_openers have "decks"/"winner" too, so both work here
    t = defaultdict(lambda: [0, 0])            # (a, b) -> [a wins, games]
    tf = defaultdict(lambda: [[0, 0], [0, 0]])  # a -> [[wins, n] on the play, on the draw]
    for r in rows:
        if r["winner"] is None:
            continue
        a, b = r["decks"]
        for p, (x, y) in enumerate(((a, b), (b, a))):
            if x == y:
                continue
            won = r["winner"] == p
            t[x, y][0] += won; t[x, y][1] += 1
            fs = tf[x][0 if r["first"] == p else 1]
            fs[0] += won; fs[1] += 1
    names = sorted({k[0] for k in t}, key=lambda d: -sum(t[d, o][0] for o in {k[1] for k in t} if o != d)
                   / max(1, sum(t[d, o][1] for o in {k[1] for k in t} if o != d)))
    short = {n: n.replace("-worlds", "")[:12] for n in names}
    print(f"{len(rows)} games. Row deck's win rate vs column deck (%)\n")
    print(f"{'':14s}" + "".join(f"{short[n]:>13s}" for n in names) + f"{'overall':>10s}{'on play':>9s}{'on draw':>9s}")
    for a in names:
        line = f"{short[a]:14s}"
        W = N = 0
        for b in names:
            w, n = t[a, b]
            if a == b or not n:
                line += f"{'-':>13s}"
                continue
            W += w; N += n
            line += f"{100*w/n:8.1f}±{ci(w, n):<4.0f}"
        (pw, pn), (dw, dn) = tf[a]
        line += f"{100*W/max(N,1):10.1f}{100*pw/max(pn,1):9.1f}{100*dw/max(dn,1):9.1f}"
        print(line)


def name(c):
    d = CARDS[c]
    return f"{d.name}{' - ' + d.version if d.version else ''} ({d.cost}{'' if d.inkable else ',x'})"


def hand_feats(hand):
    D = [CARDS[c] for c in hand]
    return {"cards": len(D), "inkable": sum(d.inkable for d in D),
            "cost<=2": sum(d.cost <= 2 for d in D), "cost3": sum(d.cost == 3 for d in D),
            "cost5+": sum(d.cost >= 5 for d in D),
            "avg cost": sum(d.cost for d in D) / len(D)}


def corr(x, y):
    n = len(x); mx = sum(x) / n; my = sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sx = math.sqrt(sum((a - mx) ** 2 for a in x)); sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return sxy / (sx * sy) if sx and sy else 0.0


def hands(path):
    meta = json.load(open(path.replace(".jsonl", "-hands.json")))
    H = {h["hand_id"]: h for h in meta["hands"]}
    rows = [json.loads(l) for l in open(path)]
    st = defaultdict(lambda: [[0, 0], [0, 0]])   # hand -> [[w, n] play, [w, n] draw]
    for r in rows:
        if r["winner"] is None:
            continue
        s = st[r["hand_id"]][0 if r["first"] == 0 else 1]
        s[0] += r["winner"] == 0; s[1] += 1
    ids = sorted(st)
    p = {h: (st[h][0][0] + st[h][1][0]) / (st[h][0][1] + st[h][1][1]) for h in ids}
    n = {h: st[h][0][1] + st[h][1][1] for h in ids}
    m = sum(p.values()) / len(p)
    var_obs = sum((p[h] - m) ** 2 for h in ids) / (len(ids) - 1)
    noise = sum(p[h] * (1 - p[h]) / n[h] for h in ids) / len(ids)
    var_true = max(0.0, var_obs - noise)
    # empirical-Bayes shrink toward the mean
    shr = {h: m + (p[h] - m) * (var_true / (var_true + p[h] * (1 - p[h]) / n[h])) for h in ids}
    play = sum(st[h][0][0] for h in ids) / sum(st[h][0][1] for h in ids)
    draw = sum(st[h][1][0] for h in ids) / sum(st[h][1][1] for h in ids)
    print(f"{meta['deck']} vs {meta['opp']} ({meta['ai']} AI): {len(ids)} kept hands x ~{sum(n.values())//len(ids)} replays")
    print(f"average win rate {100*m:.1f}% (on the play {100*play:.1f}%, on the draw {100*draw:.1f}%)")
    print(f"spread of per-hand win rates: observed sd {100*math.sqrt(var_obs):.1f} pts, of which replay noise "
          f"{100*math.sqrt(noise):.1f}; true hand-to-hand sd ~{100*math.sqrt(var_true):.1f} pts")
    tot = m * (1 - m)
    print(f"share of game-outcome variance explained by which hand was kept: {100*var_true/tot:.1f}% "
          f"(play/draw alone: {100*((play-draw)/2)**2/tot:.1f}%)")
    q = sorted(shr.values())
    print(f"hand quality range (shrunk): worst {100*q[0]:.0f}%, 10th pct {100*q[len(q)//10]:.0f}%, "
          f"median {100*q[len(q)//2]:.0f}%, 90th pct {100*q[-1-len(q)//10]:.0f}%, best {100*q[-1]:.0f}%")
    feats = {h: hand_feats(H[h]["kept"]) for h in ids}
    print("\ncorrelation of hand features with the hand's win rate (r; |r|>0.25 is notable at 60 hands):")
    for f in feats[ids[0]]:
        print(f"  {f:10s} r = {corr([feats[h][f] for h in ids], [p[h] for h in ids]):+.2f}")
    # by inkable count
    by = defaultdict(list)
    for h in ids:
        by[feats[h]["inkable"]].append(p[h])
    print("  win rate by inkables in the kept hand: " + ", ".join(
        f"{k}: {100*sum(v)/len(v):.0f}% (n={len(v)})" for k, v in sorted(by.items())))
    # per card: average hand win rate with the card vs without
    cards = {c for h in ids for c in H[h]["kept"]}
    eff = []
    for c in cards:
        a = [p[h] for h in ids if c in H[h]["kept"]]; b = [p[h] for h in ids if c not in H[h]["kept"]]
        if len(a) >= 5 and len(b) >= 5:
            eff.append((sum(a) / len(a) - sum(b) / len(b), c, len(a)))
    eff.sort(reverse=True)
    print("\ncards most linked with winning / losing hands (avg hand win rate with minus without):")
    for e in eff[:5] + [None] + eff[-5:]:
        if e is None:
            print("  ..."); continue
        d, c, k = e
        print(f"  {100*d:+5.1f} pts  {name(c)}  (in {k} hands)")
    order = sorted(ids, key=lambda h: shr[h])
    for title, sel in (("best", order[::-1][:3]), ("worst", order[:3])):
        print(f"\n{title} kept hands:")
        for h in sel:
            (pw, pn), (dw, dn) = st[h]
            print(f"  {100*p[h]:.0f}% (play {100*pw/pn:.0f}%, draw {100*dw/dn:.0f}%): " +
                  "; ".join(name(c) for c in sorted(H[h]["kept"], key=lambda c: CARDS[c].cost)))


if __name__ == "__main__":
    {"matrix": matrix, "hands": hands}[sys.argv[1]](sys.argv[2])
