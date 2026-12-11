"""EXPOSE vs NOEXPOSE (MCTS-100) mirror games per deck and pooled."""
import glob, json, math, os
D = os.path.dirname(os.path.abspath(__file__))
W = N = 0
for i in range(8):
    f = os.path.join(D, f'deck{i}.jsonl')
    if not os.path.exists(f): continue
    rows = [json.loads(l) for l in open(f)]
    w = sum(r['winner'] == 'EXPOSE' for r in rows if r['winner']); n = sum(1 for r in rows if r['winner'])
    print(f"{rows[0]['decks'][0][:28]:28} EXPOSE {w}-{n-w}")
    W += w; N += n
p = W / N
print(f"all: EXPOSE {W}-{N-W} = {100*p:.1f}% ±{196*math.sqrt(p*(1-p)/N):.1f}")
