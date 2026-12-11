"""Control (Circle of Life, Emerald/Amethyst) vs aggro (Amber/Steel, Princess): quests, challenges, characters and
unspent ink over the first five turns of each side, mulligans, final lore. Usage: python tools/aggro_gap_race.py out.jsonl"""
import json,sys,statistics as S
from collections import defaultdict
R=[json.loads(l) for l in open(sys.argv[1])]
ctrl={'circle-of-life-worlds','emerald-amethyst-red'}; agg={'amber-steel-worlds','princess-aggro-worlds'}
X=defaultdict(list)
for r in R:
    da,db,k,first=r['id'].split('|')
    for side,(d,o) in enumerate(((da,db),(db,da))):
        if d in ctrl and o in agg:
            me=r['turn_stats'][side]; op=r['turn_stats'][1-side]
            w=r['winner']==side
            X['win'].append(w)
            X['my_ch_t1_5'].append(sum(x[1] for x in me[:5])); X['op_ch_t1_5'].append(sum(x[1] for x in op[:5]))
            X['my_chars_t1_5'].append(sum(x[2] for x in me[:5])); X['op_chars_t1_5'].append(sum(x[2] for x in op[:5]))
            X['my_q_t1_5'].append(sum(x[0] for x in me[:5])); X['op_q_t1_5'].append(sum(x[0] for x in op[:5]))
            X['my_unspent_t1_5'].append(sum(x[3] for x in me[:5])); X['op_unspent_t1_5'].append(sum(x[3] for x in op[:5]))
            X['mull'].append(r['mull'][side]); X['op_mull'].append(r['mull'][1-side])
            X['my_lore_end'].append(r['lore'][side]); X['op_lore_end'].append(r['lore'][1-side])
for k,v in X.items(): print(k, round(S.mean(v),2))
