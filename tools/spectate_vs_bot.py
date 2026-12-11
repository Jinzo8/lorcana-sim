"""Replay spectated human turns through a search bot and record both lines (2026-12-10 analysis).

python tools/spectate_vs_bot.py --decisions data/human/decisions.jsonl --games data/human/games.jsonl \
    --bot mooo+search --out results/spectate-2026-12-10/turns.jsonl

For each spectated turn (decisions written by tools/human_games.py), the mover's hidden hand is rebuilt as the cards
they played, shifted, sang or inked that turn (as in human_policy2.py --partial-hands), and rust `advise` plans the
whole turn from the turn's first position. Writes one line per turn: the human's moves and the bot's plan, card ids
in place of uids. Needs the advise binary at $ADVISE (default /tmp/tgt/release/advise), which prints "ids".
Resumable: turns already in --out are skipped.
"""
import argparse
import json,sys,copy,subprocess,collections,os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0]=[os.path.join(ROOT,'tools'),ROOT]
from human_games import canon
ap=argparse.ArgumentParser()
ap.add_argument('--decisions',default='data/human/decisions.jsonl')
ap.add_argument('--games',default='data/human/games.jsonl')
ap.add_argument('--bot',default='mooo+search')
ap.add_argument('--out',required=True)
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--timeout',type=int,default=40)
ap.add_argument('--full-hand',action='store_true',
    help='own games (replays seen from your seat): replay only your turns, with your real hand from the position')
ap.add_argument('--no-ability-discards',action='store_true',
    help="don't add the cards discarded from hand to pay for an ability (Angel - Experiment 624's GOOD AIM: \"choose "
         "and discard a card to ...\"). By default they go in the partial hand, read from the next turn's discard, "
         "since a hand of only the played and inked cards often leaves the bot nothing to discard")
ap.add_argument('--human-ink',action='store_true',
    help='the bot may ink only the card the human inked that turn (nothing when they inked nothing). The partial '
         'hand holds only cards the human used, so any other ink spends a card they played')
ap.add_argument('--scores',action='store_true',
    help="also write the search's win chance for each candidate at the scored step (scores, scored_step, how)")
ap.add_argument('--free-plays',action='store_true',
    help='also put in the hand the characters that entered play that turn without a logged play (played for free '
         'by an effect such as Retro Evolution Device), read from the next turn\'s first position')
A=ap.parse_args(); BOT=A.bot; OUT=A.out
ADVISE=os.environ.get('ADVISE','/tmp/tgt/release/advise')
POV='replay' if A.full_hand else 'spectate'
spec={json.loads(l)['game_id'] for l in open(A.games) if json.loads(l)['pov']==POV}
dec=[json.loads(l) for l in open(A.decisions)]
dec=[d for d in dec if d['game_id'] in spec]
groups=[];cur=None;groups_by={}
for d in dec:
    k=(d['game_id'],d['turn'],d['seat'])
    if cur is None or cur[0]!=k: cur=(k,[]); groups.append(cur)
    cur[1].append(d)
for k,ds in groups: groups_by[k]=ds
# the group logged right after each one, same game (its first position is this turn's end; duels.ink's turn numbers
# don't always step one seat to the other in log order)
next_group={k:(groups[i+1][1] if i+1<len(groups) and groups[i+1][0][0]==k[0] else None) for i,(k,_) in enumerate(groups)}
import re
CARD_TEXT={}
for f in ('core_cards.json','legacy_cards.json'):
    for c in json.load(open(os.path.join(ROOT,'lorcana','data',f),encoding='utf-8'))['cards']:
        t=' '.join(x if isinstance(x,str) else json.dumps(x) for x in (c.get('abilities') or []))
        for i in [c['id']]+(c.get('alt') or []): CARD_TEXT[i]=t
DISCARD_COST=re.compile(r'discard (a|one) cards? to ',re.I)
def ability_discards(st,seat,acts,nxt):
    """Cards that went from hand to the discard to pay for this turn's abilities (at most one per such ability):
    new discard ids by the next logged turn's first position, less the actions played and the cards that left play."""
    k=sum(1 for a in acts if a['kind']=='ability' and a['cards'] and DISCARD_COST.search(CARD_TEXT.get(canon(a['cards'][0]),'')))
    if not k or not nxt: return []
    me0=st['players'][seat]; me1=nxt[0]['state']['players'][seat]
    new=collections.Counter(me1['discard'])-collections.Counter(me0['discard'])
    played=collections.Counter(a['cards'][0] for a in acts if a['kind'] in ('play','sing','shift') and a['cards'])
    gone=collections.Counter(c['id'] for c in me0['play'])-collections.Counter(c['id'] for c in me1['play'])
    left=new-played-gone
    return list(left.elements())[:k]
