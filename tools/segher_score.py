"""Win rate of the hero (seat in the id) per run file, overall and per deck. Usage: python tools/segher_score.py FILE..."""
import json,sys,math
from collections import defaultdict
for f in sys.argv[1:]:
    R=[json.loads(l) for l in open(f)]
    T=[0,0]; P=defaultdict(lambda:[0,0])
    for r in R:
        c,o,k,first,seat=r['id'].split('|'); seat=int(seat)
        w=1.0 if r['winner']==seat else (0.5 if r['winner'] is None else 0)
        T[0]+=w;T[1]+=1;P[o][0]+=w;P[o][1]+=1;P[c][0]+=w;P[c][1]+=1
    p=T[0]/T[1]; se=math.sqrt(p*(1-p)/T[1])*100
    print(f"{f}: {100*p:.1f} ± {se:.1f} ({T[1]})  "+"  ".join(f"{k.split('-')[0]}:{100*v[0]/v[1]:.0f}" for k,v in sorted(P.items())))
