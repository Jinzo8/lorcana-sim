"""List the turns where the human sang a song the bot's finished plan left unused or inked.
python results/spectate-2026-12-11b/songs.py results/spectate-2026-12-11b/turns.jsonl SCRATCH/out/decisions.jsonl"""
import json,sys,os,collections
ROOT=os.getcwd(); sys.path[:0]=[os.path.join(ROOT,'tools'),ROOT]
C={}
for f in ('core_cards.json','legacy_cards.json'):
    for c in json.load(open(os.path.join(ROOT,'lorcana','data',f),encoding='utf-8'))['cards']:
        for i in [c['id']]+(c.get('alt') or []): C[i]=c
nm=lambda i:(C[i]['name'] if i in C else i)
DD=collections.defaultdict(list)
for l in open(sys.argv[2]):
    d=json.loads(l); a=d['action']
    if a['kind']!='end': DD[(d['game_id'],d['turn'],d['seat'])].append(a)
for l in open(sys.argv[1]):
    t=json.loads(l)
    if 'bot' not in t or not any(k=='end' for k,_ in t['bot']): continue
    acts=DD[(t['gid'],t['turn'],t['seat'])]
    for i,a in enumerate(acts):
        if a['kind']=='play' and a.get('singers'):
            song=t['human'][i][1][0]
            r=[bk for bk,bc in t['bot'] if bc and bc[0]==song]
            if not r or r[0]=='ink':
                fl=lambda line:'; '.join(k+' '+'>'.join(nm(c) for c in cs) for k,cs in line)
                print(t['gid'],t['turn'],t['seat'],nm(song),'bot:',r[:1] or 'unused'); print('   H:',fl(t['human'])); print('   B:',fl(t['bot'])); print('   scores:',[(s[0],[nm(c) for c in s[1]],s[2]) for s in (t.get('scores') or [])][:8],'step',t.get('scored_step'))
