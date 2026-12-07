"""Paired skill-vs-baseline analysis: python results/skills/analyze_skills.py results/skills/skills-all-decks.jsonl"""
import json,sys,collections,math
rs=[json.loads(l) for l in open(sys.argv[1])]
by=collections.defaultdict(dict)
for r in rs: by[(r['deck'],r['opp'],r['seed'])][r['arm']]=r['winner']==0
arms=sorted({r['arm'] for r in rs})
print(len(rs),'games')
for a in arms:
    if a=='baseline': continue
    d=[(v[a]-v['baseline']) for v in by.values() if a in v and 'baseline' in v]
    n=len(d); m=sum(d)/max(1,n); sd=math.sqrt(sum((x-m)**2 for x in d)/max(1,n-1)) if n>1 else 0
    wa=sum(v[a] for v in by.values() if a in v and 'baseline' in v)/max(1,n)
    print(f'{a:18s} n={n:4d} skill win {100*wa:.1f}%  vs baseline {100*m:+.1f} pts ±{196*sd/math.sqrt(max(1,n)):.1f}')
    per=collections.defaultdict(list)
    for k,v in by.items():
        if a in v and 'baseline' in v: per[k[0]].append(v[a]-v['baseline'])
    print('    '+'  '.join(f"{k[:10]} {100*sum(x)/len(x):+.0f}" for k,x in per.items()))
