import sys, json, multiprocessing as mp, re
sys.path.insert(0, ".")
from collections import Counter
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
KW = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
OPP = ["porfiry", "amber-steel-worlds", "lilo-stitch-songs", "porfiry-v1"]
def one(i):
    g = Game([DECKS["circle-of-life-worlds"], DECKS[OPP[i % 4]]], [LookaheadPolicy(i*7+1, **KW), LookaheadPolicy(i*7+2)], seed=5000+i, first=(i//4) % 2, log=True)
    g.play_game()
    return g.winner, g.log_lines
if __name__ == "__main__":
    with mp.Pool() as p: res = p.map(one, range(int(sys.argv[2]) if len(sys.argv) > 2 else 40))
    c = Counter()
    for w, lines in res:
        c["win"] += w == 0
        for l in lines:
            if not l.split(":")[0].endswith("P0"): continue
            m = re.search(r"(plays|sings|shifts) (.+?)( for| with| onto|$)", l)
            if m: c[m.group(1)+" "+m.group(2)] += 1
            if "from discard for free" in l: c["reanimate: " + l.split("plays ")[-1]] += 1
    for k, v in sorted(c.items(), key=lambda x: -x[1]): print(v, k)
    open("/tmp/circle_logs.txt", "w").write("\n\n".join("\n".join(l) for _, l in res))
