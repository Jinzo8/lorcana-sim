import json,sys,collections
for f in sys.argv[1:]:
    G=[json.loads(l) for l in open(f)]
    st=collections.defaultdict(lambda: collections.Counter())
    erw=erg=0;mir=0
    for g in G:
        for i,p in enumerate(g['players']):
            m=g['moves'][i];c=st[p];er='emerald-ruby' in g['decks'][i]
            c['g']+=1;c['w']+=g['winner']==p;c['q']+=m['quest'];c['lore']+=g['lore'][i]
            L=len(m['levi_turns'])>0;c['levi']+=L;c['leviw']+=(L and g['winner']==p)
            c['wither_mal']+=m['wither_after_malicious'];c['red']+=m['red'];c['chal']+=m['challenge']
            c['q0']+=m['quest']==0
        ers=['emerald-ruby' in d for d in g['decks']]
        if ers[0]!=ers[1]:
            erg+=1;erw+=ers[g['players'].index(g['winner'])] if g['winner'] in g['players'] else 0
        elif ers[0]: mir+=1
    print(f, len(G),'games; E/R vs other: E/R won',erw,'of',erg,'; E/R mirrors',mir)
    for p,c in sorted(st.items()):
        g=c['g'];print(f"  {p:15} {c['w']:2}-{g-c['w']:2}  quests/g {c['q']/g:4.1f}  lore/g {c['lore']/g:4.1f}  0-quest games {c['q0']}  levi landed {c['levi']} (won {c['leviw']})  wither>mal {c['wither_mal']}  RED {c['red']/g:.1f}/g  chal/g {c['chal']/g:.1f}")
