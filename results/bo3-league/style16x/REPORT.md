# style16x: the 16-bot style field, 5 double-elim runs (2026-12-11)

Field: `entries-style16.json` (same file as the single run in thread "Run 16-bot style tournament", seed 850000).
One Bo3 per match, `bo3_league --double-elim`, seeds 860000, 870000, 880000, 890000, 900000, cloud, ~18-25 min each (all 5 in parallel on 4 threads).
Bracket seeding follows file order, so every run uses the same bracket; only the deals change. DEVEN exists only as a Python bot, so it is not in the Rust field.

## Champions
| run | seed | champion | runner-up |
|---|---|---|---|
| 1 | 860000 | MATT-COMBOPLAN | MATT |
| 2 | 870000 | MATT | ZACH-MCTS |
| 3 | 880000 | ZACH | MATT-COMBOPLAN |
| 4 | 890000 | ZACH-RACE | ZACH |
| 5 | 900000 | MATT | STARSCREEN |

## Aggregate (place ties use the midpoint, e.g. 5-6 = 5.5)
```
entry                deck                     titles avgplace places          match W-L  game W-L
MATT                 amber-amethyst-glasgow       2    4.00  2,1,10.5,5.5,1    17-6      38-21 
MATT-COMBOPLAN       amber-amethyst-glasgow       1    4.30  1,5.5,2,5.5,7.5   22-9      50-33 
ZACH                 amber-steel-worlds           1    5.00  4,7.5,1,2,10.5    18-9      40-29 
KRISTON              emerald-steel-mexico         0    5.50  10.5,3,5.5,3,5.5  12-10     31-27 
ZACH-MCTS            amber-steel-worlds           0    6.50  10.5,2,5.5,10.5,4  14-10     34-31 
CODY                 princess-aggro-worlds        0    7.90  14.5,10.5,4,7.5,3  10-10     24-26 
STARSCREEN-LEAFTIE   amethyst-steel-ccq           0    8.20  5.5,14.5,3,10.5,7.5   8-10     19-23 
KRISTON-LEAFDEEP     emerald-amethyst-red         0    8.20  10.5,5.5,10.5,4,10.5   8-10     19-25 
MOOO                 detectives-worlds            0    9.60  7.5,4,14.5,7.5,14.5   8-10     24-22 
CODY-LINES           princess-aggro-worlds        0    9.70  5.5,7.5,10.5,14.5,10.5   7-10     19-22 
STARSCREEN           amethyst-steel-ccq           0   10.40  10.5,10.5,14.5,14.5,2   7-10     19-23 
ZACH-RACE            amethyst-ruby-glasgow        1   10.40  7.5,14.5,14.5,1,14.5   7-9      20-21 
CODY-INKREACH        amethyst-ruby-glasgow        0   11.10  14.5,10.5,10.5,14.5,5.5   4-10     17-21 
KRISTON-LEAFFUND     emerald-steel-mexico         0   11.40  3,14.5,14.5,10.5,14.5   4-10     12-21 
MOOO-QUESTCAND       emerald-amethyst-red         0   11.50  14.5,10.5,7.5,10.5,14.5   4-10     11-22 
MOOO-PLAN            detectives-worlds            0   12.30  14.5,14.5,7.5,14.5,10.5   3-10     12-22 
```

## Opt-in tools vs the same bot on the same deck
| tool | entry avg place | base avg place | head-to-head (matches) | read |
|---|---|---|---|---|
| leaf_tie=0.01 (STARSCREEN) | 8.2 | 10.4 | base 2-1 | slight help on placing, lost the mirror |
| plan +assemble/combo (MATT) | 4.3 | 4.0 | tool 3-2 (games 7-6) | even; both MATTs top 2 |
| algo=mcts 100 (ZACH) | 6.5 | 5.0 | base 2-0 | slight hurt |
| lines=true (CODY) | 9.7 | 7.9 | tool 1-0 | slight hurt on placing |
| leaf_fund=0.15 (KRISTON) | 11.4 | 5.5 | tool 1-0 | hurt (9 of 21 games) |
| plan race/stabilize/develop (MOOO) | 12.3 | 9.6 | tool 2-1 | hurt on placing, won the mirror |

No same-deck baseline: ZACH-RACE (Am/Ruby, 1 title, avg 10.4), KRISTON-LEAFDEEP (E/A RED, 8.2), MOOO-QUESTCAND (E/A RED, 11.5), CODY-INKREACH (Am/Ruby, 11.1).

Caution: each entry plays ~4 matches a run, so a placing gap under ~3 places is noise. Deck still dominates: Amber/Amethyst (both MATTs) and Amber/Steel (both ZACHs) took 4 of the 5 titles; the other went to ZACH-RACE on Amethyst/Ruby.
