# style16-1: 16-bot style tournament (2026-12-11)

Double elimination, each match one Bo3. Seed 850000, `bo3_league --double-elim --entries results/bo3-league/entries-style16.json --seed 850000`, main 2ecc650, 355 s in the cloud (4 threads).

Field: the six roster bots at their defaults (ZACH, STARSCREEN, MATT, CODY; KRISTON and MOOO with `+search`), plus 10 variants that each turn on one opt-in tool. There is no "Deven" bot on the roster. Each base bot shares a proven deck with one of its variants. The last two decks hold two extra variants each.

| Place | Entry | Tool | Deck | Games |
|---|---|---|---|---|
| 1 | KRISTON | base | emerald-steel-mexico | 10-3 |
| 2 | MATT | base | amber-amethyst-glasgow | 10-6 |
| 3 | MATT-COMBOPLAN | plan + assemble/combo goals | amber-amethyst-glasgow | 11-7 |
| 4 | CODY-INKREACH | ink_reach | amethyst-ruby-glasgow | 10-7 |
| 5-6 | STARSCREEN-LEAFTIE | leaf_tie=0.01 | amethyst-steel-ccq | 5-4 |
| 5-6 | ZACH-MCTS | algo=mcts, iters=100 | amber-steel-worlds | 5-5 |
| 7-8 | CODY | base | princess-aggro-worlds | 5-6 |
| 7-8 | MOOO | base | detectives-worlds | 5-4 |
| 9-12 | ZACH-RACE | race=true | amethyst-ruby-glasgow | 3-5 |
| 9-12 | KRISTON-LEAFDEEP | leaf_deep=0.05 | emerald-amethyst-red | 3-5 |
| 9-12 | STARSCREEN | base | amethyst-steel-ccq | 3-4 |
| 9-12 | KRISTON-LEAFFUND | leaf_fund=0.15 | emerald-steel-mexico | 4-4 |
| 13-16 | ZACH | base | amber-steel-worlds | 2-4 |
| 13-16 | MOOO-PLAN | plan=race/stabilize/develop | detectives-worlds | 0-4 |
| 13-16 | MOOO-QUESTCAND | quest_cand | emerald-amethyst-red | 0-4 |
| 13-16 | CODY-LINES | lines=true | princess-aggro-worlds | 0-4 |

Same-deck base vs variant, by placing: variant ahead for ZACH-MCTS, STARSCREEN-LEAFTIE. Base ahead for KRISTON, MOOO, CODY, MATT (MATT beat MATT-COMBOPLAN 2-1 in the losers' final). Decks by games: Emerald/Steel 14-7, Amber/Amethyst 21-13, Amethyst/Ruby 13-12, Am/Steel 8-8, Amber/Steel 7-9, Detectives 5-8, Princess 5-10, RED 3-9. One bracket is 76 games: every tool read here is noise-level.

# style16-swap: same bots, decks rotated one step (seed 850000)

`entries-style16-swap.json`: each base/variant pair moved to the next deck in the list (pairs still share a deck). 311 s.

Placings: 1 ZACH-RACE (Amber/Steel, 10-4), 2 STARSCREEN-LEAFTIE (Emerald/Steel, 9-5), 3 MOOO-QUESTCAND (Amethyst/Ruby, 11-6), 4 STARSCREEN (Emerald/Steel), 5-6 CODY, MOOO-PLAN, 7-8 CODY-LINES, CODY-INKREACH, 9-12 ZACH-MCTS, MOOO, MATT-COMBOPLAN, KRISTON, 13-16 ZACH, MATT, KRISTON-LEAFDEEP, KRISTON-LEAFFUND.

Decks by games: Amber/Steel 16-9, Emerald/Steel 17-11, Amethyst/Ruby 13-10, Amber/Amethyst 9-8, RED 9-12, Am/Steel 5-8, Detectives 4-8, Princess 2-9.

Across both runs, variant vs its base on the same deck: leaf_tie (STARSCREEN) and MCTS (ZACH) ahead both times; KRISTON's leaf_fund behind both times; plan goals (MOOO), combo goals (MATT), lines (CODY) flipped between runs. Emerald/Steel strong and Princess, Detectives weak under every bot that played them.
