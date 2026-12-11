import json,collections
G=json.load(open('/tmp/as/games.json'))
def clean(x):
    c=x['opcolors']; n=sum(c.values())
    return n>=6
AS=[x for x in G if x['opdeck']=='amber/steel' and clean(x)]
print('vs A/S',len(AS),'win',sum(x['won'] for x in AS)/len(AS))
oth=[x for x in G if x['opdeck']!='amber/steel']
print('vs others',len(oth),'win',sum(x['won'] for x in oth)/len(oth))
by=collections.defaultdict(list)
for x in AS: by[x['mydeck']].append(x['won'])
for k,v in sorted(by.items(),key=lambda kv:-len(kv[1])): 
    if len(v)>=8: print(f'  {k:22} {len(v):4} {sum(v)/len(v):.2f}')
ft=collections.defaultdict(list)
for x in AS: ft[x['first']].append(x['won'])
print('on play',{k:(len(v),round(sum(v)/len(v),2)) for k,v in ft.items()})
# A/S most played cards
cnt=collections.Counter(); nm={}
for x in AS:
    s=set()
    for t,seat,k,cards,names,det in x['acts']:
        if seat!=x['me'] and k=='play' and cards: s.add(cards[0]); nm[cards[0]]=names[0] if names else cards[0]
    for c in s: cnt[c]+=1
print('A/S cards (games seen):')
for c,n in cnt.most_common(25): print(f'  {n:4} {nm[c]}')
