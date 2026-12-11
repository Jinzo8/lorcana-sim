import json,collections,glob,sys
sys.path.insert(0,'/home/user/lorcana-sim')
cj=json.load(open('/home/user/lorcana-sim/rust/data/cards.json')); cs=cj['cards'] if isinstance(cj,dict) else cj
al=cj.get('aliases',{}) if isinstance(cj,dict) else {}
byid={c['id']:c for c in cs}
def card(i): return byid.get(al.get(i,i)) or byid.get(i)
def colors(ids):
    c=collections.Counter()
    for i in ids:
        d=card(i)
        if d:
            for x in d['colors']: c[x]+=1
    return c
def pair(ids):
    c=colors(ids)
    if not c: return None
    top=[k for k,_ in c.most_common(2)]
    return '/'.join(sorted(top))
games={}; acts=collections.defaultdict(list)
for d in sorted(glob.glob('/tmp/rp/all/c*/')):
    for l in open(d+'games.jsonl'):
        g=json.loads(l); games[g['game_id']]=g
    for l in open(d+'decisions.jsonl'):
        r=json.loads(l); a=r['action']
        if a['kind'] in('play','challenge','quest','ability','move','boost','ink','mulligan'):
            acts[r['game_id']].append(((r['turn'] or 0),(r['seat'] if r['seat'] is not None else -1),a['kind'],a.get('cards',[]),a.get('names',[]),a.get('detail') or {}))
out=[]
for gid,g in games.items():
    seen={p['seat']:set(p.get('deck_seen') or []) for p in g['players']}
    for t,s,k,cards,names,det in acts[gid]:
        if k in('play','quest','challenge','ink','boost','ability','move') and cards: seen.setdefault(s,set()).add(cards[0]) if cards[0] else None
    me=[p['seat'] for p in g['players'] if p.get('me')]
    if not me or g.get('winner') is None: continue
    me=me[0]; op=1-me
    out.append({'game':gid,'me':me,'mydeck':pair(seen.get(me,[])),'opdeck':pair(seen.get(op,[])),
                'won':g['winner']==me,'first':g['first']==me,'turns':g['turns'],'end':g.get('end_reason'),
                'opcolors':dict(colors(seen.get(op,[]))),'opseen':sorted(x for x in seen.get(op,[]) if x),'myseen':sorted(x for x in seen.get(me,[]) if x),
                'acts':acts[gid]})
json.dump(out,open('/tmp/as/games.json','w'))
c=collections.Counter(x['opdeck'] for x in out); print(len(out)); print(c.most_common(12))
