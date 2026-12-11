import json, collections, sys
rows=[json.loads(l) for l in open(sys.argv[1])]
# group consecutive by (set,gid,seat,turn)
later=collections.Counter(); tot=collections.Counter()
for i,r in enumerate(rows):
    if r['human']['kind']!='challenge' or r['rank']==0: continue
    k=r['top']['kind']
    if k=='challenge': continue
    tot[k]+=1
    j=i+1
    while j<len(rows) and (rows[j]['set'],rows[j]['gid'],rows[j]['seat'],rows[j]['turn'])==(r['set'],r['gid'],r['seat'],r['turn']):
        h=rows[j]['human']
        if h['kind']==k and h['card']==r['top']['card']: later[k]+=1; break
        j+=1
for k in tot: print(k, tot[k], 'did it later same turn:', later[k], f"{later[k]/tot[k]:.0%}")
# overall: of all misses (any kind), fraction where model's top was played later same turn
m=0; l=0
for i,r in enumerate(rows):
    if r['rank']==0: continue
    m+=1; j=i+1
    while j<len(rows) and (rows[j]['set'],rows[j]['gid'],rows[j]['seat'],rows[j]['turn'])==(r['set'],r['gid'],r['seat'],r['turn']):
        h=rows[j]['human']
        if h==r['top'] or (h['kind']==r['top']['kind'] and h['card']==r['top']['card'] and h['kind'] not in('challenge','move')): l+=1; break
        j+=1
print('all misses',m,'model top done later same turn',l,f"{l/m:.0%}")
