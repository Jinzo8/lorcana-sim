"""Jobs for rust games: every pair of the 5 decks with duels.ink data, both seats, each seat first.
Usage: python tools/aggro_gap_jobs.py BOT DEALS SEED > jobs.jsonl; rust/target/release/games --threads 4 < jobs.jsonl > out.jsonl"""
import json,sys,itertools
bot=sys.argv[1]; n=int(sys.argv[2]); base=int(sys.argv[3])
decks=['amber-steel-worlds','princess-aggro-worlds','circle-of-life-worlds','emerald-amethyst-red','detectives-worlds']
i=0
for a,b in itertools.combinations(decks,2):
  for k in range(n):
    s=base+i*1000+k
    for da,db in ((a,b),(b,a)):
      for first in (0,1):
        print(json.dumps({"id":f"{da}|{db}|{k}|{first}","bots":[bot,bot],"pol_seeds":[s,s+7],"decks":[da,db],"seed":s,"first":first}))
  i+=1
