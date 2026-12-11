import json,sys,collections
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
            if lab(p)=='emerald/ruby': seats[(g['game_id'][:8],i)]=lab(g['players'][1-i])
hp=collections.Counter(); hi=collections.Counter(); bp=collections.Counter(); bi=collections.Counter()
diff=collections.Counter(); n=0; early=[]
for f in ['/mnt/project-files/spectate-2026-12-10/turns-vs-bot.jsonl','/mnt/project-files/spectate-2026-12-11/turns-latest.jsonl']:
    for l in open(f):
        t=json.loads(l)
        k=(t['game'],t['seat'])
        if k not in seats or 'bot' not in t or not t.get('complete'): continue
        n+=1
        for a,args in t['human']:
            if a=='play': hp[sc.name(args[0])]+=1
            if a=='ink': hi[sc.name(args[0])]+=1
        for a,args in t['bot']:
            if a=='play': bp[sc.name(args[0])]+=1
            if a=='ink': bi[sc.name(args[0])]+=1
        hs=collections.Counter((a,sc.name(x[0])) for a,x in t['human'] if a in('play','ink','quest','sing'))
        bs=collections.Counter((a,sc.name(x[0])) for a,x in t['bot'] if a in('play','ink','quest','sing'))
        for kk in (hs-bs): diff[('human_only',)+kk]+=1
        for kk in (bs-hs): diff[('bot_only',)+kk]+=1
print('turns',n)
names=set(hp)|set(hi)|set(bp)|set(bi)
rows=sorted(names,key=lambda x:-(hp[x]+hi[x]))
print(f"{'card':45s} hum play/ink   bot play/ink")
for x in rows[:40]: print(f"{x[:45]:45s} {hp[x]:3d}/{hi[x]:3d}      {bp[x]:3d}/{bi[x]:3d}")
print()
for k,v in diff.most_common(40): print(v,k)
