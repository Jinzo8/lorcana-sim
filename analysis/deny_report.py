"""Summarise sim_deny.py runs. python analysis/deny_report.py results/megatron-deny/deny-200.jsonl [...]"""
import json, math, sys

def rep(path):
    R = [json.loads(l) for l in open(path)]
    n = len(R); w = sum(r["winner"] == 0 for r in R); d = sum(r["winner"] is None for r in R)
    p = w / n; ci = 196 * math.sqrt(p * (1 - p) / n)
    avg = lambda f: sum(f(r) for r in R) / n
    def at(r, t, s):  # lore of seat s at the end of game turn t (or final)
        lb = r["lore_by_turn"]
        return lb[t - 1][s] if len(lb) >= t else r["lore"][s]
    wins = [r for r in R if r["winner"] == 0]; losses = [r for r in R if r["winner"] == 1]
    print(f"== {path}: {n} games")
    print(f"Megatron (Detectives) win rate {100*p:.1f}% ± {ci:.1f}  [{w}-{n-w-d}, draws {d}]")
    print(f"avg game length {avg(lambda r: r['turns']):.1f} turns (both players)")
    print(f"final lore: Megatron {avg(lambda r: r['lore'][0]):.1f}, Optimus {avg(lambda r: r['lore'][1]):.1f}")
    print(f"Optimus final lore in Megatron wins {sum(r['lore'][1] for r in wins)/max(1,len(wins)):.1f}; Megatron lore in losses {sum(r['lore'][0] for r in losses)/max(1,len(losses)):.1f}")
    for t in (6, 8, 10, 12):
        print(f"  lore after turn {t}: Megatron {avg(lambda r: at(r,t,0)):.1f}, Optimus {avg(lambda r: at(r,t,1)):.1f}")
    for s, nm in ((0, "Megatron"), (1, "Optimus")):
        ch = avg(lambda r: r["acts"][s].get("challenge", 0)); q = avg(lambda r: r["acts"][s].get("quest", 0))
        print(f"{nm}: challenges/game {ch:.1f}, quests/game {q:.1f}, challenge share {100*ch/(ch+q):.0f}%")
    print(f"characters banished/game: Optimus's {avg(lambda r: r['banished'][1]):.1f}, Megatron's {avg(lambda r: r['banished'][0]):.1f}")
    print(f"Optimus held to <=15 lore: {100*sum(r['lore'][1] <= 15 for r in R)/n:.0f}% of games; Optimus won by turn 12 (its 6th turn): {100*sum(r['winner']==1 and r['turns']<=12 for r in R)/n:.0f}%")

for f in sys.argv[1:]:
    rep(f)
