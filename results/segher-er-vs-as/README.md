# SEGHER (Emerald/Ruby Portugal) vs MOOO-NOEXPOSE (mooo+search expose=0, Amber/Steel), SEGHER on the play

Hayden 2026-12-11: 10 games, SEGHER first every game. `tourney_swap --a-first --no-swap --n 10 --seed 45`. Result: SEGHER 5-5.

## 100 games on the play (Hayden asked)

`entries100.json`, seed 46, same 100 deals for both bots (`--a-first --no-swap --n 100`).

- SEGHER on Emerald/Ruby: 28/100. mooo+search on Emerald/Ruby: 29/100. Paired -1.0 +- 6.3: no difference on the play.
- The 5-5 in the 10-game run was luck. ~5 min for SEGHER's 100 (96 rollouts), ~1.5 min for mooo+search.

## Rematch on main at fedf9f2 (later the same day)

Same 100 deals after the hand-aware ink/mulligan default, the replay-only value model, and the spectated fixes:
SEGHER 27/100 (`segher-100-fedf9f2.jsonl`) vs 28/100 before. Paired -1.0 +- 4.6; 21 of 100 results flipped either way.
Today's engine changes did not move Emerald/Ruby vs Amber/Steel on the play.
