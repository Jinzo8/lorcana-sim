"""Paired difference between two sets of er_audit files on the same deals (comma-separated lists).
   python tools/er_audit_paired.py base1.jsonl,base2.jsonl new1.jsonl,new2.jsonl"""
import sys, json, math, collections
def load(ps):
    d={}
    for p in ps:
        for l in open(p):
            g=json.loads(l); d[(g['deck'],g['vs'],g['game'],g['seed'])]=g
    return d
a=load(sys.argv[1].split(',')); b=load(sys.argv[2].split(','))
keys=sorted(set(a)&set(b))
def stat(ks):
    n=len(ks); d=[b[k]['win']-a[k]['win'] for k in ks]; m=sum(d)/n
    sd=math.sqrt(sum((x-m)**2 for x in d)/max(1,n-1))
    return n,100*sum(a[k]['win'] for k in ks)/n,100*sum(b[k]['win'] for k in ks)/n,100*m,196*sd/math.sqrt(n),sum(x>0 for x in d),sum(x<0 for x in d)
def row(name,ks):
    if ks: print(f"{name:34s} {'%5d  %5.1f  %5.1f  %+5.1f +- %4.1f   %d / %d'%stat(ks)}")
print(f"{'':34s} games   base    new   diff (95%)     flipped to win / loss")
row('all',keys)
for d in sorted({k[0] for k in keys}): row(d,[k for k in keys if k[0]==d])
for v in sorted({k[1] for k in keys}): row('vs '+v,[k for k in keys if k[1]==v])
