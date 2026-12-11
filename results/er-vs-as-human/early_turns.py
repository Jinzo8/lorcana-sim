import json,sys,collections
sys.path.insert(0,'tools'); sys.path.insert(0,'.')
import spectate_control as sc
def lab(p):
    ds={sc.canon(x) for x in p['deck_seen'] if x in sc.CARDS}
    cols=collections.Counter(col for x in ds for col in sc.CARDS[x]['colors'])
    return "/".join(sorted(k for k,_ in cols.most_common(2)))
seats=set()
for d in ['spectate-2026-12-10','spectate-2026-12-11']:
    for l in open(f'/mnt/project-files/{d}/games.jsonl'):
        g=json.loads(l)
        for i,p in enumerate(g['players']):
            if lab(p)=='emerald/ruby': seats.add((g['game_id'],i))
cnt=collections.defaultdict(collections.Counter); nt=collections.Counter(); seen=set()
for d in ['spectate-2026-12-10','spectate-2026-12-11']:
    for l in open(f'/mnt/project-files/{d}/decisions.jsonl'):
        r=json.loads(l); k=(r['game_id'],r['seat'])
        if k not in seats or r['state']['active']!=r['seat']: continue
        ot=(r['state']['turn']+1)//2
        if ot>6: continue
        if (k,ot) not in seen: seen.add((k,ot)); nt[ot]+=1
        a=r['action']
        nm=(a.get('names') or ['?'])[0] if a.get('cards') else ''
        cnt[ot][(a['kind'],nm.split(' - ')[0])]+=1
for ot in sorted(cnt):
    print('T',ot,'n turns',nt[ot])
    print('   ',", ".join(f"{k[0]} {k[1]} {v/nt[ot]:.2f}" for k,v in cnt[ot].most_common(22)))
