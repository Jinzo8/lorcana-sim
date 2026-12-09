"""How the human move model misses: on held-out Set 14 positions, sort each position into top-1, "the model's move is one
the human made later the same turn", "the human's move is in the model's top 3", or a real miss (by kind), with examples.

python tools/human_miss_report.py      # needs data/human-all (tools/human_games.py over every replay)
"""
import json,sys,collections,random
sys.path.insert(0,'tools'); sys.path.insert(0,'.')
import numpy as np
from ai_agreement import human_key, sim_key, usable, group
from human_policy import held_out
from human_policy2 import featurize
from lorcana.humannet import load_human
from lorcana.encode import KINDS
from lorcana.cards import CARDS
net=load_human('lorcana/data/human_policy3.json')
games={}
for l in open('data/human-all/games.jsonl'):
    g=json.loads(l); games[g['game_id']]=g
dec=collections.defaultdict(list)
for l in open('data/human-all/decisions.jsonl'):
    d=json.loads(l)
    if held_out(d['game_id']) and str(games[d['game_id']].get('queue') or '').startswith('S14'):
        dec[d['game_id']].append(d)
name=lambda c: (CARDS[c].name+(' - '+CARDS[c].version if CARDS[c].version else '')) if c in CARDS else str(c)
def key_of(row):
    k,c,t,_=row; kind=group(KINDS[k])
    if kind=='end': return ('end',None,None)
    return (kind,c,t if kind in('challenge','move') else None)
def show(k):
    if k[0]=='end': return 'end turn'
    return f"{k[0]} {name(k[1])}"+(f" -> {name(k[2])}" if k[2] else '')
out=collections.Counter(); ex=collections.defaultdict(list); n=0
for gid,ds in dec.items():
    ds.sort(key=lambda d:d['i'])
    for j,d in enumerate(ds):
        if d['action']['kind']=='ink' or not usable(d): continue
        r=featurize(d)
        if r is None: continue
        _,_,(dense,rows),t,turn=r
        z=net._logits_all([(dense,rows,t)])[0]
        order=list(np.argsort(-z)); n+=1
        hk=key_of(rows[t]); top=key_of(rows[order[0]])
        later=[human_key(x['action']) for x in ds[j+1:] if x.get('turn')==d.get('turn') and x['seat']==d['seat'] and human_key(x['action'])]
        top3=[key_of(rows[o]) for o in order[:3]]
        if top==hk: cat='top-1'
        elif top in later: cat='same move later this turn'
        elif hk in top3: cat='human move in model top-3'
        elif top[0]==hk[0]: cat='miss: same kind, different card/target'
        else: cat=f'miss: model {top[0]} vs human {hk[0]}'
        out[cat]+=1
        if cat.startswith('miss') : ex[cat].append((d.get('turn'),show(hk),show(top)))
print(n)
for k,v in out.most_common(): print(f"{v:5d} {100*v/n:5.1f}%  {k}")
random.seed(3)
for k in ex:
    print('\n##',k)
    for e in random.sample(ex[k],min(4,len(ex[k]))): print('  turn',e[0],'| human:',e[1],'| model:',e[2])
