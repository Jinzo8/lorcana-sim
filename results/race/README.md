# Lore race and lethal calculator (rust/src/bot/race.rs), 2026-12-10

Opt-in layer for any bot; nothing changes by default.

## Probe (race_probe, MOOO vs MOOO, 120 games, seed 1)

- 8,666 decisions. Quest-only lethal (hard rules) found a win 293 times, find_lethal 303 times. Turns where only
  find_lethal saw a win: 5, and the bot won all 5 games anyway.
- Cost: find_lethal 0.48 ms per decision on average (max 26 ms); lethal_quest 4 us.
- Race clock margin at turn start (half-turns ahead) -> games won: -1: 42.5%, +1: 62.7%, +3: 79.5%, +5: 86.5%.
  About as informative as the raw lore lead; usable as a feature.

## Plain bots (search_league, seed 5001, 2,000 games per opponent vs CODY / MATT / MOOO)

| Player | vs CODY | vs MATT | vs MOOO |
|---|---|---|---|
| mooo | 58.5 | 53.8 | 50.0 |
| mooo-lethal (finder only) | 58.4 | 53.9 | 50.1 |
| mooo-race@0.5 | 57.9 | 53.4 | 50.3 |
| mooo-race@1 | 56.3 | 52.3 | 50.0 |
| mooo-race@2 | 55.6 | 51.1 | 48.8 |
| race@1, only "quest when ahead" | 56.6 | 52.3 | 50.0 |
| race@1, only "hit questers when behind" | 58.4 | 54.1 | 49.9 |

The nudge's "quest when ahead" half costs points; the d1 move model already races well. Nudge off by default.

## Search (mooo+search defaults, seed 7001, 192 games per opponent)

| Player | vs CODY | vs MATT | vs MOOO | All (576) |
|---|---|---|---|---|
| mooo+search | 67.7 | 66.1 | 65.6 | 66.5 |
| mooo+search:race=true (root lethal + leaf override) | 68.8 | 65.6 | 65.1 | 66.5 |

No measurable gain (383 wins each way), and no measurable cost in time.

## Reading

The existing hard rules (quest-out lethal, lethal defense) plus the value model already catch nearly everything
this calculator knows. The win-rate ceiling from exact lethal / race knowledge in these bot leagues is small.
It may matter more against humans (burstier lines) or as an input feature for the value model / MCTS.
