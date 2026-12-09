"""Megatron vs Optimus on one deck pair with full logs and tools/rules_audit.py invariant checks on every action.
python tools/mvo_audit_sim.py amber-steel-worlds circle-of-life-worlds 16 results/x/as-col
Blocks of 4 games share a seed (each AI plays each deck, both play orders). Writes <out>.jsonl and <out>-logs.txt."""
import sys, os, json, time, traceback, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools"))
import rules_audit as RA
from lorcana.engine import Game
from lorcana.decks import DECKS
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
import multiprocessing as mp

def one(args):
    i, da, db, seed = args
    meg_seat, first = i % 2, (i // 2) % 2
    pols = [MCTSPolicy(seed*13+1), LookaheadPolicy(seed*13+2)]
    if meg_seat: pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=first, log=True)
    g._audit = True
    RA.ISSUES.clear(); RA.EX.clear()
    t0 = time.time(); err = None; w = None
    try: w = g.play_game()
    except Exception: err = traceback.format_exc()
    ais = ["Megatron","Optimus"] if meg_seat == 0 else ["Optimus","Megatron"]
    return dict(i=i, decks=[da,db], ais=ais, first=first, winner=w, turns=g.turn, lore=[p.lore for p in g.players],
                secs=round(time.time()-t0,1), issues=dict(RA.ISSUES), ex={k:[repr(x) for x in v] for k,v in RA.EX.items()}, err=err), g.log_lines

if __name__ == "__main__":
    da, db, n, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    jobs = [(i, da, db, 777000 + i//4) for i in range(n)]
    with mp.Pool(4) as p, open(out+".jsonl","w") as f, open(out+"-logs.txt","w") as lf:
        for r, log in p.imap(one, jobs):
            f.write(json.dumps(r)+"\n"); f.flush()
            lf.write(f"===== game {r['i']} {r['decks'][0]} ({r['ais'][0]}) vs {r['decks'][1]} ({r['ais'][1]}) first P{r['first']} winner P{r['winner']} lore {r['lore']} turns {r['turns']}\n"+"\n".join(log)+"\n\n")
            print(r['i'], r['ais'], r['winner'], r['lore'], r['turns'], r['secs'], r['issues'], bool(r['err']), flush=True)