done=set()
import os
if os.path.exists(OUT):
    for l in open(OUT):
        r=json.loads(l); done.add((r.get('gid') or r['game'],r['turn'],r['seat']))
out=open(OUT,'a')
def ask(req):
    try:
        r=subprocess.run([ADVISE],input=json.dumps(req)+'\n',capture_output=True,text=True,timeout=A.timeout)
        return json.loads(r.stdout.splitlines()[0])
    except Exception as e: return {'error':'timeout/'+type(e).__name__}
jobs=[]
for (gid,turn,seat),ds in groups:
    if (gid,turn,seat) in done or (gid[:8],turn,seat) in done: continue
    acts=[d['action'] for d in ds if d['action']['kind']!='end']
    if not acts: continue
    st=copy.deepcopy(ds[0]['state'])
    if st.get('active')!=seat: continue
    hand=[a['cards'][0] for a in acts if a['kind'] in ('play','shift','ink','sing') and a['cards']]
    free=[]
    nxt=groups_by.get((gid,turn+1,1-seat))
    if A.free_plays and nxt:
        before={c.get('ref') for c in st['players'][seat]['play']}
        logged={r for a in acts for r in (a.get('refs') or [])[:1]}
        free=[c['id'] for c in nxt[0]['state']['players'][seat]['play']
              if c.get('ref') and c['ref'] not in before and c['ref'] not in logged]
        hand+=free
    if not A.no_ability_discards and not A.full_hand:
        hand+=ability_discards(st,seat,acts,next_group.get((gid,turn,seat)))
    if A.full_hand:
        if st.get('me')!=seat or not isinstance(st['players'][seat].get('hand'),list): continue
        hand=[c['id'] for c in st['players'][seat]['hand']]
    else:
        st['me']=seat
        st['players'][seat]['hand']=[{'id':c} for c in hand]
        st['players'][seat].pop('hand_count',None)
    req={'state':st,'bot':BOT,'seed':1,'plan_steps':25}
    if A.human_ink: req['ink_allow']=[canon(a['cards'][0]) for a in acts if a['kind']=='ink' and a['cards']][:1]
    jobs.append((gid,turn,seat,acts,hand,req))
from concurrent.futures import ThreadPoolExecutor
ex=ThreadPoolExecutor(A.threads)
futs=[(j,ex.submit(ask,j[5])) for j in jobs]
for (gid,turn,seat,acts,hand,req),f in futs:
    r=f.result()
    rec={'game':gid[:8],'gid':gid,'complete':any(d['action']['kind']=='end' for d in groups_by[(gid,turn,seat)]),'turn':turn,'seat':seat,'human':[(a['kind'],[canon(c) for c in a['cards']]) for a in acts],'hand':hand}
    if 'error' in r: rec['error']=r['error']
    else:
        ids=r['ids']; bp=[]
        for s in r['plan']:
            w=s.split(); kind=w[0]; cs=[]
            for x in w[1:]:
                for y in x.split(','):
                    if y.isdigit() and int(y)<len(ids): cs.append(canon(ids[int(y)]))
                    elif not y.isdigit(): cs.append(y)
            bp.append((kind,cs))
        rec['bot']=bp; rec['ms']=r.get('ms')
        if A.scores:
            sc=[]
            for t,v,n in r.get('scores') or []:
                w=t.split(); cs=[]
                for x in w[1:]:
                    for y in x.split(','):
                        if y.isdigit() and int(y)<len(ids): cs.append(canon(ids[int(y)]))
                        elif not y.isdigit(): cs.append(y)
                sc.append((w[0],cs,round(v,3),n))
            rec['scores']=sc; rec['scored_step']=r.get('scored_step'); rec['how']=r.get('how')
    out.write(json.dumps(rec)+'\n'); out.flush()
    print(rec['game'],turn,seat,rec.get('error') or len(rec['bot']), rec.get('ms'),file=sys.stderr)
