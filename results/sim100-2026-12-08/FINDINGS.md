# 100-game sim, newest AIs (2026-12-08)

Main at fc45b77 (PR 46). Megatron (MCTS + value net, combat upgrades) vs Optimus (look-ahead + combat upgrades),
both at default settings. 7 decks (porfiry-v1 left out), all 21 non-mirror pairings, blocks of 4 games on one seed
(each AI plays each deck on the play and on the draw). Every action checked by `tools/rules_audit.py`'s invariants.
Runner: `run.py` (here; `time_game.py N` replays game N and times every decision). Results: `games.jsonl`, logs: `game-logs.txt.gz`.

## Clean
- 0 crashes, 0 draws, 0 rules-invariant violations (wet characters acting, Evasive/Bodyguard, ink twice,
  zone mismatches, lethal damage left on board, 20 lore not ending the game).
- `tools/log_audit.py` flags (Taran, Roller Bob acting the turn played; "lore jumped") are all legitimate:
  Rush / TIME TO MOVE, and lore from Elinor, Olaf, Lyle and similar effects, which the log doesn't print.

## Results
- Megatron 54 / 100 vs Optimus (was 46.7% before the value net). First player won 56%.
- Leviathan (emerald-ruby-worlds) 3 / 24 (12%). Megatron 1/12 with it, Optimus 2/12. Same as the last report.

## Problems found
1. **Optimus stall: game 34 took 4.5 minutes** (average game 27 s). Deterministic: replay `one(34)`. Optimus's 10
   decisions on turn 15 took 6-45 s each (258 s in all), with 29-49 legal actions, a full board and a big hand
   (Mike Wazowski draws), both players at 15 lore. The endgame look-ahead (`endgame_turns: 1`) has no time or
   branch budget.
2. **Megatron throws away its finishers on draw-then-discard.** Tod - Clever Fox, Strike a Good Match, Lyle:
   Megatron discarded an average 4.6-cost card (24 of 88 cost 7+: Prince Phillip 11, The Leviathan 7, Retro
   Evolution Device 6). Optimus discards 2.8-cost cards (2 of 70 cost 7+). Discard choices have no default in
   `mcts.default_options`, and cards just drawn differ across playouts, so the pick is close to random.
   Likely part of why the Leviathan deck goes 1/12 for Megatron.
   **Update after testing:** partly wrong. Circle of Life plays a character from the discard, so discarding
   Phillip there is the combo, and two simple discard defaults lost (46.0%, 46.5%). See `../sim100-fixes/SUMMARY.md`.
3. **Pointless 0-strength challenges.** Megatron 6, Optimus 1: Thomas - Wide-Eyed Recruit and Mike Wazowski
   (0 strength), Hamm at -2 strength, challenge, deal 0, take damage and exert. `sanity.py` only blocks a
   challenge when the attacker also dies. Plus 4 Megatron shield pops on Lilo - Bundled Up with no follow-up
   challenge (10 of 14 pops were followed by the kill, which is fine).
4. **Optimus never inks past 7** (0 times in 100 games; `ink_cap` 7 in `choose_ink`), so it never hard-cast
   Prince Phillip (9) or The Leviathan. Megatron inked past 7 136 times and hard-cast Phillip 10 times and
   The Leviathan 5 times. Megatron still inks 7.8 cards a game vs Optimus's 6.0.
5. **Audit gap:** lore gained or drained by effects isn't written to the log, so `log_audit.py` can't check lore.
