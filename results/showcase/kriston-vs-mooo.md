# Showcase game: KRISTON-M1 (Emerald/Ruby Leviathan) vs MOOO-M2 (Amber/Ruby Actions)

Run 2026-12-11: `bo3_league --entries results/showcase/entries-kriston-mooo.json --replay KRISTON-M1,MOOO-M2,840000,0`
(seed 840000, KRISTON on the play). Engine/bots as in PR 218 (de16-3 settings). Full log: kriston-er-vs-mooo-ar.log.

- KRISTON-M1: kriston + MCTS 300 iters, 6 cands, depth 3, leaf_fund 0.15, quest_cand, principles 2.0. Deck emerald-ruby-portugal
  (Portugal Open Final Stage, Dec 5 2026, #3 Octavio Almeida).
- MOOO-M2: mooo + MCTS 100 iters, 6 cands, depth 3, quest_cand. Deck "Cemetery Weather", Amber/Ruby Actions, Royal0cean, 1st (4-0)
  Ink Inc Open: Hyperia City Women's Only Event, Nov 15 2026, 18 players (inkdecks.com/lorcana-metagame/deck-cemetery-weather-532706),
  passed as an `ids:` deck, list unchanged.

Result: KRISTON wins 20-6 on game turn 19 (its 10th turn). The Leviathan landed on turn 11 via Retro Evolution Device
(banishing Olaf) and quested 4 times for 12 lore; MOOO never removed it.
