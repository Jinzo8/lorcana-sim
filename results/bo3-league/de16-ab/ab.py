import json,sys
who=sys.argv[1]
def load(v):
    R={}
    for l in open(f'/tmp/ab/{who}-{v}.jsonl'):
        g=json.loads(l); i=g['players'].index(who)
        R[g['seed']]=(g['winner']==who, g['moves'][i]['quest'], g['lore'][i], g['players'][1-i])
    return R
A=load('A'); B=load(sys.argv[2] if len(sys.argv)>2 else 'B')
for v,R in (('A',A),('B',B)):
    n=len(R); w=sum(x[0] for x in R.values()); q=sum(x[1] for x in R.values())/n; z=sum(1 for x in R.values() if x[1]==0)
    print(f"{v}: games {n} won {w} ({100*w/n:.0f}%) quests/game {q:.1f} zero-quest games {z}")
common=set(A)&set(B); same=sum(1 for s in common if A[s]==B[s])
flip=[(s,A[s][3],A[s][0],B[s][0]) for s in common if A[s][0]!=B[s][0]]
print('paired games', len(common), 'identical', same, 'win flips A->B', sum(1 for f in flip if f[3])-sum(1 for f in flip if f[2]))
