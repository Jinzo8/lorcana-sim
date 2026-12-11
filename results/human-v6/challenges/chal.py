import json, collections, sys
rows=[json.loads(l) for l in open(sys.argv[1])]
for st in ('full','rebuilt','live'):
    R=[r for r in rows if r['set']==st]
    C=[r for r in R if r['human']['kind']=='challenge']
    miss=[r for r in C if r['rank']>0]
    print(f"\n== {st}: {len(R)} positions, {len(C)} challenges, top1 {1-len(miss)/len(C):.3f}, top3 {sum(r['rank']<3 for r in C)/len(C):.3f}")
    cat=collections.Counter()
    for r in miss:
        t,h=r['top'],r['human']
        if t['kind']=='challenge':
            cat['challenge: same attacker, other target' if t['card']==h['card'] else 'challenge: other attacker, same target' if t['tgt']==h['tgt'] else 'challenge: other attacker+target']+=1
        else: cat[t['kind']]+=1
    for k,v in cat.most_common(): print(f"  miss -> {k}: {v} ({v/len(C):.1%} of challenges)")
    # false positives: model top is challenge, human did something else
    fp=[r for r in R if r['top']['kind']=='challenge' and r['rank']>0 and r['human']['kind']!='challenge']
    pc=[r for r in R if r['top']['kind']=='challenge']
    print(f"  model's top pick is a challenge: {len(pc)}, right {sum(r['rank']==0 for r in pc)/len(pc):.3f}; human did non-challenge instead: {len(fp)}", collections.Counter(r['human']['kind'] for r in fp).most_common(5))
    # calibration: mean P(challenge chosen) vs ...
