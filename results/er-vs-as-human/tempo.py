import json,sys,collections,statistics as st
sys.path.insert(0,'tools'); sys.path.insert(0,'.')
import spectate_control as sc
def lab(p):
    ds={sc.canon(x) for x in p['deck_seen'] if x in sc.CARDS}
    cols=collections.Counter(col for x in ds for col in sc.CARDS[x]['colors'])
    return "/".join(sorted(k for k,_ in cols.most_common(2)))
seats={}
for d in ['spectate-2026-12-10','spectate-2026-12-11']:
    for l in open(f'/mnt/project-files/{d}/games.jsonl'):
        g=json.loads(l)
        for i,p in enumerate(g['players']):
            if lab(p)=='emerald/ruby': seats[(g['game_id'],i)]=(lab(g['players'][1-i]),g['winner'],g['first'])
OLAF=sc.canon('11-122'); LEV=sc.canon('12-125'); DEV=sc.canon('11-100')
per=collections.defaultdict(dict) # (game,seat)->own turn-> stats
first={}
for d in ['spectate-2026-12-10','spectate-2026-12-11']:
    for l in open(f'/mnt/project-files/{d}/decisions.jsonl'):
        r=json.loads(l); k=(r['game_id'],r['seat'])
        if k not in seats: continue
        s=r['state']; 
        if s['active']!=r['seat']: continue
        me=s['players'][r['seat']]; op=s['players'][1-r['seat']]
        ot=(s['turn']+1)//2
        play=[sc.canon(c['id']) for c in me['play']]
        if ot not in per[k]:
            disc=[sc.canon(x) for x in me.get('discard',[])]
            acts=sum(1 for x in disc if x in sc.CARDS and sc.CARDS[x]['type']=='action')
            per[k][ot]=dict(ink=me['inkwell_count']-(1 if me['inked'] else 0),actions=acts,disc=len(disc),dev=play.count(DEV),olaf=play.count(OLAF),lev=play.count(LEV),theirs=sum(1 for c in op['play'] if sc.CARDS.get(sc.canon(c['id']),{}).get('type')=='character'),theirLore=op['lore'],hand=me.get('hand_count',-1))
        a=r['action']
        if a['kind']=='play':
            for c in a['cards']:
                c=sc.canon(c)
                if c in (OLAF,LEV,DEV): first.setdefault((k,c),ot)
        if LEV in play: first.setdefault((k,LEV),ot)
print('seats with data',len(per))
for t in range(1,9):
    rows=[v[t] for v in per.values() if t in v]
    if rows: print(f"T{t} n={len(rows)} "+" ".join(f"{n}={st.mean(x[n] for x in rows):.1f}" for n in rows[0]))
# games observed from turn<=2
early=[k for k,v in per.items() if min(v)<=2]
print('from start',len(early))
for c,nm in [(OLAF,'olaf'),(DEV,'device'),(LEV,'lev')]:
    print(nm,sorted(collections.Counter(first.get((k,c),-1) for k in early).items()))
for k in early: print(k[0][:8],seats[k],'win' if seats[k][1]==k[1] else 'loss','olaf',first.get((k,OLAF)),'dev',first.get((k,DEV)),'lev',first.get((k,LEV)),'last turn',max(per[k]))
