# SEGHER's set-up lines in the overlay's bot (2026-12-11)

Question: does adding SEGHER's turn lines (`lines=true`, bot/lines.rs) to the overlay's search improve its play on control decks?

- Base: `overlay:mooo+turnplan+search:sims=100` (planner + longer thinking, the overlay setting Hayden picked).
- Lines: `overlay:mooo+turnplan+search:sims=100,lines=true` (sims=100 already covers the 96 rollouts lines need).
- Overlay pilots Circle of Life, Emerald/Amethyst, Emerald/Ruby (Portugal) vs Amber/Steel, Princess, Emerald/Steel, Detectives
  played by mooo+search. Each deal both seats and both play/draw; same deals and seeds for both arms (paired).
  Two batches, seeds 950000 and 960000, 144 games each per arm (generator below). rust/target/release/overlay_bench at commit 4176a95.

| Slice | Games | Base | Lines | Paired diff (1 SE) |
| --- | --- | --- | --- | --- |
| All | 288 | 24.7% | 28.8% | +4.2 ± 2.5 |
| Batch 1 | 144 | 25.0% | 27.8% | +2.8 ± 3.5 |
| Batch 2 | 144 | 24.3% | 29.9% | +5.6 ± 3.7 |
| Circle of Life | 96 | 25.0% | 32.3% | +7.3 ± 4.7 |
| Emerald/Amethyst | 96 | 24.0% | 30.2% | +6.2 ± 5.1 |
| Emerald/Ruby | 96 | 25.0% | 24.0% | -1.0 ± 3.1 |
| vs Amber/Steel | 72 | 31.9% | 36.1% | +4.2 ± 4.6 |
| vs Princess | 72 | 20.8% | 27.8% | +6.9 ± 4.6 |
| vs Emerald/Steel | 72 | 27.8% | 30.6% | +2.8 ± 5.9 |
| vs Detectives | 72 | 18.1% | 20.8% | +2.8 ± 5.2 |

95% interval on the overall gain: +4.2 ± 4.9 (about 1.7 SE, so likely positive but not proven).

Thinking time (40 spectated main-phase states, full advice with plan_steps 12, non-LTO build, one core):
mooo+search mean 0.31 s (p90 0.98, max 3.1); planner sims=100 mean 0.84 s (p90 2.0, max 9.2); + lines mean 0.86 s (p90 2.0, max 9.4).
In whole games the lines arm used ~12% more wall time (421 s vs 375 s for 144 games on 4 threads).


Hayden (2026-12-11) made this the overlay default (rust/src/overlay/mod.rs DEFAULT_BOT, advisor/advise.py ADVISE_BOT).
`LORCANA_ADVISE_BOT=mooo+turnplan+search:sims=100` gives the setting without lines.

Job generator (`python gen.py HERO OPP 3 SEED | overlay_bench --threads 4`):

```python
import json,sys
hero,opp,n,base=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])
ctrl=['circle-of-life-worlds','emerald-amethyst-red','emerald-ruby-portugal']
field=['amber-steel-worlds','princess-aggro-worlds','emerald-steel-mexico','detectives-worlds']
i=0
for c in ctrl:
  for f in field:
    for k in range(n):
      s=base+i*1000+k
      for seat in (0,1):
        for first in (0,1):
          decks=[c,f] if seat==0 else [f,c]; bots=[hero,opp] if seat==0 else [opp,hero]
          print(json.dumps({"id":f"{c}|{f}|{k}|{first}|{seat}","bots":bots,"pol_seeds":[s,s+7],"decks":decks,"seed":s,"first":first}))
    i+=1
```
