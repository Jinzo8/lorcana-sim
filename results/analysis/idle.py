import sys, json, multiprocessing as mp, collections
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from lorcana.engine import Game
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
KA = json.loads(sys.argv[2]); KB = json.loads(sys.argv[3])
def one(i):
    g = Game([DECKS['porfiry'], DECKS['circle-of-life-worlds']], [LookaheadPolicy(i*7+1, **KA), LookaheadPolicy(i*7+2, **KB)], seed=50000+i, first=i % 2, log=True)
    # instrument: record hand/ink at each turn end
    w = g.play_game()
    turns = collections.defaultdict(list)
    for l in g.log_lines:
        t = int(l.split(' ')[0][1:]); who = int(l.split(' ')[1][1])
        turns[(t, who)].append(l.split(': ',1)[1])
    idle = [0, 0]; inkstop = [0, 0]
    for t in range(1, g.turn + 1):
        who = (g.first + t - 1) % 2
        acts = turns.get((t, who), [])
        if not any(a.startswith(('plays','sings','quests','shifts','boosts')) or 'challenges' in a or 'LOOSE' in a for a in acts):
            idle[who] += 1
    return dict(w=w, idle=idle, turns=g.turn, ink=[len(p.inkwell) for p in g.players], hand=[len(p.hand) for p in g.players])
if __name__ == '__main__':
    with mp.Pool(4) as p:
        R = p.map(one, range(int(sys.argv[1])), chunksize=2)
    n = len(R)
    print('porfiry win', sum(r['w'] == 0 for r in R) / n)
    print('idle turns per game P/EA', sum(r['idle'][0] for r in R) / n, sum(r['idle'][1] for r in R) / n)
    print('final ink P/EA', sum(r['ink'][0] for r in R) / n, sum(r['ink'][1] for r in R) / n, 'final hand', sum(r['hand'][0] for r in R) / n, sum(r['hand'][1] for r in R) / n)
    L = [r for r in R if r['w'] == 1]; W = [r for r in R if r['w'] == 0]
    print('EA idle in EA losses', sum(r['idle'][1] for r in W) / max(1, len(W)), 'P idle in P losses', sum(r['idle'][0] for r in L) / max(1, len(L)))
