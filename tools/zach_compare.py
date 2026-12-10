"""Compare one bot's results across league runs played on the same deals (same --seed), paired game by game.

    python tools/zach_compare.py NEW.jsonl OLD.jsonl [OLD2.jsonl ...] [--bot zach] [--names new,old,old2]

For each opponent: games, the bot's win rate in each run, and the paired difference NEW - OLD with +-1.96 SE
(each deal's score difference, so deck and seat luck cancel). Only seeds present in every run count.
"""
import argparse
import json


def load(path):
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def score(r, bot):
    s = r["bots"].index(bot)
    return 0.5 if r["winner"] is None else float(r["winner"] == s)


def paired(d):
    n = len(d)
    m = sum(d) / max(1, n)
    var = sum((x - m) ** 2 for x in d) / max(1, n - 1)
    return m, 1.96 * (var / max(1, n)) ** 0.5


def wr_ci(xs):
    n = len(xs)
    m = sum(xs) / max(1, n)
    return m, 1.96 * (m * (1 - m) / max(1, n)) ** 0.5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--bot", default="zach")
    ap.add_argument("--names", default="")
    a = ap.parse_args()
    names = a.names.split(",") if a.names else [f"run{i}" for i in range(len(a.runs))]
    runs = [{r["seed"]: r for r in load(p) if a.bot in r["bots"]} for p in a.runs]
    seeds = sorted(set.intersection(*[set(r) for r in runs]))
    opps = sorted({o for s in seeds for o in runs[0][s]["bots"] if o != a.bot})
    hdr = ["Opponent", "Games"] + [f"{n}" for n in names] + [f"{names[0]} - {n} (paired)" for n in names[1:]]
    print("| " + " | ".join(hdr) + " |")
    print("|" + " --- |" * len(hdr))
    for opp in opps + [None]:
        ss = [s for s in seeds if opp is None or opp in runs[0][s]["bots"]]
        cells = [opp.upper() if opp else "**All**", str(len(ss))]
        sc = [[score(r[s], a.bot) for s in ss] for r in runs]
        for x in sc:
            m, ci = wr_ci(x)
            cells.append(f"{100 * m:.1f}% +- {100 * ci:.1f}")
        for x in sc[1:]:
            m, ci = paired([u - v for u, v in zip(sc[0], x)])
            cells.append(f"{100 * m:+.1f} +- {100 * ci:.1f}")
        print("| " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
