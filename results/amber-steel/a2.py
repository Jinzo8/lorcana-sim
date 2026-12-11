import json,collections,statistics as st
G=json.load(open('/tmp/as/games.json'))
AS=[x for x in G if x['opdeck']=='amber/steel' and sum(x['opcolors'].values())>=6]
def feats(x):
    me=x['me']; f=collections.Counter()
    last=max([a[0] for a in x['acts']] or [0])
    f['turns']=last
    for t,s,k,cards,names,det in x['acts']:
        mine=s==me
        if k=='challenge':
            if mine:
                f['my_chal']+=1
                if det.get('defenderBanished'): f['my_kills']+=1
                if det.get('attackerBanished'): f['my_chal_dies']+=1
            else:
                f['op_chal']+=1
                if det.get('defenderBanished'): f['op_kills']+=1
        if k=='quest': f['my_quest' if mine else 'op_quest']+=det.get('loreGained',0) or 0
        if k=='play': f['my_play' if mine else 'op_play']+=1
        if k=='ink': f['my_ink' if mine else 'op_ink']+=1
        if k=='ability' and mine: f['my_abil']+=1
        if t<=4 and k=='quest': f['early_lore_'+('me' if mine else 'op')]+=det.get('loreGained',0) or 0
    return f
W=[feats(x) for x in AS if x['won']]; L=[feats(x) for x in AS if not x['won']]
keys=sorted(set().union(*W,*L))
print(f"{'':16}{'wins':>8}{'losses':>8}   (per game, {len(W)} wins / {len(L)} losses)")
for k in keys:
    print(f"{k:16}{st.mean(f[k] for f in W):8.2f}{st.mean(f[k] for f in L):8.2f}")
# turns distribution
for lo,hi in [(0,10),(11,14),(15,18),(19,99)]:
    s=[x['won'] for x,f in zip(AS,[feats(y) for y in AS]) if lo<=f['turns']<=hi]
    if s: print(f'turns {lo}-{hi}: {len(s)} games, win {sum(s)/len(s):.2f}')
