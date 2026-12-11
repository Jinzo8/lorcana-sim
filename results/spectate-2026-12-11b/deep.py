import json,sys,os,collections,math
ROOT=os.getcwd()
C={}
for f in ('core_cards.json','legacy_cards.json'):
    for c in json.load(open(os.path.join(ROOT,'lorcana','data',f),encoding='utf-8'))['cards']:
        for i in [c['id']]+(c.get('alt') or []): C[i]=c
def nm(i):
    c=C.get(i); return (c['name']+((' - '+c['version']) if c.get('version') else '')) if c else i
def typ(i): return (C.get(i) or {}).get('type','?')
SIG={'Leviathan':['Olaf','The Leviathan','Inner Strength','Retro Evolution Device','Roller Bob','Another Tale to Spin','The Torn Corner'],
 'Circle of Life':['Meilin Lee','Akood et Emuti','Chernabog','Circle of Life','Milo Thatch'],
 'Detectives':['Judy Hopps','Nick Wilde','Higgins','Fangmeyer','Elisa Maza'],
 'Ruby aggro':['Flash','Vixey','Woolter & Jesse','Broadway','Lenny','Mushu','Kit Cloudkicker'],
 'Demona/Shop':['Demona','Pepita','Cheshire Cat',"Peter Pan's Shadow",'Shere Khan','Isis Vanderchill','Hades','Wildcat','Goliath'],
 'Princess aggro':['Pocahontas','Dale','Lilo','Mike Wazowski','Thomas','Pudge','David','Pluto','The Prince'],
 'Aladdin & Genie':['Aladdin & Genie','Junior Woodchuck Guide','Taran']}
def deck(p):
    names={(C.get(i) or {}).get('name') for i in p['deck_seen']}
    sc={k:sum(n in names for n in v) for k,v in SIG.items()}
    if 'Aladdin & Genie' in names: return 'Aladdin & Genie'
    k=max(sc,key=sc.get)
    return k if sc[k]>=2 else 'other'
G={}
for l in open(sys.argv[1]):
    g=json.loads(l); G[g['game_id']]=g; g['decks']=[deck(p) for p in g['players']]
T=[json.loads(l) for l in open(sys.argv[2])]
for t in T: t['g']=G[t['gid']]
sys.path[:0]=[os.path.join(ROOT,'tools'),ROOT]
from human_games import canon
DD=collections.defaultdict(list)
for l in open(sys.argv[3]):
    d=json.loads(l); a=d['action']
    if a['kind']!='end': DD[(d['game_id'],d['turn'],d['seat'])].append(a)
nsung=0
for t in T:
    acts=DD[(t['gid'],t['turn'],t['seat'])]
    if len(acts)!=len(t['human']): continue
    for i,a in enumerate(acts):
        if a['kind']=='play' and a.get('singers'):
            sg=a['singers']; sg=[canon(x if isinstance(x,str) else (x.get('id') or x.get('card') or '?')) for x in sg]
            t['human'][i]=['sing',[t['human'][i][1][0]]+sg]; nsung+=1
print('human sung plays',nsung)
ok=[t for t in T if 'bot' in t]
full=[t for t in ok if any(k=='end' for k,_ in t['bot'])]
print('games',len(G),'with result',sum(g['winner'] is not None for g in G.values()),'from start',sum(g['quality']['from_start'] for g in G.values()),
      'complete',sum(g['quality']['complete'] for g in G.values()))
