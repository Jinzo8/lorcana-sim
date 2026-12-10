import json, sys, math
def wr(path, bot, rust_jobs=None):
    rows = [json.loads(l) for l in open(path)]
    if rust_jobs:
        jobs = {j["id"]: j for j in map(json.loads, open(rust_jobs))}
        out = []
        for r in rows:
            j = jobs[r["id"]]; out.append({"bots": j["bots"], "winner": r["winner"], "block": j["meta"]["block"], "k": j["meta"]["k"], "first": j["first"]})
        rows = out
    w = n = 0; byf = {0: [0, 0], 1: [0, 0]}
    for r in rows:
        seat = r["bots"].index(bot); win = r["winner"] == seat
        w += win; n += 1; f = int(r["first"] == seat); byf[f][0] += win; byf[f][1] += 1
    p = w / n; se = 1.96 * math.sqrt(p * (1 - p) / n)
    print(f"{bot}: {w}/{n} = {p*100:.1f}% +- {se*100:.1f}  first {byf[1][0]}/{byf[1][1]}  second {byf[0][0]}/{byf[0][1]}")
if __name__ == "__main__":
    # score.py optimus-vs-mooo-v4.jsonl optimus | score.py zach-vs-mooo-v4.jsonl zach zach-jobs.jsonl
    wr(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
