import re,glob,collections,json
d=json.load(open('/home/user/lorcana-sim/rust/data/cards.json')); cs=d['cards'] if isinstance(d,dict) and 'cards' in d else d
C={}
for c in cs:
    if isinstance(c,dict) and c.get('version'): C[f"{c['name']} ({c['version'].split(' ')[0]})"]=c
J={}
for l in open('/home/user/lorcana-sim/results/bo3-league/de16-1.jsonl'):
    g=json.loads(l); J[g['seed']]=g
bad=collections.Counter(); tot=collections.Counter(); ex=[]
pat=re.compile(r'^(.*?) (\d+)/(-?\d+)')
for f in sorted(glob.glob('/tmp/rep/8*.txt')):
    s=int(f.split('/')[-1][:-4]); g=J[s]
    for i,line in enumerate(open(f)):
        m=re.match(r'   P(\d) CHALLENGE (.*) -> (.*?)\s+\[(\d+) options',line)
        if not m or m.group(3).startswith('['): continue
        who=g['players'][int(m.group(1))]; tot[who]+=1
        a=pat.match(m.group(2)); t=pat.match(m.group(3))
        ca=C.get(a.group(1),{}); ct=C.get(t.group(1),{})
        if ca.get('reckless') or 'Dale (Ready)'==a.group(1) or 'takes no damage' in (ca.get('text') or ''): continue
        dmg=int(a.group(2))+(ca.get('challenger') or 0)-(ct.get('resist') or 0)
        back=int(t.group(2))-(ca.get('resist') or 0)
        if dmg<int(t.group(3)) and back>=int(a.group(3)):
            bad[who]+=1; ex.append((who,s,line.strip()))
print('suicide challenges / all challenges')
for k in sorted(tot,key=lambda k:-bad[k]/tot[k]): print(f'  {k:14} {bad[k]}/{tot[k]}')
for e in ex: print(e)
