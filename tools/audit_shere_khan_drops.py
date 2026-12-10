import os,sys,re,collections
cnt=collections.Counter(); ex=collections.defaultdict(list)
for d,owner in [("results/no-search-as-vs-ra/kl-as-logs",0),("results/no-search-as-vs-ra/kl-ra-logs",1)]:
    for f in sorted(os.listdir(d)):
        L=open(os.path.join(d,f)).read().splitlines()
        for i,l in enumerate(L):
            if "CORNER THE MARKET" in l:
                act=int(l.split()[1][1])
                # find last challenge line before
                j=i-1
                while j>=0 and " challenges " not in L[j]: j-=1
                ch=L[j] if j>=0 else ""
                att=ch.split(": ",1)[1].split(" challenges ")[0] if ch else ""
                k=("opp_turn" if act!=owner else "my_turn", "self" if att.startswith("Shere Khan") else "other")
                cnt[k]+=1
                if len(ex[k])<3: ex[k].append((f,L[max(0,j-1):i+2]))
print(cnt)
for k,v in ex.items():
    print("==",k)
    for f,ls in v: print(f); print("\n".join(ls))
