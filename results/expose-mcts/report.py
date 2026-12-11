"""EXPOSE vs NOEXPOSE (MCTS-100) mirror games per deck and pooled (deck*.jsonl first test, big*.jsonl bigger test)."""
import glob, json, math, os
D = os.path.dirname(os.path.abspath(__file__))
W = N = 0
for i in range(8):
    rows = []
    for pre in ('deck', 'big'):
        f = os.path.join(D, f'{pre}{i}.jsonl')
        if os.path.exists(f): rows += [json.loads(l) for l in open(f)]
    if not rows: continue
    w = sum(r['winner'] == 'EXPOSE' for r in rows if r['winner']); n = sum(1 for r in rows if r['winner'])
    print(f"{rows[0]['decks'][0][:28]:28} EXPOSE {w}-{n-w}")
    W += w; N += n
p = W / N
print(f"all: EXPOSE {W}-{N-W} = {100*p:.1f}% ±{196*math.sqrt(p*(1-p)/N):.1f}")
