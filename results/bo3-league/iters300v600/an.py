import json,sys,collections
def load(f,bot):
    import os
    fs=[f]+([f.replace("/tmp/it/","/tmp/it/b-")] if os.path.exists(f.replace("/tmp/it/","/tmp/it/b-")) else [])
    r={}
    for i,ff in enumerate(fs):
        for l in open(ff):
            d=json.loads(l)
            if bot not in d["players"]: continue
            r[(i,d["match"],d["game"])]=(d["winner"]==bot,[p for p in d["players"] if p!=bot][0])
    return r
def _old(f,bot):
    r={}
    for l in open(f):
        d=json.loads(l)
        if bot not in d['players']: continue
        r[(d['match'],d['game'])]=(d['winner']==bot, [p for p in d['players'] if p!=bot][0])
    return r
for bot in ['KRISTON-M1','ZACH-M1']:
    try: a=load(f'/tmp/it/{bot}-300.jsonl',bot); b=load(f'/tmp/it/{bot}-600.jsonl',bot)
    except FileNotFoundError: continue
    wa=sum(v[0] for v in a.values()); wb=sum(v[0] for v in b.values())
    # matches
    def mt(r):
        m=collections.defaultdict(lambda:[0,0])
        for (i,mi,g),(w,o) in r.items(): m[(i,mi)][0 if w else 1]+=1
        return {k:(v[0]>v[1]) for k,v in m.items()}
    ma,mb=mt(a),mt(b)
    common=set(a)&set(b)
    flips=[(k,a[k][1],a[k][0],b[k][0]) for k in sorted(common) if a[k][0]!=b[k][0]]
    print(f"{bot}: 300 games {wa}/{len(a)} matches {sum(ma.values())}/{len(ma)} | 600 games {wb}/{len(b)} matches {sum(mb.values())}/{len(mb)} | same-seed games {len(common)}, differ {len(flips)}: 600 wins {sum(1 for f in flips if f[3])}, 300 wins {sum(1 for f in flips if f[2])}")
    by=collections.defaultdict(lambda:[0,0,0,0])
    for k,(w,o) in a.items(): by[o][0]+=w; by[o][1]+=1
    for k,(w,o) in b.items(): by[o][2]+=w; by[o][3]+=1
    print('  ',' '.join(f"{o}:{v[0]}/{v[1]}->{v[2]}/{v[3]}" for o,v in by.items()))
