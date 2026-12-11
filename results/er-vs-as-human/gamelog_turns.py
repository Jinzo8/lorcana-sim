import re,sys,collections
cnt=collections.defaultdict(collections.Counter); nt=collections.Counter()
ot=None; ab_owner={}
for l in open(sys.argv[1]):
    m=re.match(r"== T(\d+) P(\d)",l)
    if m:
        ot=(int(m.group(1))+1)//2 if m.group(2)=='0' else None
        if ot: nt[ot]+=1
        continue
    if not ot or ot>6: continue
    m=re.match(r"\s+P0 (ink|PLAY|SING|SHIFT|quest|CHALLENGE|gen_ability)\s+(.*?)(\s+\(|\s+\[|\s+with|\s+->|$)",l)
    if m:
        k=m.group(1).lower(); nm=m.group(2).split(' (')[0]
        if k=='gen_ability': nm=m.group(2)
        if k in('quest','challenge'): nm=''
        cnt[ot][(k,nm)]+=1
for ot in sorted(cnt):
    print('T',ot,'n',nt[ot]); print('   ',", ".join(f"{k[0]} {k[1]} {v/nt[ot]:.2f}" for k,v in cnt[ot].most_common(24)))
