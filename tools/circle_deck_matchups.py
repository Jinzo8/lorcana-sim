"""Circle Of Life deck report, part 2: hero win rates split by opposing deck (mulligans, challenges, Prince
Phillip, Malicious Mean and Scary, Circle of Life targets).  python tools/circle_deck_matchups.py DIR/games.jsonl
"""
import json, sys, collections as C
F=sys.argv[1]
mull=C.defaultdict(lambda:[0,0]); keepbig=C.Counter(); n_od=C.Counter(); colt=C.Counter(); chal=C.defaultdict(lambda:[0,0])
phil=C.defaultdict(lambda:[0,0]); length=C.defaultdict(list); mmsw=C.defaultdict(lambda:[0,0])
for line in open(F):
    g=json.loads(line); h=g["hero"]; won=1 if g["winner"]==h else 0; od=g["decks"][1-h]
    n_od[od]+=1
    ev=g["events"]; m=[e for e in ev if e[0]==h and e[2]=="mull"][0]
    kept=list(m[3]); [kept.remove(k) for k in m[4]]
    b=len(m[4]); mk=("0-3" if b<=3 else "4" if b==4 else "5" if b==5 else "6-7")
    mull[(od,mk)][0]+=1; mull[(od,mk)][1]+=won
    if set(kept)&{"12-82","9-73","9-26","9-77"}: keepbig[od]+=1
    # what Circle of Life played: the choice right after playing/singing 9-26
    for i,e in enumerate(ev):
        if e[0]==h and e[2] in("play","sing") and e[3]=="9-26":
            for f in ev[i+1:i+4]:
                if f[0]==h and f[2]=="choice": colt[(f[3],f[4],won)]+=1; break
    hc=sum(1 for e in ev if e[0]==h and e[2]=="challenge")
    k=(od, "0-1" if hc<=1 else "2-3" if hc<=3 else "4+"); chal[k][0]+=1; chal[k][1]+=won
    pl={e[3] for e in ev if e[0]==h and e[2] in("play","sing","shift")}
    k=(od,"9-73" in pl); phil[k][0]+=1; phil[k][1]+=won
    k=(od,"10-97" in pl); mmsw[k][0]+=1; mmsw[k][1]+=won
    length[od].append((g["turns"],won))
def tab(name,d,cols):
    print("\n"+name); print("deck".ljust(24)+"".join(str(c).rjust(14) for c in cols))
    for od in sorted(n_od):
        print(od.ljust(24)+"".join((f"{100*d[(od,c)][1]/d[(od,c)][0]:.0f}% ({d[(od,c)][0]})" if d[(od,c)][0] else "-").rjust(14) for c in cols))
tab("win% by cards mulliganed back",mull,["0-3","4","5","6-7"])
tab("win% by hero challenges",chal,["0-1","2-3","4+"])
tab("win% Phillip played",phil,[False,True])
tab("win% MMS played/sung",mmsw,[False,True])
print("\nkept a big card (Milo/Phillip/CoL/Chart Topper) share by opp deck")
for od in sorted(n_od): print(od, f"{100*keepbig[od]/n_od[od]:.1f}%")
print("\nCircle of Life choice right after casting:")
agg=C.defaultdict(lambda:[0,0])
for (k,c,w),n in colt.items(): agg[(k,c)][0]+=n; agg[(k,c)][1]+=n*w
for k,(n,w) in sorted(agg.items(),key=lambda x:-x[1][0])[:12]: print(k,n,f"{100*w/n:.1f}")
print("\navg game turns (global) wins/losses by opp deck")
for od in sorted(n_od):
    W=[t for t,w in length[od] if w]; L=[t for t,w in length[od] if not w]
    print(od, f"{sum(W)/max(1,len(W)):.1f} / {sum(L)/max(1,len(L)):.1f}")
