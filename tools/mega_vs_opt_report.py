"""Summarize a tools/mega_vs_opt.py run.  python tools/mega_vs_opt_report.py results/mega-vs-opt-3000"""
import glob, json, math, os, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.cards import CARDS, ALIASES


def nm(cid):
    return CARDS[ALIASES.get(cid, cid)].full_name


def ci(k, n):
    """Win rate with a 95% Wilson interval, as text."""
    if not n:
        return "n/a"
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{100*p:.1f}% ({100*(c-h):.1f} to {100*(c+h):.1f}, n={n})"


def main(d):
    rs = [json.loads(l) for f in sorted(glob.glob(os.path.join(d, "games.chain*.jsonl"))) for l in open(f) if l.strip()]
    n = len(rs)
    out = []
    P = out.append
    dec = [r for r in rs if r["winner"]]
    mw = sum(r["winner"] == "megatron" for r in rs)
    P(f"Games: {n}  (draws {n-len(dec)}, deck-outs {sum(r['how']=='deck-out' for r in rs)})")
    P(f"Megatron overall: {ci(mw, n)}")
    P("")
    P("By deck:")
    for deck in sorted({r['deck']['megatron'] for r in rs}):
        s = [r for r in rs if r["deck"]["megatron"] == deck]
        P(f"  Megatron on {deck}: {ci(sum(r['winner']=='megatron' for r in s), len(s))}")
    P("")
    P("First player (on the play):")
    P(f"  first player wins: {ci(sum(r['winner']==r['first'] for r in rs), n)}")
    for who in ("megatron", "optimus"):
        s = [r for r in rs if r["first"] == who]
        P(f"  {who} on the play: {who} wins {ci(sum(r['winner']==who for r in s), len(s))}")
    for deck in sorted({r['deck']['megatron'] for r in rs}):
        for who in ("megatron", "optimus"):
            s = [r for r in rs if r["deck"]["megatron"] == deck and r["first"] == who]
            P(f"  Megatron on {deck}, {who} first: Megatron wins {ci(sum(r['winner']=='megatron' for r in s), len(s))}")
    ds = sorted({x for r in rs for x in r["deck"].values()})
    for deck in ds:
        s = [r for r in rs for who, dk in r["deck"].items() if dk == deck and r["first"] == who]
        s2 = [r for r in rs for who, dk in r["deck"].items() if dk == deck and r["first"] != who]
        w1 = sum(r["deck"][r["winner"]] == deck for r in s if r["winner"])
        w2 = sum(r["deck"][r["winner"]] == deck for r in s2 if r["winner"])
        P(f"  {deck} (either AI): on the play {ci(w1, len(s))}, on the draw {ci(w2, len(s2))}")
    # streaks under loser-goes-first
    P("")
    first_counts = Counter(r["first"] for r in rs)
    P(f"Times on the play: {dict(first_counts)}")
    P("")
    P("Game length (total turns): " + ", ".join(
        f"{who} wins mean {sum(r['turns'] for r in rs if r['winner']==who)/max(1,sum(r['winner']==who for r in rs)):.1f}"
        for who in ("megatron", "optimus")))
    P("Mulligans (cards bottomed, mean / share of games bottoming 5+):")
    for who in ("megatron", "optimus"):
        for deck in ds:
            s = [r["mulligan"][who] for r in rs if r["deck"][who] == deck]
            if s:
                P(f"  {who} on {deck}: {sum(s)/len(s):.2f} / {100*sum(x>=5 for x in s)/len(s):.1f}%")
    P("Win rate by cards bottomed (both AIs, both decks):")
    by = defaultdict(lambda: [0, 0])
    for r in rs:
        for who in ("megatron", "optimus"):
            k = min(r["mulligan"][who], 5)
            by[k][0] += r["winner"] == who
            by[k][1] += 1
    for k in sorted(by):
        P(f"  {k if k < 5 else '5+'} bottomed: {ci(*by[k])}")
    P("Turns 1-6 with no card inked, mean per game: " + ", ".join(
        f"{who} {sum(r['missed_ink'][who] for r in rs)/n:.2f}" for who in ("megatron", "optimus")))
    # card stats per AI/deck: win rate when played at least once
    P("")
    P("Cards played at least once: win rate (n>=150), per AI and deck, top/bottom 4:")
    for who in ("megatron", "optimus"):
        for deck in ds:
            cnt = defaultdict(lambda: [0, 0])
            s = [r for r in rs if r["deck"][who] == deck]
            for r in s:
                for cid in {c for _, c in r["plays"][who]}:
                    cnt[cid][0] += r["winner"] == who
                    cnt[cid][1] += 1
            rows = sorted(((w / t, t, cid) for cid, (w, t) in cnt.items() if t >= 150), reverse=True)
            if rows:
                P(f"  {who} on {deck} (base {100*sum(r['winner']==who for r in s)/len(s):.1f}%):")
                for row in rows[:4] + [None] + rows[-4:]:
                    P("     ..." if row is None else f"    {100*row[0]:5.1f}%  n={row[1]:4d}  {nm(row[2])}")
    # stability: by chain and by halves
    P("")
    P("Megatron by chain: " + ", ".join(
        f"c{c} {100*sum(r['winner']=='megatron' for r in rs if r['chain']==c)/max(1,sum(r['chain']==c for r in rs)):.1f}%"
        for c in sorted({r['chain'] for r in rs})))
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
