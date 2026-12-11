"""SEGHER vs aggro: hero pilots Circle of Life and Emerald/Amethyst against Amber/Steel, Princess Aggro and Emerald/Steel
piloted by OPP (e.g. mooo+search); both seats, each seat first. Usage: python tools/segher_bench_aggro.py HERO OPP DEALS SEED"""
import json,sys
hero,opp,n,base=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])
ctrl=['circle-of-life-worlds','emerald-amethyst-red']; field=['amber-steel-worlds','princess-aggro-worlds','emerald-steel-mexico']
i=0
for c in ctrl:
  for f in field:
    for k in range(n):
      s=base+i*1000+k
      for seat in (0,1):
        for first in (0,1):
          decks=[c,f] if seat==0 else [f,c]; bots=[hero,opp] if seat==0 else [opp,hero]
          print(json.dumps({"id":f"{c}|{f}|{k}|{first}|{seat}","bots":bots,"pol_seeds":[s,s+7],"decks":decks,"seed":s,"first":first}))
    i+=1
