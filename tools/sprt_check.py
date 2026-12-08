"""Operating characteristics of h2h_all.py --sprt 0,3 on simulated paired blocks (block-score sd 0.168,
as measured for the look-ahead AI: +/-3.3 points over 100 blocks). Prints, for several true edges, how often
the test accepts the change and how many games it needs on average (checks once per rotation of
36 deck pairings incl. mirrors = 144 games; cap 2,592 games).

    python tools/sprt_check.py
"""
import random, sys, math
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
from h2h_all import sprt_llr, sprt_bounds
vals=[0,.25,.5,.75,1]
def dist(mu, sd=0.168):
    # pick probs over vals: base symmetric around .5 with sd, then shift by tilting
    best=None
    for lam in [i/200 for i in range(-400,401)]:
        # base: p(.5)=a, p(.25)=p(.75)=b, p(0)=p(1)=c tuned for sd
        c=0.02; b=(sd**2 - 2*c*0.25)/(2*0.0625); a=1-2*b-2*c
        base=[c,b,a,b,c]
        w=[p*math.exp(lam*v) for p,v in zip(base,vals)]; z=sum(w); w=[x/z for x in w]
        m=sum(p*v for p,v in zip(w,vals))
        if best is None or abs(m-mu)<abs(best[0]-mu): best=(m,w)
    return best[1]
lo,hi=sprt_bounds(.05,.05)
STEP=int(sys.argv[1]) if len(sys.argv)>1 else 36   # blocks per check: one rotation of the 36 deck pairings (8 decks, mirrors included)
rng=random.Random(1)
for mu in [0.49,0.50,0.515,0.53,0.55]:
    w=dist(mu); acc=0; n_tot=0; inc=0; R=2000
    for _ in range(R):
        s=[]
        while True:
            s.append(rng.choices(vals,w)[0])
            if len(s)%STEP: continue
            l=sprt_llr(s,.5,.53)
            if l>=hi: acc+=1;break
            if l<=lo: break
            if len(s)>=STEP*18: inc+=1;break
        n_tot+=len(s)
    print(f"true {100*mu:.1f}%: accept {100*acc/R:.1f}%, inconclusive {100*inc/R:.1f}%, avg games {4*n_tot/R:.0f}")
