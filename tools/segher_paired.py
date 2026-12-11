"""Paired difference of each run vs the first (same job ids). Usage: python tools/segher_paired.py BASE FILE..."""
import json,sys,math
def load(f):
    d={}
    for l in open(f):
        r=json.loads(l); seat=int(r['id'].split('|')[4]); d[r['id']]=1.0 if r['winner']==seat else (0.5 if r['winner'] is None else 0)
    return d
b=load(sys.argv[1])
for f in sys.argv[2:]:
    x=load(f); ks=[k for k in x if k in b]; d=[x[k]-b[k] for k in ks]
    m=sum(d)/len(d); sd=math.sqrt(sum((v-m)**2 for v in d)/(len(d)-1)/len(d))
    print(f"{f}: {100*m:+.1f} ± {100*sd:.1f} over {len(d)} paired games")
