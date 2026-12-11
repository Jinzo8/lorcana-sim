import json,collections
G=json.load(open('/tmp/as/games.json'))
AS=[x for x in G if x['opdeck']=='amber/steel' and sum(x['opcolors'].values())>=6]
base=sum(x['won'] for x in AS)/len(AS)
played=collections.defaultdict(list); killed=collections.defaultdict(list); survived=collections.defaultdict(list); nm={}
early=collections.defaultdict(list)
for x in AS:
    me=x['me']; pl={}; kl=set()
    for t,s,k,cards,names,det in x['acts']:
        if s!=me and k=='play' and cards:
            nm[cards[0]]=names[0] if names else cards[0]
            pl.setdefault(cards[0],t)
        if s==me and k=='challenge' and len(cards)>1 and det.get('defenderBanished'): kl.add(cards[1])
    for c,t in pl.items():
        played[c].append(x['won'])
        if t<=6: early[c].append(x['won'])
        (killed if c in kl else survived)[c].append(x['won'])
print(f'baseline win vs A/S {base:.2f} ({len(AS)} games)')
print(f"{'A/S card':40}{'games':>6}{'win':>6}{'early':>12}{'killed by chal':>18}{'not killed':>14}")
for c,v in sorted(played.items(),key=lambda kv:-len(kv[1]))[:22]:
    e=early[c]; k=killed[c]; s=survived[c]
    f=lambda a: f"{sum(a)/len(a):.2f}({len(a)})" if a else '-'
    print(f"{nm[c][:40]:40}{len(v):6}{sum(v)/len(v):6.2f}{f(e):>12}{f(k):>18}{f(s):>14}")
