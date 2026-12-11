# Information first for the bots (2026-12-10)

Hayden: a move that draws or looks at cards (Judy Hopps - Uncovering Clues' quest, a draw song, an on-play draw)
should come first in the turn, so the rest of the turn can use what it finds. The overlay's plan does this
(advisor/advise.py and rust/src/bin/advise.rs `info_first`). Here we test it as a shared layer for the bots.

Moves are tagged by `sanity.info_move` / `bot::sanity::info_move`: card text with an unconditional draw, "look at the
top" or "reveal the top", on a quest trigger, an on-play trigger, or an action or song. Triggers with an "if" are left
out (Day Camp Judy, Stitch - Carefree Snowboarder).

## Two versions

- **Layer** (`bot/infofirst.rs`, bot name `+info`): before each move, if an information move is legal, the bot plays
  the rest of its turn on a copy with its own instincts. If that turn makes the information move later anyway, and
  making it now with the same other moves in the same order ends the turn no worse (lore, ink, characters on both
  sides), the bot makes it now. There is no peeking, because the check never uses what the card finds.
- **Search tie-break** (`SearchConfig.info_tie`): for search bots, every legal information move is a candidate. One
  that scores within `info_tie` win chance of the best move is made instead of the best move.

The search bots already decide one move at a time, so they always see what a reveal found before their next move.

## Results (Rust league, random decks from the 8-deck pool, both seats)

| Test | Games | Result |
|---|---|---|
| MOOO+info vs MOOO, head to head | 4,000 | 49.9% (±1.5) |
| MOOO+info vs CODY+info / MATT+info | 4,000 | 54.5% (MOOO without: 55.6%, ±1.5) |
| CODY+info vs the field | 3,000 | 43.9% (CODY without: 44.6%, ±1.8) |
| MATT+info vs the field | 3,000 | 51.4% (MATT without: 51.2%, ±1.8) |
| MOOO+search+info vs MOOO+search | 1,000 | **47.2%** (±3.1) |
| MOOO+search:info_tie=0.01 vs MOOO+search | 1,000 | **46.5%** (±3.1) |

(The jsonl files name the bots by the switch the run used, `-info` = without the layer.)

The layer fires about once a game. It changes nothing measurable for CODY, MATT and MOOO and makes them about 70%
slower (playing out the rest of the turn). It costs the search bot about 3 points: the layer moves on MOOO's
instincts and overrules a better move the search found (often a challenge with the same character). The search
tie-break does no better. Forcing every information move into the candidates spreads the rollouts thinner.

**Decision:** both stay in the code but are off by default (`+info`, `info_tie`). The overlay keeps information
first in its plan. There a person plays the turn and the overlay plans again after every real move.
