"""Sim matchup win rates (overall, going first / second) next to duels.ink human matchups, plus per-deck pace.
Usage: python tools/aggro_gap_report.py out.jsonl (gunzip first)"""
import json,sys
from collections import defaultdict
hm=json.load(open('lorcana/data/duels_matchups.json'))
mp={'amber-steel-worlds':'Rockstar Aggro','princess-aggro-worlds':'Princess Aggro','circle-of-life-worlds':'Circle of Life','emerald-amethyst-red':'Retro Device','detectives-worlds':'Detectives'}
R=[json.loads(l) for l in open(sys.argv[1])]
P=defaultdict(lambda:[0,0,0,0]) # wins, n, firstwins, firstn (for deck a)
T=defaultdict(list)
st=defaultdict(lambda: defaultdict(list))
for r in R:
    da,db,k,first=r['id'].split('|'); first=int(first)
    for side,(d,o) in enumerate(((da,db),(db,da))):
        w=1.0 if r['winner']==side else (0.5 if r['winner'] is None else 0.0)
        p=P[(d,o)]; p[0]+=w; p[1]+=1
        if first==side: p[2]+=w; p[3]+=1
        ts=r['turn_stats'][side]
        # lore quested by own turn 4,5,6 ; challenges per turn; unspent ink
        cum=0
        for t,(q,c,ch,ink) in enumerate(ts[:8]):
            cum+=q; st[d][f'lore_by_t{t+1}'].append(cum)
        st[d]['challenges'].append(sum(x[1] for x in ts)); st[d]['chars'].append(sum(x[2] for x in ts)); st[d]['turns'].append(len(ts))
        st[d]['unspent_t1_6'].append(sum(x[3] for x in ts[:6]))
        st[d]['win']+= [w]
print("| matchup | sim win% (games) | when first / second | humans |")
for (a,b),(w,n,fw,fn) in sorted(P.items()):
    if mp[a]<mp[b]: continue
    k=f"{mp[a]}|{mp[b]}"; k2=f"{mp[b]}|{mp[a]}"
    if k in hm['archetype_matchups']: hw,hn=hm['archetype_matchups'][k]; h=hw/hn
    else: hw,hn=hm['archetype_matchups'][k2]; h=1-hw/hn
    print(f"| {a} v {b} | {100*w/n:.0f}% ({n}) | {100*fw/fn:.0f} / {100*(w-fw)/(n-fn):.0f} | {100*h:.0f}% |")
print()
import statistics as S
print("| deck | win% | lore quested by own turn 3/4/5/6 | challenges/game | chars/game | ink unspent t1-6 | turns |")
for d,s in st.items():
    print(f"| {d} | {100*S.mean(s['win']):.0f} | {S.mean(s['lore_by_t3']):.1f}/{S.mean(s['lore_by_t4']):.1f}/{S.mean(s['lore_by_t5']):.1f}/{S.mean(s['lore_by_t6']):.1f} | {S.mean(s['challenges']):.1f} | {S.mean(s['chars']):.1f} | {S.mean(s['unspent_t1_6']):.1f} | {S.mean(s['turns']):.1f} |")
for d,(w,n) in hm['archetype_overall_non_mirror'].items(): pass
