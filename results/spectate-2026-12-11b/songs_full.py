"""Songs with the real hand (tools/spectate_vs_bot.py --full-hand --scores on replays): for every song in the
mover's hand at the start of a turn, what the human did with it and what the bot planned.
python results/spectate-2026-12-11b/songs_full.py turns.jsonl decisions.jsonl [-v]"""
import json,sys,collections,os
ROOT=os.getcwd(); sys.path[:0]=[os.path.join(ROOT,'tools'),ROOT]
from human_games import canon
C={}
for f in ('core_cards.json','legacy_cards.json'):
    for c in json.load(open(os.path.join(ROOT,'lorcana','data',f),encoding='utf-8'))['cards']:
        for i in [c['id']]+(c.get('alt') or []): C[i]=c
nm=lambda i:(C[i]['name'] if i in C else i)
V='-v' in sys.argv
DD=collections.defaultdict(list)
for l in open(sys.argv[2]):
    d=json.loads(l); DD[(d['game_id'],d['turn'],d['seat'])].append(d)
T=[json.loads(l) for l in open(sys.argv[1])]
tab=collections.Counter(); per=collections.defaultdict(collections.Counter); ex=[]
tot=collections.Counter()
for t in T:
    if 'bot' not in t: continue
    ds=DD[(t['gid'],t['turn'],t['seat'])]; s=ds[0]['state']; me=s['players'][t['seat']]
    hand=[canon(c['id']) for c in (me.get('hand') or []) if isinstance(c,dict)]
    songs=[i for i in hand if C.get(i,{}).get('song')]
    stopped=not any(k=='end' for k,_ in t['bot'])
    ready=[c for c in me['play'] if C.get(c['id'],{}).get('type')=='character' and not c['exerted'] and c.get('dry',True)]
    ink=len(me.get('inkwell') or []) if isinstance(me.get('inkwell'),list) else (me.get('ink') or 0)
    hact=[]
    for j,d in enumerate(ds):
        a=d['action']
        if a['kind']=='end' or not a.get('cards'): continue
        k=a['kind']
        if k=='play' and C.get(canon(a['cards'][0]),{}).get('song'):
            # replays rarely name the singers: a song that left the ready ink untouched was sung
            nx=ds[j+1]['state']['players'][t['seat']] if j+1<len(ds) else None
            free=nx is not None and nx.get('ink_ready')==d['state']['players'][t['seat']].get('ink_ready')
            if a.get('singers') or free: k='sing'
            elif nx is None: k='play?'
        hact.append((k,canon(a['cards'][0])))
    bact=[(k,cs[0]) for k,cs in t['bot'] if cs]
    tot['h_sing']+=sum(k=='sing' for k,_ in hact); tot['b_sing']+=sum(k=='sing' for k,_ in bact)
    tot['h_paid']+=sum(k=='play' and bool(C.get(c,{}).get('song')) for k,c in hact); tot['b_paid']+=sum(k=='play' and bool(C.get(c,{}).get('song')) for k,c in bact)
    tot['h_inksong']+=sum(k=='ink' and bool(C.get(c,{}).get('song')) for k,c in hact); tot['b_inksong']+=sum(k=='ink' and bool(C.get(c,{}).get('song')) for k,c in bact)
    tot['turns']+=1; tot['stopped']+=stopped
    hc=collections.Counter(); bc=collections.Counter()
    for sid in songs:
        cost=C[sid]['cost']
        singable=any((C[c['id']].get('cost') or 0)>=cost for c in ready)
        def what(acts,cnt):
            r=[k for k,c in acts if c==sid and k in('sing','play','ink','play?')]
            n=cnt[sid]; cnt[sid]+=1
            return {'sing':'sang','play':'paid','ink':'inked','play?':'paid'}[r[n]] if n<len(r) else 'kept'
        h=what(hact,hc); b=what(bact,bc)
        if b=='kept' and stopped: b='plan stopped'
        key=('singer ready' if singable else 'no singer')
        tab[(key,h,b)]+=1; per[nm(sid)][(key,h,b)]+=1
        if singable and h=='sang' and b in('kept','inked','paid'): ex.append((t,sid,b,hact,bact))
print(dict(tot))
for key in('singer ready','no singer'):
    hs=['sang','paid','inked','kept']; bs=['sang','paid','inked','kept','plan stopped']
    print(f'\n{key}: rows = human, columns = bot  ['+', '.join(bs)+']')
    for h in hs: print(f'  {h:6}', [tab[(key,h,b)] for b in bs], 'total',sum(tab[(key,h,b)] for b in bs))
    print('  bot totals',[sum(tab[(key,h,b)] for h in hs) for b in bs])
print('\nper song, singer ready (human sang/paid/inked/kept | bot sang/paid/inked/kept/stopped):')
for s_,c in sorted(per.items(),key=lambda x:-sum(v for k,v in x[1].items() if k[0]=='singer ready'))[:18]:
    h=[sum(v for k,v in c.items() if k[0]=='singer ready' and k[1]==x) for x in('sang','paid','inked','kept')]
    b=[sum(v for k,v in c.items() if k[0]=='singer ready' and k[2]==x) for x in('sang','paid','inked','kept','plan stopped')]
    if sum(h): print(f'  {s_[:30]:30} {h} | {b}')
if V:
    for t,sid,b,hact,bact in ex[:40]:
        print('-',t['game'],t['turn'],nm(sid),'bot',b); print('   H:','; '.join(k+' '+nm(c) for k,c in hact)); print('   B:','; '.join(k+' '+nm(c) for k,c in bact)); print('   scores:',[(s[0],[nm(c) for c in s[1]],s[2]) for s in (t.get('scores') or [])][:7],t.get('how'),t.get('scored_step'))
