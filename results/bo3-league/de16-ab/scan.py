import json,re,glob,collections,sys
J={}
for l in open('/home/user/lorcana-sim/results/bo3-league/de16-1.jsonl'):
    g=json.loads(l); J[g['seed']]=g
stat=collections.defaultdict(lambda:[0,0,0])  # ends with quest avail, ends total, quests
mism=0; ex=[]
for f in glob.glob('/tmp/rep/8*.txt'):
    s=int(f.split('/')[-1][:-4]); g=J[s]; L=open(f).read().splitlines()
    if not L or not L[-1].startswith('RESULT'): continue
    m=re.search(r'lore (\d+)-(\d+)',L[-1])
    if [int(m.group(1)),int(m.group(2))]!=g['lore']: mism+=1
    hdr=None
    for line in L:
        if line.startswith('== T'):
            hdr=line
            mm=re.match(r'== T(\d+) P(\d) \| lore (\d+)-(\d+)',line); turn,p,my,op=map(int,mm.groups())
        m2=re.match(r'   P(\d) (\S+).*\[(\d+) options, (\d+) quests',line)
        if m2:
            pp=int(m2.group(1)); name=g['players'][pp]
            if m2.group(2)=='end':
                stat[name][1]+=1
                if int(m2.group(4))>0:
                    stat[name][0]+=1; ex.append((name,g['decks'][pp],s,turn,my,op,int(m2.group(4))))
            if m2.group(2)=='quest': stat[name][2]+=1
print('lore mismatches',mism)
for k,v in sorted(stat.items(),key=lambda x:-x[1][0]/max(1,x[1][1])): print(f"{k:14} ends {v[1]:3} with-quest-left {v[0]:3} ({100*v[0]/max(1,v[1]):.0f}%) quests {v[2]}")
if len(sys.argv)>1:
    for e in ex: print(e)