print('avg elo',sorted(g['average_elo'] for g in G.values() if g['average_elo'])[::max(1,len(G)//6)])
print('turns',len(T),'errors',len(T)-len(ok),'full plans',len(full))
sim=collections.Counter()
for g in G.values(): sim.update(g['quality']['sim'])
print('sim',dict(sim))
# decks
print('\n## decks')
dk=collections.defaultdict(lambda:[0,0,0])
mu=collections.defaultdict(lambda:[0,0])
for g in G.values():
    for s in (0,1):
        d=g['decks'][s]; dk[d][0]+=1
        if g['winner'] is not None:
            dk[d][1 if g['winner']==s else 2]+=1
    if g['winner'] is not None:
        a,b=g['decks'][g['winner']],g['decks'][1-g['winner']]
        if a!=b:
            k=tuple(sorted((a,b))); mu[k][0 if a==k[0] else 1]+=1
for d,v in sorted(dk.items(),key=lambda x:-x[1][0]): print(f'{d:18} seats {v[0]:3}  {v[1]}-{v[2]}')
print('matchups (3+ games):')
for k,v in sorted(mu.items(),key=lambda x:-sum(x[1])):
    if sum(v)>=3: print(f'  {k[0]} {v[0]}-{v[1]} {k[1]}')
fst=[g for g in G.values() if g['winner'] is not None and g.get('first') is not None]
print('first player wins',sum(g['winner']==g['first'] for g in fst),'of',len(fst))
hi=[g for g in G.values() if g['winner'] is not None and all(p['rating'] for p in g['players'])]
print('higher rated wins',sum(g['players'][g['winner']]['rating']>g['players'][1-g['winner']]['rating'] for g in hi),'of',len(hi))
# totals
def cnt(line):
    c=collections.Counter()
    tg=collections.Counter()
    for k,cs in line:
        if k=='end': continue
        kk={'sing':'play','shift':'play','gen_ability':'ability'}.get(k,k)
        c[kk]+=1
        if k=='sing': c['sing']+=1
        if k=='shift': c['shift']+=1
        if k=='challenge' and len(cs)>1:
            tg[cs[1]]+=1
            c['chal_loc' if typ(cs[1])=='location' else 'chal_char']+=1
    c['gang']=int(any(v>=2 for v in tg.values())); c['gang3']=int(any(v>=3 for v in tg.values()))
    c['pass']=int(sum(c[k] for k in ('play','quest','challenge','ability','move'))==0)
    return c
KEYS=['play','sing','shift','ink','quest','challenge','chal_char','chal_loc','ability','move','gang','gang3','pass']
def table(ts,title):
    h=collections.Counter();b=collections.Counter()
    for t in ts: h.update(cnt(t['human'])); b.update(cnt(t['bot']))
    n=len(ts) or 1
    same=sum(sorted(map(json.dumps,[x for x in t['human']]))==sorted(map(json.dumps,[x for x in t['bot'] if x[0]!='end'])) for t in ts)
    print(f'\n### {title}: {len(ts)} turns, identical {same} ({100*same/n:.0f}%)')
    print('  '+'  '.join(f'{k} {h[k]}/{b[k]}' for k in KEYS))
    return h,b,same
print('\n## human/bot totals on full-plan turns')
table(full,'all')
def pt(t): return (t['turn']+1)//2
for lo,hi_,lab in ((1,3,'player turns 1-3'),(4,6,'4-6'),(7,9,'7-9'),(10,99,'10+')):
    table([t for t in full if lo<=pt(t)<=hi_],lab)
print('\n## by deck (mover)')
for d in sorted(dk,key=lambda d:-dk[d][0]):
    ts=[t for t in full if t['g']['decks'][t['seat']]==d]
    if len(ts)>=10: table(ts,d)
print('\n## winners vs losers (mover)')
for lab,f in (('winner',lambda t:t['g']['winner']==t['seat']),('loser',lambda t:t['g']['winner']==1-t['seat'])):
    table([t for t in full if f(t)],lab)
print('\n## by rating of mover')
for lab,f in (('2200+',lambda r:r>=2200),('<2200',lambda r:r<2200)):
    table([t for t in full if (t['g']['players'][t['seat']]['rating'] or 0) and f(t['g']['players'][t['seat']]['rating'])],lab)
# ink
print('\n## ink')
both=same=honly=bonly=0; hi_c=collections.Counter(); bi_c=collections.Counter()
for t in full:
    hi_=[cs[0] for k,cs in t['human'] if k=='ink']; bi=[cs[0] for k,cs in t['bot'] if k=='ink' and cs]
    if hi_ and bi:
        both+=1; same+=hi_[0]==bi[0]
        if hi_[0]!=bi[0]: hi_c[hi_[0]]+=1; bi_c[bi[0]]+=1
    elif hi_: honly+=1
    elif bi: bonly+=1
print('both inked',both,'same card',same,'human only',honly,'bot only',bonly)
print(' human inked instead:',', '.join(f'{nm(i)} x{n}' for i,n in hi_c.most_common(8)))
print(' bot inked instead:',', '.join(f'{nm(i)} x{n}' for i,n in bi_c.most_common(8)))
# cards played differently
print('\n## card usage differences (human - bot), full turns')
for kind in ('play','quest','challenge','ability','move'):
    h=collections.Counter();b=collections.Counter()
    for t in full:
        for k,cs in t['human']:
            if {'sing':'play','shift':'play','gen_ability':'ability'}.get(k,k)==kind and cs: h[cs[0]]+=1
        for k,cs in t['bot']:
            if {'sing':'play','shift':'play','gen_ability':'ability'}.get(k,k)==kind and cs: b[cs[0]]+=1
    d={i:h[i]-b[i] for i in set(h)|set(b)}
    top=sorted(d,key=lambda i:-d[i])[:7]; bot=sorted(d,key=lambda i:d[i])[:7]
    print(kind,'| humans more:',', '.join(f'{nm(i)} {h[i]}/{b[i]}' for i in top if d[i]>0))
    print(kind,'| bot more:',', '.join(f'{nm(i)} {h[i]}/{b[i]}' for i in bot if d[i]<0))
# challenge targets
print('\n## challenge targets')
h=collections.Counter();b=collections.Counter()
for t in full:
    for k,cs in t['human']:
        if k=='challenge' and len(cs)>1: h[cs[1]]+=1
    for k,cs in t['bot']:
        if k=='challenge' and len(cs)>1: b[cs[1]]+=1
d={i:h[i]-b[i] for i in set(h)|set(b)}
print('humans more:',', '.join(f'{nm(i)} {h[i]}/{b[i]}' for i in sorted(d,key=lambda i:-d[i])[:10] if d[i]>0))
print('bot more:',', '.join(f'{nm(i)} {h[i]}/{b[i]}' for i in sorted(d,key=lambda i:d[i])[:10] if d[i]<0))
# score gaps
print('\n## search score of the human choice')
rows=[]
for t in ok:
    sc=t.get('scores') or []
    if len(sc)<2: continue
    best=max(s[2] for s in sc)
    hset=[json.dumps([k,cs[:1] if k=='sing' else cs]) for k,cs in t['human']]
    cand={}
    for s in sc:
        kk=json.dumps([s[0],s[1][:1] if s[0]=='sing' else s[1]]); cand[kk]=max(cand.get(kk,0),s[2])
    step=t.get('scored_step') or 0
    # the human's action at the scored step: first human action (after same prefix) that is a candidate
    hs=[cand[x] for x in hset if x in cand]
    endsc=cand.get(json.dumps(['end',[]]))
    if hs: hv=max(hs); how='took'
    elif endsc is not None and step>=len([x for x in t['human']]): hv=endsc; how='end'
    else: continue
    rows.append((best-hv,t,best,hv))
print('turns scored',len(rows))
for lab,f in (('all',lambda t:True),('winner',lambda t:t['g']['winner']==t['seat']),('loser',lambda t:t['g']['winner']==1-t['seat'])):
    r=[x for x in rows if f(x[1])]
    if not r: continue
    g=[x[0] for x in r]
    print(f'{lab:7} n={len(r)} mean gap {sum(g)/len(g):.3f}  gap>=0.10: {sum(x>=0.10 for x in g)} ({100*sum(x>=0.10 for x in g)/len(g):.0f}%)  gap>=0.25: {sum(x>=0.25 for x in g)}  mean best {sum(x[2] for x in r)/len(r):.2f}')
# does the bot's win estimate track results
print('\n## calibration of the search win chance (best score at turn start, mover)')
bk=collections.defaultdict(lambda:[0,0])
for gap,t,best,hv in rows:
    if t['g']['winner'] is None: continue
    b_=min(4,int(best*5)); bk[b_][0]+=1; bk[b_][1]+=t['g']['winner']==t['seat']
for b_ in sorted(bk): print(f'  {b_*20}-{b_*20+20}%: n={bk[b_][0]} mover won {100*bk[b_][1]/bk[b_][0]:.0f}%')
print('\n## biggest disagreements where the human went on to win')
big=sorted([x for x in rows if x[1]['g']['winner']==x[1]['seat']],key=lambda x:-x[0])[:14]
def fl(line): return '; '.join(k+' '+' > '.join(nm(c) if c in C else c for c in cs) for k,cs in line)
for gap,t,best,hv in big:
    print(f"- {t['game']} turn {t['turn']} seat {t['seat']} ({t['g']['decks'][t['seat']]} vs {t['g']['decks'][1-t['seat']]}) gap {gap:.2f} (best {best:.2f}, human {hv:.2f})")
    print('    human:',fl(t['human'])); print('    bot:  ',fl(t['bot']))
print('\n## biggest disagreements where the human lost')
big=sorted([x for x in rows if x[1]['g']['winner']==1-x[1]['seat']],key=lambda x:-x[0])[:8]
for gap,t,best,hv in big:
    print(f"- {t['game']} turn {t['turn']} seat {t['seat']} ({t['g']['decks'][t['seat']]} vs {t['g']['decks'][1-t['seat']]}) gap {gap:.2f} (best {best:.2f}, human {hv:.2f})")
    print('    human:',fl(t['human'])); print('    bot:  ',fl(t['bot']))
print('\n## bot passes / human passes')
for t in full:
    hc=cnt(t['human']); bc=cnt(t['bot'])
    if bc['pass'] and not hc['pass'] and hc['play']+hc['quest']+hc['challenge']>=2:
        print(f"- {t['game']} t{t['turn']} s{t['seat']} {t['g']['decks'][t['seat']]}: human {fl(t['human'])} | bot {fl(t['bot'])}")
print('\n## songs the human sang: what the bot did with the song (full turns)')
w=collections.Counter(); per=collections.defaultdict(collections.Counter)
for t in full:
    for k,cs in t['human']:
        if k!='sing': continue
        song=cs[0]; r='unused'
        for bk,bc in t['bot']:
            if bc and bc[0]==song: r={'sing':'sang','play':'paid ink','ink':'inked it'}.get(bk,bk); break
        w[r]+=1; per[nm(song)][r]+=1
print(dict(w))
for s_,c in sorted(per.items(),key=lambda x:-sum(x[1].values())): print('  ',s_,dict(c))
hp=sum(1 for t in full for k,cs in t['human'] if k=='play' and (C.get(cs[0]) or {}).get('song'))
bp=sum(1 for t in full for k,cs in t['bot'] if k=='play' and cs and (C.get(cs[0]) or {}).get('song'))
print('songs paid with ink: human',hp,'bot',bp)
print('\n## same, all turns (bot plans that stop at a draw included)')
w=collections.Counter(); per=collections.defaultdict(collections.Counter)
for t in ok:
    stopped=not any(k=='end' for k,_ in t['bot'])
    for k,cs in t['human']:
        if k!='sing': continue
        song=cs[0]; r='not reached (plan stopped)' if stopped else 'unused'
        for bk,bc in t['bot']:
            if bc and bc[0]==song: r={'sing':'sang','play':'paid ink','ink':'inked it'}.get(bk,bk); break
        w[r]+=1; per[nm(song)][r]+=1
print(dict(w))
for s_,c in sorted(per.items(),key=lambda x:-sum(x[1].values())): print('  ',s_,dict(c))
h=collections.Counter();b=collections.Counter()
for t in ok:
    h.update(cnt(t['human'])); b.update(cnt(t['bot']))
print('all ok turns',len(ok),' '.join(f'{k} {h[k]}/{b[k]}' for k in KEYS))
print('ability all turns:')
ha=collections.Counter(cs[0] for t in ok for k,cs in t['human'] if k=='ability' and cs); ba=collections.Counter(cs[0] for t in ok for k,cs in t['bot'] if k in('ability','gen_ability') and cs)
print(', '.join(f'{nm(i)} {ha[i]}/{ba[i]}' for i in sorted(set(ha)|set(ba),key=lambda i:-(ha[i]+ba[i]))[:14]))
print('\n## bot inked a song the human sang: did the human ink that turn?')
c=collections.Counter()
for t in ok:
    hsung={cs[0] for k,cs in t['human'] if k=='sing'}
    bi=[cs[0] for k,cs in t['bot'] if k=='ink' and cs]
    if bi and bi[0] in hsung:
        hi_=[cs[0] for k,cs in t['human'] if k=='ink']
        c['human inked '+('another card' if hi_ else 'nothing')]+=1
        if hi_: print('  ',t['game'],t['turn'],'human inked',nm(hi_[0]),'| bot inked',nm(bi[0]),'| bot line:',fl(t['bot'])[:200])
print(dict(c))
for n in ("Peter Pan's Shadow",'Dumbo','Hamm'):
    for cc in {id(x):x for x in C.values()}.values():
        if cc['name']==n and any(cc['id']==i for t in ok for k,cs in t['human'] if k=='ability' for i in cs[:1]): print(n,cc['id'],json.dumps(cc['abilities'])[:300])
print('\n## Retro Evolution Device turns (human used, bot full line)')
n=0
for t in ok:
    if any(k=='ability' and cs and nm(cs[0]).startswith('Retro') for k,cs in t['human']) and n<8:
        n+=1; print('-',t['game'],t['turn'],'H:',fl(t['human'])[:260]); print('    B:',fl(t['bot'])[:200],'| hand',[nm(x) for x in t['hand']])
