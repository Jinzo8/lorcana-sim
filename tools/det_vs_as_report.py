"""Summarise one or more det_vs_as.py runs: python tools/det_vs_as_report.py RUN.jsonl [RUN2.jsonl ...]
Game logs are read from logs/ next to each file."""
import collections, gzip, json, math, os, re, statistics as st, sys


def wilson(w, n, z=1.96):
    p = w / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def summarise(path):
    rows = [json.loads(l) for l in open(path)]
    logs = os.path.join(os.path.dirname(path), "logs")
    s = {"n": len(rows), "opt_wins": sum(x["winner"] == "optimus" for x in rows)}
    s["how"] = dict(collections.Counter(x["how"] for x in rows))
    s["parity_ok"] = all((x["turns"] % 2 == 1) == (x["winner"] == "optimus") for x in rows)
    for who in ("optimus", "megatron"):
        t = [x["turns"] for x in rows if x["winner"] == who]
        s[f"{who}_win_turns_mean"] = round(st.mean(t), 2) if t else None
    mull = {0: [], 1: []}; by_mull = collections.defaultdict(lambda: [0, 0])
    chal = [0, 0]; quests = [0, 0]; behind = [0, 0]
    for x in rows:
        ow = x["winner"] == "optimus"
        l8 = [0, 0]
        for l in gzip.open(os.path.join(logs, f"game{x['i']:03d}.log.gz"), "rt").read().splitlines():
            m = re.match(r"T(\d+) P(\d): (.*)", l); t, p, msg = int(m[1]), int(m[2]), m[3]
            mm = re.match(r"P(\d) mulligans (\d+)", msg)
            if mm:
                mull[int(mm[1])].append(int(mm[2]))
                if mm[1] == "0":
                    b = "1-2" if int(mm[2]) <= 2 else "3-4" if int(mm[2]) <= 4 else "5+"
                    by_mull[b][0] += ow; by_mull[b][1] += 1
            q = re.search(r"quests with .*now (\d+)\)", msg)
            if q:
                quests[p] += 1
                if t <= 8: l8[p] = int(q[1])
            if " challenges " in msg and not msg.startswith(" "): chal[p] += 1
        if l8[1] > l8[0]:
            behind[0] += ow; behind[1] += 1
    s["mull_avg"] = [round(st.mean(mull[0]), 2), round(st.mean(mull[1]), 2)]
    s["meg_mull_6plus"] = sum(v >= 6 for v in mull[1])
    s["opt_win_by_mull"] = {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_mull.items())}
    s["meg_ahead_after_t8"] = behind[1]; s["opt_comebacks"] = behind[0]
    s["challenges"] = chal; s["quests"] = quests
    return s


if __name__ == "__main__":
    out = [summarise(p) for p in sys.argv[1:]]
    for p, s in zip(sys.argv[1:], out):
        lo, hi = wilson(s["opt_wins"], s["n"])
        print(f"{p}: Optimus {s['opt_wins']}/{s['n']} = {100*s['opt_wins']/s['n']:.1f}% (95% {100*lo:.1f} to {100*hi:.1f})")
        print("  ", json.dumps(s))
    if len(out) == 2:
        a, b = out; p1, p2 = a["opt_wins"] / a["n"], b["opt_wins"] / b["n"]
        pp = (a["opt_wins"] + b["opt_wins"]) / (a["n"] + b["n"])
        z = (p2 - p1) / math.sqrt(pp * (1 - pp) * (1 / a["n"] + 1 / b["n"]))
        w, n = a["opt_wins"] + b["opt_wins"], a["n"] + b["n"]; lo, hi = wilson(w, n)
        print(f"difference {100*(p2-p1):+.1f} pts, z = {z:.2f}; pooled {w}/{n} = {100*w/n:.1f}% (95% {100*lo:.1f} to {100*hi:.1f})")
