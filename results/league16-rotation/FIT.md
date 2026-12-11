# Deck-rotation league: bot strength with deck strength taken out

1033 regular-season games over 6 rotations (r-off0, r-off12-partial, r-off13, r-off4, r-off7, r-off8-partial). Model: bot + deck + going first, Elo scale, 0 = average. Going first is worth +100 Elo (64% for the first player between equal sides).

Elo to win rate: +35 ~ 55%, +70 ~ 60%, +120 ~ 67%, +190 ~ 75%.

## Bots

| # | bot | rating | 95% range | W-L (pts/games) | on aggro | on combo | on control | on midrange | decks piloted (pts/games) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **MOOO-PLAN** | +61 | ± 70 | 76/128 | (5) | - | +69 ± 132 (30) | +48 ± 80 (93) | amethyst-ruby-glasgow 17/30, amethyst-steel-ccq 18/30, merida-ink-inc-5k 3/3, mickey-minnie-glasgow 19/30, princess-aggro-worlds 4/5, shere-khan-top-deck-keep 15/30 |
| 2 | **MOOO-TURNPLAN** | +56 | ± 71 | 86/130 | +79 ± 149 (30) | - | +82 ± 133 (30) | +33 ± 94 (70) | amber-amethyst-glasgow 23/30, amethyst-steel-ccq 4/6, circle-of-life-worlds 17/30, detectives-worlds 4/4, emerald-steel-mexico 22/30, merida-ink-inc-5k 16/30 |
| 3 | **MOOO-MCTS** | +44 | ± 69 | 66/129 | +70 ± 133 (30) | (4) | +72 ± 134 (30) | +41 ± 93 (65) | amber-amethyst-glasgow 4/5, amber-ruby-actions-glasgow 0/4, detectives-worlds 19/30, emerald-amethyst-red 14/30, princesses-barcelona 16/30, steelsong-barcelona 13/30 |
| 4 | **CODY-CLASSIC** | +42 | ± 69 | 66/128 | (5) | - | +72 ± 93 (63) | +11 ± 96 (60) | amethyst-steel-ccq 15/30, circle-of-life-worlds 1/3, detectives-worlds 17/30, emerald-amethyst-red 14/30, emerald-steel-mexico 3/5, shere-khan-top-deck-keep 16/30 |
| 5 | **MOOO** | +41 | ± 71 | 52/129 | - | +60 ± 139 (30) | +50 ± 133 (30) | +31 ± 94 (69) | amber-amethyst-glasgow 4/4, amber-emerald-songs-barcelona 8/30, amber-ruby-actions-glasgow 10/30, amethyst-steel-ccq 15/30, emerald-amethyst-red 13/30, steelsong-barcelona 2/5 |
| 6 | **ZACH** | +37 | ± 73 | 89/130 | -7 ± 145 (34) | - | - | +51 ± 81 (96) | amber-amethyst-glasgow 17/30, amber-emerald-songs-barcelona 3/6, amber-steel-worlds 22/30, amethyst-ruby-glasgow 24/30, mickey-minnie-glasgow 20/30, princesses-barcelona 3/4 |
| 7 | **STARSCREEN** | +33 | ± 69 | 74/130 | +10 ± 96 (60) | - | (6) | +53 ± 94 (64) | amethyst-steel-ccq 2/4, circle-of-life-worlds 3/6, detectives-worlds 19/30, emerald-steel-mexico 21/30, princess-aggro-worlds 14/30, steelsong-barcelona 15/30 |
| 8 | **MOOO-GUESS** | +30 | ± 70 | 59/130 | +35 ± 92 (66) | - | +25 ± 137 (30) | +32 ± 137 (34) | amber-emerald-songs-barcelona 9/30, amber-steel-worlds 6/6, emerald-amethyst-red 12/30, mickey-minnie-glasgow 2/4, princess-aggro-worlds 18/30, princesses-barcelona 12/30 |
| 9 | **MOOO-RACE** | -1 | ± 72 | 50/130 | +57 ± 249 (10) | +96 ± 137 (30) | -128 ± 148 (30) | +7 ± 102 (60) | amber-emerald-songs-barcelona 6/30, amber-ruby-actions-glasgow 11/30, amber-steel-worlds 2/4, mickey-minnie-glasgow 18/30, princesses-barcelona 5/6, shere-khan-top-deck-keep 8/30 |
| 10 | **ZACH-MCTS** | -7 | ± 73 | 77/129 | -23 ± 102 (60) | (6) | (3) | +9 ± 100 (60) | amber-amethyst-glasgow 24/30, amber-ruby-actions-glasgow 2/6, amber-steel-worlds 25/30, emerald-amethyst-red 0/3, emerald-steel-mexico 16/30, steelsong-barcelona 10/30 |
| 11 | **MOOO-LINES** | -18 | ± 70 | 57/129 | (3) | -150 ± 186 (30) | -41 ± 136 (30) | +34 ± 93 (66) | amber-ruby-actions-glasgow 4/30, amethyst-ruby-glasgow 24/30, amethyst-steel-ccq 12/30, circle-of-life-worlds 12/30, detectives-worlds 3/6, emerald-steel-mexico 2/3 |
| 12 | **MATT** | -27 | ± 73 | 57/129 | - | -21 ± 152 (30) | +3 ± 126 (35) | -46 ± 95 (64) | amber-amethyst-glasgow 22/30, amber-ruby-actions-glasgow 7/30, circle-of-life-worlds 15/30, emerald-amethyst-red 0/5, mickey-minnie-glasgow 12/30, steelsong-barcelona 1/4 |
| 13 | **MATT-CLASSIC** | -40 | ± 68 | 62/129 | -28 ± 78 (90) | - | (4) | -43 ± 123 (35) | amethyst-ruby-glasgow 0/5, emerald-steel-mexico 19/30, merida-ink-inc-5k 18/30, princess-aggro-worlds 14/30, princesses-barcelona 11/30, shere-khan-top-deck-keep 0/4 |
| 14 | **CODY** | -83 | ± 72 | 56/128 | -85 ± 100 (60) | - | - | -84 ± 94 (68) | amber-emerald-songs-barcelona 1/3, amber-steel-worlds 22/30, merida-ink-inc-5k 12/30, mickey-minnie-glasgow 2/5, princesses-barcelona 9/30, steelsong-barcelona 10/30 |
| 15 | **KRISTON-MCTS** | -84 | ± 70 | 64/130 | -49 ± 138 (34) | - | -117 ± 130 (36) | -86 ± 95 (60) | amber-steel-worlds 21/30, amethyst-ruby-glasgow 14/30, circle-of-life-worlds 9/30, merida-ink-inc-5k 15/30, princess-aggro-worlds 3/4, shere-khan-top-deck-keep 2/6 |
| 16 | **MOOO-MCTS-PUCT** | -86 | ± 73 | 42/128 | -155 ± 143 (30) | - | -6 ± 136 (30) | -93 ± 100 (68) | amber-emerald-songs-barcelona 4/30, amethyst-ruby-glasgow 1/3, detectives-worlds 15/30, merida-ink-inc-5k 1/5, princess-aggro-worlds 9/30, shere-khan-top-deck-keep 12/30 |

