"""One summary per er_audit file (rust/src/bin/er_audit.rs): win rate, how often the three combo pieces are held, the line
is payable and The Leviathan lands, by own turn.   python tools/er_audit_show.py FILE.jsonl ..."""
import sys, json, collections, math
def show(path):
    G=[json.loads(l) for l in open(path)]
    n=len(G); w=sum(g['win'] for g in G)/n
    def frac(f): return sum(1 for g in G if f(g))/n
    def by(t,key): return frac(lambda g: 0<g[key]<=t)
    L=[g for g in G if g['lev']>0]; NL=[g for g in G if g['lev']<=0]
    wr=lambda gs: (sum(g['win'] for g in gs)/len(gs) if gs else float('nan'))
    C=[g for g in G if g['castable']>0]
    missed=[g for g in C if g['lev']<0 or g['lev']>g['castable']]
    print(f"{path.split('/')[-1]:34s} n={n} win {100*w:.1f}% | held by T7 {100*by(7,'held'):.0f}% T9 {100*by(9,'held'):.0f}% ever {100*frac(lambda g:g['held']>0):.0f}% | castable by T7 {100*by(7,'castable'):.0f}% T9 {100*by(9,'castable'):.0f}% ever {100*len(C)/n:.0f}% | landed by T7 {100*by(7,'lev'):.0f}% T9 {100*by(9,'lev'):.0f}% ever {100*len(L)/n:.0f}%")
    print(f"{'':34s} win if landed {100*wr(L):.0f}% ({len(L)}), if not {100*wr(NL):.0f}% ({len(NL)}) | castable but not cast that turn {len(missed)}/{len(C)} | avg kills on landing {sum(g['lev_kills'] for g in L)/max(1,len(L)):.1f} | games inking Olaf {100*frac(lambda g:any(x.startswith('Olaf') for x in g['inked'])):.0f}% Device {100*frac(lambda g:any(x.startswith('Retro') for x in g['inked'])):.0f}% | avg game length {sum(g['turns'] for g in G)/n:.1f} hero turns, lost by T7 {100*frac(lambda g:g['win']==0 and g['turns']<=7):.0f}%")
for p in sys.argv[1:]: show(p)
