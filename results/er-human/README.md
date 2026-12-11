# Emerald/Ruby: how humans pilot it, and what that does for the bots (2026-12-11)

Hayden's ask: search the human replays for Ruby/Emerald games and use them to make the bots stronger with that deck.

## The human games

Built on Hayden's PC from every duels.ink replay and overlay log there (8,858 games, 685k moves; raw data stays
local, see [counts.md](counts.md)). **157 games have an Emerald/Ruby player** (5+ of the `emerald-ruby` deck note's
signature cards seen), 159 seats, 6,996 of their moves; 108 seats were recorded from turn 1. Those players won
**81 of 159 (51%)**; 83 of the 97 rated ones are 1600+.

- `er-moves.jsonl.gz`: every move of each Emerald/Ruby seat (card ids and move kinds only, no names; `tools/er_dump.py`).
- `agree-rows.jsonl.gz`: each scored position, the human's move and what each bot picked (`human_agree`).
- `er-human.md`, `er-human-1600.md`: the PC's first tables. Their inks-per-turn and mulligan rows are wrong (they
  mix in games watched from mid-game and count mulligans twice); `humans-vs-bot.md` is the corrected comparison,
  from-start games only.

Tools: `tools/er_subset.py` (cut a human dataset to the Emerald/Ruby seats), `tools/er_dump.py`, `tools/er_study.py`
(humans next to bot games: inks per turn, quests/challenges per turn, per card inked/played/turn, lines, mulligan).

## Humans vs the bot (mooo+search on emerald-ruby-portugal, 800 games)

| | humans | mooo+search |
|---|---|---|
| win rate | 51% (47% of from-start games) | 35% |
| The Torn Corner draws a game | 4.3 | 2.1 |
| Rivera Family Photo uses a game | 4.6 | 3.8 |
| Retro Evolution Device: inked / played a game | 0.81 / 0.77 | 0.42 / 1.03 |
| Strange Things / Another Tale to Spin inked a game | 0.10 / 0.42 | 0.83 / 0.71 |
| quests a turn, own turns 8 / 10 | 0.46 / 0.66 | 0.78 / 1.14 |
| The Torn Corner kept in the opening hand (duels.ink panel, 85k hands) | 8% | 82% |

How often a bot picks the human's move (4,179 positions): human move model 55.2%, mooo 42.5%, mooo+search 41.9%.
The big gap is **abilities** (1,465 positions, nearly all The Torn Corner and Rivera Family Photo): human model 66%,
bots 33-35%. Of 648 human Corner draws, mooo+search made the same move 132 times; mostly it played Olaf or the
Device first and never got back to the Corner. Humans use the Corner and the Photo first thing in the turn.

## What was tried (all on the same 800 deals, `circle --hero-deck emerald-ruby-portugal --opp-decks proven`,
hero mooo+search vs mooo+search and CODY, seed 700000; paired differences with 95% ranges)

| change | how | win rate change |
|---|---|---|
| mulligan The Torn Corner like humans (keep only Photo, Device, Tod) | note `mull_keep` | +1.0 ± 2.7 |
| Corner + Photo first, while the biggest castable card stays castable | note `engine_first` "spare" | -3.4 ± 3.2 |
| Corner + Photo first, always | `engine_first` "always" | -3.4 ± 3.4 |
| Corner only, always / spare | `engine_first` | -0.4 ± 1.9 / +0.0 ± 2.0 |
| ink like humans (keep values from human ink rates: ink the Device, keep cheap actions) | note `keep` | **-16.9 ± 6.4** (stopped at 296 games) |
| the human move model as the search's bot (human+search) | roster | -26 ± 19 (stopped at 38 games) |
| Retro Evolution Device: Prince Phillip instead of The Leviathan when its sweep does more | `erline::choose` | +0.9 ± 1.1 |

| Hayden's plan: Photo turn 1, mill with it every turn to hit The Torn Corner for free; Corner sent back in the mulligan and inked rather than hard-cast | note `want` Photo 3.0, `mull_keep`, `keep` Corner 2.0, `engine_first` Photo "always" | -2.8 ± 4.1 (vs the Phillip build) |
| the same without forcing the mill every turn | as above, no `engine_first` | +0.1 ± 3.9 |

| Hayden's second plan: Corner back in the mulligan, rarely inked (built-in keep 7.5), still cast when drawn later, Photo wanted at 3.0, no forced mill | `mull_keep`, two `want` rules | +1.1 ± 3.5 (vs the Phillip build) |
| the same with the first Corner's keep value at 9.5 | plus `keep` | +0.9 ± 3.5 |

The second plan sent the Corner back 0.46 times a game (0.08 before), cast it 0.61 times (0.69) and inked it 0.42
times (0.53; nearly all spare copies), with 2.05 Corner draws a game (2.14): the same card flow as before, so the
same results within the error.

**When humans mill** (from-start games, turns that begin with the Photo in play): they use it on 65-87% of turns,
most on own turns 4-5 (85-87%), and 45% of the time as the first move of the turn. The bot's rate is close from turn
4 on (61-76%) but only 17% on its turn 3 (humans 70%), and it mills after its plays (first move 7%).
Hayden: don't force the mill every turn, do it sometimes. Tested on top of his second plan, own turns 2-5 only
(`engine_first` with `to_turn` 5):

| mill on own turns 2-5 | vs the Phillip build | vs the second plan alone |
|---|---|---|
| when the biggest castable card stays castable ("spare") | -0.4 ± 3.9 | -1.5 ± 3.0 |
| always | +1.1 ± 4.0 | +0.0 ± 3.4 |

Early Photo uses went from about 1.5 to 1.8 / 2.6 a game; Corner draws stayed at 2.1.

In the Photo-mill runs the Photo was used 6.2 (4.4) times a game instead of 3.8 and the Corner was hard-cast 0.16
times instead of 0.69, but the Corner then drew only 1.2 (0.9) times a game instead of 2.1: milling into it didn't
make up for the copies no longer cast. Photo on turn 1 stayed at ~55% of games (limited by having it in hand).

Files: `bench/<run>.jsonl` (one line per game, events stripped) and `bench/notes-*.json` (the note each run used,
through `LORCANA_DECK_NOTES`).

## What it means

Copying what humans do, move by move, did not make the bot stronger with this deck. The habits that differ most
(Corner/Photo first, inking the Device, sending the Corner back) are tied to a game plan the bot doesn't play: it
wins through Olaf -> Device -> The Leviathan and its keep values protect that line, so taking the human's inking
broke it (-17). The ordering changes cost ink the bot's line needs. Humans also quest less than the bot from turn 7
and still win more, so the gap is in what they build toward, not in a single habit.

Kept in the code: the Phillip/Leviathan comparison (human-grounded, only fires when both are on offer, +0.9 ± 1.1;
`LORCANA_ER_PHILLIP=0` turns it off) and the switches that made these tests possible without a rebuild
(`LORCANA_DECK_NOTES`, note fields `mull_keep`, `keep`, rule `engine_first`); none is on in `deck_notes.json`,
so other decks play exactly as before (checked: the same 40 deals give the same 40 results with the new build).

Next, if wanted: a deck-specific move model fine-tuned on these 7k moves as the search's prior (the general human
model already agrees 55% here, vs 42% for the bots), and more Emerald/Ruby games for it: 157 is thin.