"on control" and the like: the bot's rating from only the games where it piloted a deck of that archetype, with deck strengths and the opponents' overall ratings held fixed (games in brackets; shown only from 10 games). Compare it with the bot's overall rating: a lower number means the bot does worse with that kind of deck than its overall skill predicts.

## Decks

| # | deck | archetype | strength | 95% range | pts/games | bots (pts/games) |
|---|---|---|---|---|---|---|
| 1 | **amber-steel-worlds** | aggro | +233 | ± 77 | 98/130 | CODY 22/30, KRISTON-MCTS 21/30, MOOO-GUESS 6/6, MOOO-RACE 2/4, ZACH 22/30, ZACH-MCTS 25/30 |
| 2 | **amber-amethyst-glasgow** | midrange | +159 | ± 75 | 94/129 | MATT 22/30, MOOO 4/4, MOOO-MCTS 4/5, MOOO-TURNPLAN 23/30, ZACH 17/30, ZACH-MCTS 24/30 |
| 3 | **amethyst-ruby-glasgow** | midrange | +104 | ± 71 | 80/128 | KRISTON-MCTS 14/30, MATT-CLASSIC 0/5, MOOO-LINES 24/30, MOOO-MCTS-PUCT 1/3, MOOO-PLAN 17/30, ZACH 24/30 |
| 4 | **emerald-steel-mexico** | aggro | +103 | ± 71 | 83/128 | CODY-CLASSIC 3/5, MATT-CLASSIC 19/30, MOOO-LINES 2/3, MOOO-TURNPLAN 22/30, STARSCREEN 21/30, ZACH-MCTS 16/30 |
| 5 | **detectives-worlds** | midrange | +58 | ± 69 | 77/130 | CODY-CLASSIC 17/30, MOOO-LINES 3/6, MOOO-MCTS 19/30, MOOO-MCTS-PUCT 15/30, MOOO-TURNPLAN 4/4, STARSCREEN 19/30 |
| 6 | **merida-ink-inc-5k** | midrange | +45 | ± 69 | 65/128 | CODY 12/30, KRISTON-MCTS 15/30, MATT-CLASSIC 18/30, MOOO-MCTS-PUCT 1/5, MOOO-PLAN 3/3, MOOO-TURNPLAN 16/30 |
| 7 | **mickey-minnie-glasgow** | midrange | +34 | ± 69 | 73/129 | CODY 2/5, MATT 12/30, MOOO-GUESS 2/4, MOOO-PLAN 19/30, MOOO-RACE 18/30, ZACH 20/30 |
| 8 | **princess-aggro-worlds** | aggro | -1 | ± 69 | 62/129 | KRISTON-MCTS 3/4, MATT-CLASSIC 14/30, MOOO-GUESS 18/30, MOOO-MCTS-PUCT 9/30, MOOO-PLAN 4/5, STARSCREEN 14/30 |
| 9 | **circle-of-life-worlds** | control | -30 | ± 69 | 57/129 | CODY-CLASSIC 1/3, KRISTON-MCTS 9/30, MATT 15/30, MOOO-LINES 12/30, MOOO-TURNPLAN 17/30, STARSCREEN 3/6 |
| 10 | **amethyst-steel-ccq** | midrange | -32 | ± 69 | 66/130 | CODY-CLASSIC 15/30, MOOO 15/30, MOOO-LINES 12/30, MOOO-PLAN 18/30, MOOO-TURNPLAN 4/6, STARSCREEN 2/4 |
| 11 | **princesses-barcelona** | aggro | -45 | ± 68 | 56/130 | CODY 9/30, MATT-CLASSIC 11/30, MOOO-GUESS 12/30, MOOO-MCTS 16/30, MOOO-RACE 5/6, ZACH 3/4 |
| 12 | **shere-khan-top-deck-keep** | control | -65 | ± 69 | 53/130 | CODY-CLASSIC 16/30, KRISTON-MCTS 2/6, MATT-CLASSIC 0/4, MOOO-MCTS-PUCT 12/30, MOOO-PLAN 15/30, MOOO-RACE 8/30 |
| 13 | **steelsong-barcelona** | midrange | -75 | ± 70 | 51/129 | CODY 10/30, MATT 1/4, MOOO 2/5, MOOO-MCTS 13/30, STARSCREEN 15/30, ZACH-MCTS 10/30 |
| 14 | **emerald-amethyst-red** | control | -94 | ± 70 | 53/128 | CODY-CLASSIC 14/30, MATT 0/5, MOOO 13/30, MOOO-GUESS 12/30, MOOO-MCTS 14/30, ZACH-MCTS 0/3 |
| 15 | **amber-ruby-actions-glasgow** | combo | -188 | ± 74 | 34/130 | MATT 7/30, MOOO 10/30, MOOO-LINES 4/30, MOOO-MCTS 0/4, MOOO-RACE 11/30, ZACH-MCTS 2/6 |
| 16 | **amber-emerald-songs-barcelona** | midrange | -207 | ± 76 | 31/129 | CODY 1/3, MOOO 8/30, MOOO-GUESS 9/30, MOOO-MCTS-PUCT 4/30, MOOO-RACE 6/30, ZACH 3/6 |

## Archetypes

| archetype | decks | mean deck strength |
|---|---|---|
| aggro | 4 | +73 |
| combo | 1 | -188 |
| control | 3 | -63 |
| midrange | 8 | +11 |

Spread (standard deviation, Elo): bots 50, decks 114. Share of the rating spread from the deck: 84%.

