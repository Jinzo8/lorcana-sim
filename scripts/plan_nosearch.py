#!/usr/bin/env python3
"""Goal planning (bot/plan.rs) for the bots without search: seed-paired A/B with rust/target/release/games.

Every deal (deck pair, seat, seed) is played three ways, the opponent always the plain bot of its deck:
  plain  the deck's own bot as it plays by default (turn planner on)
  plan   the same bot picking a goal each turn by rollouts, moves = its instincts + the goal's nudge, no move search
         ("<bot>+search:sims=0,plan=race/stabilize/develop/assemble/combo")
  argmax the same bot through the search layer with no plan and no rollouts ("<bot>+search:sims=0"): the control
         that shows what the plan arm changes apart from the goals (no turn planner, top move instead of sampling)
  tpplan the turn planner kept (bot/turnplan.rs proposes the move, +1 nat) and the goal's nudge on top
         ("<bot>+turnplan+search:sims=0,plan=...")
  tpctrl its control without goals ("<bot>+turnplan+search:sims=0")
The goal's effect is plan vs argmax, and tpplan vs tpctrl (same layers, only the goals differ).

  python3 scripts/plan_nosearch.py [--deals 5000] [--seed 800000] [--threads 4] [--chunk 250]
Resumable: finished chunks in results/plan-nosearch/ are kept.
"""
import argparse, json, os, subprocess, math, collections

ap = argparse.ArgumentParser()
ap.add_argument("--deals", type=int, default=5000)
ap.add_argument("--seed", type=int, default=800000)
ap.add_argument("--threads", type=int, default=4)
ap.add_argument("--chunk", type=int, default=250)
ap.add_argument("--out", default="results/plan-nosearch")
ap.add_argument("--goals", default="race/stabilize/develop/assemble/combo")
ap.add_argument("--arms", default="plain,argmax,tpctrl,plan,tpplan")
a = ap.parse_args()

DECKS = [  # the quick league's decks, each with its owner's bot without search
    ("detectives-worlds", "mooo"), ("emerald-amethyst-red", "kriston"), ("amethyst-ruby", "mooo"),
    ("amethyst-steel-ccq", "mooo"), ("princess-aggro-worlds", "cody"), ("amber-steel-worlds", "matt"),
]
ARMS = {"plain": lambda b: b, "plan": lambda b: f"{b}+search:sims=0,plan={a.goals}", "argmax": lambda b: f"{b}+search:sims=0",
        "tpplan": lambda b: f"{b}+turnplan+search:sims=0,plan={a.goals}", "tpctrl": lambda b: f"{b}+turnplan+search:sims=0"}
NAMES = ["plain", "argmax", "plan", "tpctrl", "tpplan"]
BASE = {"plan": "argmax", "tpplan": "tpctrl", "argmax": "plain", "tpctrl": "plain"}
pairs = [(i, j) for i in range(6) for j in range(6) if i != j]
os.makedirs(a.out, exist_ok=True)


def deal(k):
    i, j = pairs[k % len(pairs)]
    return i, j, a.seed + k


for arm in a.arms.split(","):
    for c0 in range(0, a.deals, a.chunk):
        path = f"{a.out}/{arm}-{c0:05d}.jsonl"
        if os.path.exists(path) and sum(1 for _ in open(path)) == min(a.chunk, a.deals - c0):
            continue
        jobs = []
        for k in range(c0, min(c0 + a.chunk, a.deals)):
            i, j, s = deal(k)
            jobs.append(json.dumps({"id": k, "bots": [ARMS[arm](DECKS[i][1]), DECKS[j][1]], "pol_seeds": [s * 7 + 1, s * 7 + 2],
                                    "decks": [DECKS[i][0], DECKS[j][0]], "seed": s, "first": k // len(pairs) % 2}))
        r = subprocess.run([os.path.abspath("rust/target/release/games" + (".exe" if os.name == "nt" else "")), "--threads", str(a.threads)], input="\n".join(jobs) + "\n",
                           capture_output=True, text=True, check=True)
        open(path + ".tmp", "w").write(r.stdout)
        os.replace(path + ".tmp", path)
        print(arm, c0, flush=True)

res = collections.defaultdict(dict)
for f in os.listdir(a.out):
    if f.endswith(".jsonl"):
        arm = f.split("-")[0]
        for line in open(f"{a.out}/{f}"):
            r = json.loads(line)
            res[arm][r["id"]] = r.get("winner")

out = [f"# Goal planning without search: seed-paired A/B ({a.deals} deals, seed {a.seed})\n",
       "Win rate of the deck's own bot in seat 0 against the plain bot of the other deck, same deals in every arm.\n",
       "| arm | games | win % | vs its control (paired) |", "|---|---|---|---|"]
for arm in NAMES:
    if arm not in res:
        continue
    ks = sorted(res[arm])
    w = sum(res[arm][k] == 0 for k in ks)
    line = f"| {arm} | {len(ks)} | {100*w/len(ks):.1f} |"
    c = BASE.get(arm)
    if c in res:
        common = [k for k in ks if k in res[c]]
        d = [(res[arm][k] == 0) - (res[c][k] == 0) for k in common]
        m = sum(d) / len(d)
        se = math.sqrt(sum((x - m) ** 2 for x in d) / max(len(d) - 1, 1) / len(d))
        line += f" vs {c}: {100*m:+.1f} ± {196*se:.1f} (95%), n={len(d)} |"
    else:
        line += " |"
    out.append(line)
out += ["", "Per deck (seat 0), win %:", "", "| deck | bot | " + " | ".join(x for x in NAMES if x in res) + " |",
        "|---|---|" + "---|" * len([x for x in NAMES if x in res])]
for di, (dk, bot) in enumerate(DECKS):
    cells = []
    for arm in NAMES:
        if arm not in res:
            continue
        ks = [k for k in res[arm] if pairs[k % len(pairs)][0] == di]
        cells.append(f"{100*sum(res[arm][k] == 0 for k in ks)/max(len(ks),1):.1f} ({len(ks)})")
    out.append(f"| {dk} | {bot} | " + " | ".join(cells) + " |")
open(f"{a.out}/summary.md", "w").write("\n".join(out) + "\n")
print("\n".join(out))
