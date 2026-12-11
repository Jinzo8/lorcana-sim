"""Idle characters: of the characters ready at the start of a turn, how many did the human and the bot leave unused?
python results/spectate-2026-12-11b/idle.py turns.jsonl decisions.jsonl games.jsonl"""
import json,sys,collections,os
ROOT=os.getcwd(); sys.path[:0]=[os.path.join(ROOT,'tools'),ROOT]
from human_games import canon
C={}
for f in ('core_cards.json','legacy_cards.json'):
    for c in json.load(open(os.path.join(ROOT,'lorcana','data',f),encoding='utf-8'))['cards']:
        for i in [c['id']]+(c.get('alt') or []): C[i]=c
G={json.loads(l)['game_id']:json.loads(l) for l in open(sys.argv[3])}
T=[json.loads(l) for l in open(sys.argv[1])]
DD=collections.defaultdict(list)
for l in open(sys.argv[2]):
    d=json.loads(l); DD[(d['game_id'],d['turn'],d['seat'])].append(d)
full=[t for t in T if 'bot' in t and t['complete'] and any(k=='end' for k,_ in t['bot'])]
tot=collections.Counter(); rows=[]
for t in full:
    ds=DD[(t['gid'],t['turn'],t['seat'])]; s=ds[0]['state']; me=s['players'][t['seat']]; op=s['players'][1-t['seat']]
    ready=[c for c in me['play'] if C.get(c['id'],{}).get('type')=='character' and not c['exerted'] and c.get('dry',True)]
    hu=collections.Counter(); 
    for d in ds:
        a=d['action']
        if a['kind'] in('quest','challenge','ability','move') and a.get('cards'): hu[canon(a['cards'][0])]+=1
        for x in a.get('singers') or []:
            r=[c for c in me['play'] if c.get('ref')==x]
            if r: hu[canon(r[0]['id'])]+=1
    bu=collections.Counter()
    for k,cs in t['bot']:
        if k in('quest','challenge','ability','gen_ability','move','boost') and cs: bu[cs[0]]+=1
        if k=='sing':
            for x in cs[1:]: bu[x]+=1
    n=collections.Counter(canon(c['id']) for c in ready)
    hi=sum(max(0,n[i]-hu[i]) for i in n); bi=sum(max(0,n[i]-bu[i]) for i in n)
    w=G[t['gid']]['winner']
    key='win' if w==t['seat'] else 'loss' if w is not None else 'na'
    tot['ready']+=sum(n.values()); tot['h_idle']+=hi; tot['b_idle']+=bi; tot['turns']+=1
    tot['h_idle_turns']+=hi>0; tot['b_idle_turns']+=bi>0
    tot[key+'_ready']+=sum(n.values()); tot[key+'_h_idle']+=hi; tot[key+'_b_idle']+=bi
    oppch=[c for c in op['play'] if C.get(c['id'],{}).get('type')=='character']
    rows.append((t,hi,bi,len(ready),len(oppch),me.get('lore'),op.get('lore')))
print(dict(tot))
# human idle by situation
by=collections.defaultdict(lambda:[0,0,0])
for t,hi,bi,nr,no,ml,ol in rows:
    k=('ahead' if (ml or 0)>(ol or 0)+2 else 'behind' if (ol or 0)>(ml or 0)+2 else 'even', 'opp board 0' if no==0 else 'opp 1-2' if no<=2 else 'opp 3+')
    by[k][0]+=nr; by[k][1]+=hi; by[k][2]+=bi
for k,v in sorted(by.items()): print(k,'ready',v[0],'human idle',v[1],f'({100*v[1]/max(1,v[0]):.0f}%)','bot idle',v[2],f'({100*v[2]/max(1,v[0]):.0f}%)')
