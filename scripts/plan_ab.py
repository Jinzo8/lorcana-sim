#!/usr/bin/env python3
"""Plan-level search A/B on fixed deals (bot/plan.rs).

For every entrant X of the quick league (results/bo3-league/entries-quick3-allsearch.json) and every config, runs
`bo3_league --focus X` with only X changed, on the same seeds, so X plays the same deals against the same
opponents with and without the plan. Then the whole quick league (3 rounds) with every bot on the plan.

  python3 scripts/plan_ab.py [--rounds 6] [--seed 610000] [--threads 16] [--out results/bo3-league/plan]
"""
import argparse, json, os, subprocess, sys, collections

ap = argparse.ArgumentParser()
ap.add_argument("--rounds", type=int, default=6)
ap.add_argument("--seed", type=int, default=610000)
ap.add_argument("--threads", type=int, default=16)
ap.add_argument("--out", default="results/bo3-league/plan")
ap.add_argument("--configs", default="base,w15,w3m")
ap.add_argument("--league", type=int, default=1, help="also run the 3-round quick league with all bots on the plan")
ap.add_argument("--er", type=int, default=0, help="also A/B STARSCREEN on Emerald/Ruby (starscreen-er) in the quick field")
ap.add_argument("--only", default="", help="comma list of entrants to A/B (default all)")
a = ap.parse_args()

CONFIGS = {
    "base": "",
    "w15": "plan=race/stabilize/develop",
    "w3m": "plan=race/stabilize/develop,plan_w=3,plan_margin=0.01",
    "w15a": "plan=race/stabilize/develop/assemble",
    "w15c": "plan=race/stabilize/develop/combo",
    "w15ac": "plan=race/stabilize/develop/assemble/combo",
}
BIN = os.path.abspath(os.environ.get("PLAN_AB_BIN", "rust/target/release/bo3_league.exe"))
os.makedirs(a.out, exist_ok=True)
entries = json.load(open("results/bo3-league/entries-quick3-allsearch.json"))


def with_opts(bot, opts):
    if not opts:
        return bot
    return bot + ("," if ":" in bot else ":") + opts if "+search" in bot else bot + "+search:" + opts


def run(name, ents, extra):
    ef = f"{a.out}/entries-{name}.json"
    json.dump(ents, open(ef, "w"), indent=1)
    out = f"{a.out}/{name}.jsonl"
    if os.path.exists(out) and os.path.getsize(out) > 0 and os.path.exists(f"{a.out}/{name}.txt"):
        print("skip", name, flush=True)
        return out
    cmd = [BIN, "--entries", ef, "--seed", str(a.seed), "--threads", str(a.threads), "--out", out] + extra
    print(" ".join(cmd), flush=True)
    with open(f"{a.out}/{name}.txt", "w") as err:
        subprocess.run(cmd, stderr=err, check=True)
    return out


def games(path, who):
    w = n = 0
    for line in open(path):
        r = json.loads(line)
        if who not in r["players"]:
            continue
        n += 1
        w += r["winner"] == who
    return w, n


def matches(path, who):
    per = collections.defaultdict(lambda: [0, 0])
    for line in open(path):
        r = json.loads(line)
        if who not in r["players"]:
            continue
        k = r["match"]
        if r["winner"] == who:
            per[k][0] += 1
        elif r["winner"]:
            per[k][1] += 1
    return sum(1 for x in per.values() if x[0] > x[1]), len(per)


cfgs = a.configs.split(",")
rows = []
fields = [(e["name"], entries, "") for e in entries if not a.only or e["name"] in a.only.split(",")]
if a.er:
    er = [dict(x) for x in entries]
    for x in er:
        if x["name"] == "STARSCREEN":
            x["bot"], x["deck"] = "starscreen-er", "emerald-ruby-worlds"
    fields.append(("STARSCREEN", er, "ER-"))
for X, field, tag in fields:
    res = {}
    for c in cfgs:
        ents = [dict(x) for x in field]
        for x in ents:
            if x["name"] == X:
                x["bot"] = with_opts(x["bot"], CONFIGS[c])
        p = run(f"{tag}{X}-{c}", ents, ["--focus", X, "--rounds", str(a.rounds)])
        res[c] = (games(p, X), matches(p, X))
    rows.append((tag + X, res))
    line = X + "  " + "  ".join(f"{c}: games {g[0]}/{g[1]} matches {m[0]}/{m[1]}" for c, (g, m) in res.items())
    print(line, flush=True)

with open(f"{a.out}/summary-{'-'.join(cfgs)}{'-er' if a.er else ''}.md", "w") as f:
    f.write(f"# Plan-level search A/B, configs {cfgs} (fixed deals, --rounds {a.rounds}, seed {a.seed})\n\n")
    f.write("| bot | " + " | ".join(f"{c} games | {c} matches" for c in cfgs) + " |\n")
    f.write("|---|" + "---|---|" * len(cfgs) + "\n")
    tot = {c: [0, 0, 0, 0] for c in cfgs}
    for X, res in rows:
        cells = []
        for c in cfgs:
            (gw, gn), (mw, mn) = res[c]
            tot[c][0] += gw; tot[c][1] += gn; tot[c][2] += mw; tot[c][3] += mn
            cells += [f"{gw}/{gn} ({100*gw/max(gn,1):.0f}%)", f"{mw}/{mn}"]
        f.write(f"| {X} | " + " | ".join(cells) + " |\n")
    f.write("| **all** | " + " | ".join(f"{t[0]}/{t[1]} ({100*t[0]/max(t[1],1):.1f}%) | {t[2]}/{t[3]}" for t in tot.values()) + " |\n")
print(open(f"{a.out}/summary-{'-'.join(cfgs)}{'-er' if a.er else ''}.md").read(), flush=True)

if a.league:
    for c in cfgs:
        if c == "base":
            continue
        ents = [dict(x, bot=with_opts(x["bot"], CONFIGS[c])) for x in entries]
        run(f"league-{c}", ents, ["--rounds", "3"])
        print(open(f"{a.out}/league-{c}.txt").read()[-1500:], flush=True)
    run("league-base", entries, ["--rounds", "3"])
    print(open(f"{a.out}/league-base.txt").read()[-1500:], flush=True)
