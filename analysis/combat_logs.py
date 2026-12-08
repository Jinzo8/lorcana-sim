import gzip, glob, json, re, os, sys
sys.path.insert(0,".")
from collections import Counter, defaultdict
from lorcana.cards import CARDS
BY={f"{c.name} - {c.version}" if c.version else c.name:c for c in CARDS.values()}
L=re.compile(r"^T(\d+) P([01]): (.*)$")
AI=("megatron","optimus")
rows={}
for d in ("results/series3000","results/series-v2"):
    for l in open(d+"/games.jsonl"):
        r=json.loads(l); rows[(d,f"g{r['i']:04d}_{'M' if r['first']=='megatron' else 'O'}")]=r
kind=Counter(); kindai=defaultdict(Counter); follow=Counter(); tradecost=Counter(); winby=defaultdict(lambda:[0,0])
expose=Counter()
for (d,tag),r in rows.items():
    lines=gzip.open(f"{d}/logs/{tag}.log.gz","rt").read().splitlines()
    ev=[]
    for ln in lines:
        m=L.match(ln.split("GAME OVER")[0])
        if m: ev.append((int(m.group(1)),int(m.group(2)),m.group(3).strip()))
    pk=[Counter(),Counter()]
    for i,(t,p,s) in enumerate(ev):
        if " challenges " in s and ": deals " in s:
            a,rest=s.split(" challenges ",1); dn=rest.split(": deals")[0]
            nxt=[x for x in ev[i+1:i+4] if x[0]==t]
            ad=any(x[2]==a+" is banished" for x in nxt); dd=any(x[2]==dn+" is banished" for x in nxt)
            k={(False,True):"clean kill",(True,True):"trade",(False,False):"chip (both live)",(True,False):"attacker dies, defender lives"}[(ad,dd)]
            kind[k]+=1; kindai[AI[p]][k]+=1; pk[p][k]+=1
            if k=="trade":
                ca,cd=BY.get(a),BY.get(dn)
                if ca and cd: tradecost["up (cheaper attacker)" if ca.cost<cd.cost else "even" if ca.cost==cd.cost else "down (pricier attacker)"]+=1
            if k in ("chip (both live)","attacker dies, defender lives"):
                # defender banished within the next 3 turns?
                later=[x for x in ev[i+1:] if x[0]<=t+3 and x[2]==dn+" is banished"]
                follow[(k,bool(later))]+=1
    w=r["winner"]
    if w:
        wi=AI.index(w)
        for k in ("clean kill","trade","attacker dies, defender lives"):
            a,b=pk[wi][k],pk[1-wi][k]
            if a!=b: winby[k][1]+=1; winby[k][0]+= a>b
print("challenge outcomes:",kind.most_common())
for a in AI: print(a, {k:v for k,v in kindai[a].items()})
print("trades by cost:",tradecost)
print("follow-up kill within 3 turns:",follow)
print("game winner made more of this:",{k:f"{100*v[0]/v[1]:.0f}% (n={v[1]})" for k,v in winby.items()})
# quest exposure: a character quests, then is banished as a challenge defender on the opponent's next turn
qx=defaultdict(lambda:[0,0]); lorek=defaultdict(lambda:[0,0])
for (d,tag),r in rows.items():
    lines=gzip.open(f"{d}/logs/{tag}.log.gz","rt").read().splitlines()
    ev=[]
    for ln in lines:
        m=L.match(ln.split("GAME OVER")[0])
        if m: ev.append((int(m.group(1)),int(m.group(2)),m.group(3).strip()))
    for i,(t,p,s) in enumerate(ev):
        m=re.match(r"quests with (.+) \(\+(\d+)",s)
        if not m: continue
        nm=m.group(1); n=int(m.group(2))
        nxt=[x for x in ev if x[0]==t+1]
        killed=any(" challenges "+nm+":" in x[2] for x in nxt) and any(x[2]==nm+" is banished" for x in nxt)
        qx[AI[p]][1]+=1; qx[AI[p]][0]+=killed
        c=BY.get(nm)
        if c: lorek[min(c.cost,7)][1]+=1; lorek[min(c.cost,7)][0]+=killed
print("quested then challenged off the board next turn:",{k:f"{100*v[0]/v[1]:.1f}% of {v[1]}" for k,v in qx.items()})
print("by cost:",{k:f"{100*v[0]/v[1]:.0f}%" for k,v in sorted(lorek.items())})
