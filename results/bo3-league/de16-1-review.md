# de16-1 game review: bugs, logic problems, STARSCREEN's missing quests

All 77 de16-1 games were replayed with `bo3_league --entries entries-de16.json --replay A,B,SEED,FIRST` (new:
one game with a readable move log; `LORCANA_SEARCH_LOG=1` also prints each searched decision's candidates and
scores). Every replay matched the original game's final lore exactly.

## Rules engine: nothing found
Checked every move in the 77 logs for plays costing more than the printed ink left (136; every one checked traced to
a discount: Shift, Grandmother Willow, Akood et Emuti, Underdog, Olaf, Pudge, an item), challenges on ready
characters (26: locations, or Shere Khan Khan Industries CEO's "can challenge ready characters"), challenges by
just-played characters (22: Rush from Sven, Demona Imperious Spellcaster or Mulan Martial Arts Master), and
characters left on the board with no willpower (0).

## Losing challenges: rare
Challenges where the attacker dies and the target lives (counting Challenger, Resist, Reckless, Dale's Spike Suit):
22 of 694. 4 of them are ZACH-M1 ganging up three characters on a Bodyguard Lionheart (4/7) at 1-16 lore down, which
is a real plan. The rest are scattered across bots, one or two each.

## STARSCREEN-F1's missing quests
- It's the deck and matchup, not STARSCREEN. Re-playing the same 8 Circle of Life vs Detectives deals (vs MATT-F4)
  with every roster bot, including no-search CODY, MOOO and MATT, gives the same 0-quest games in 2-3 of 8.
  Circle of Life spends its characters on singing (Akood et Emuti, To Wither a Flower), challenging and Chernabog
  instead of questing, while Detectives goes wide and races.
- In the search, two things showed up:
  1. **Quests often aren't candidates.** The search tries only the move model's top 6 moves. At T9 of game 8000040,
     Ariel could quest for 2 at 0-3 down, but no quest was in the 6, so it ended the turn. With a quest added, the
     search still preferred ending (end 0.28, quest 0.13): its rollouts think holding Ariel ready is better.
  2. **The search often can't tell moves apart.** In 37% of STARSCREEN-F1's searched decisions (126 of 342) every
     candidate scored within 1%, because the value model already called the game (near 0% or near 100%). The
     pick then falls back to the move model's ranking.

## Two opt-in fixes, paired A/B (each bot's 15 opponents, 2 Bo3 rounds, seed 900000, same deals)
| Change | Bot | Games won before -> after | Zero-quest games | Paired games changed |
|---|---|---|---|---|
| `quest_cand=true` (always search the best quest) | STARSCREEN-F1 | 33/71 -> 31/70 | 15 -> 15 | 11 of 70 |
| `quest_cand=true` | MOOO-F2 | 33/79 -> 37/76 | 7 -> 7 | 15 of 76 |
| `leaf_tie=0.01` (break near-0/100% ties by leaf win logit) | STARSCREEN-F1 | 33/71 -> 37/72 | 15 -> 11 | 19 of 71 |
| `leaf_tie=0.01` | MOOO-F2 | 33/79 -> 33/80 | 7 -> 8 | 14 of 79 |

None of these is a clear gain: the differences are a few games in ~75, within noise. Both stay off by default.
`leaf_tie` on STARSCREEN-F1 is the most promising (+4 games, 4 fewer zero-quest games) and is worth a larger run.
Files: de16-ab/ (games and the scripts used).
