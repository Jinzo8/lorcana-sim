# Emerald/Ruby: the combo line as a plan (2026-12-10)

**Question.** The bots win 20 to 30% with Emerald/Ruby. Is that the draws or the piloting, and what fixes it?

**Answer.** Piloting. A small plan that deploys Retro Evolution Device early and plays the combo out step by step
when it is payable takes MOOO from **26.9% to 33.9%** (+6.9 +- 2.5, 1,440 paired games) and `mooo+search` from
32.6% to 37.2% (+4.5 +- 6.1, 288 paired games). **On by default for every bot since 2026-12-10 (Hayden's call);** `<bot>-noerl` switches it off. The two
Emerald/Ruby lists are out of the proven pool until the deck is piloted well (Hayden, 2026-12-10).

The combo: Olaf - Snowman of Action (9, 1 less per action in our discard) is banished by Retro Evolution Device
(3; exert, 1 ink) to play The Leviathan free, which banishes up to 10 strength of opposing characters if 2+ cards
went to our discard this turn.

## Audit (`rust/src/bin/er_audit.rs`, `tools/er_audit_show.py`)
Hero on `emerald-ruby-portugal` / `emerald-ruby-sky` against MOOO on the nine other proven decks, 40 games per
opposing deck, hero in both seats on each deal. Turn = the hero's own turn number.

| MOOO (1,440 games) | |
|---|---|
| wins | 26.9% |
| The Leviathan lands | 55% of games (by own turn 6: 27%, by turn 7: 41%) |
| wins when it lands / when it doesn't | 46% / 4% |
| a Device in play at the start of own turn 5 | 13% (one is in hand in about 60% of games by turn 3) |
| line payable at the start of a turn, not played that turn | about a quarter of the turns it first is |
| lost by own turn 7 | 31% |

Reading the logs: the ink drops and the discard are fine (5 actions in the discard by turn 5, so Olaf costs 4).
The bot holds the Device until the combo turn, which then costs 3 more ink, and it plays Olaf, the Device and the
ability as separate moves that each look poor alone, so the turn planner often stops half way. `mooo+search` has
the same numbers (57% landed, 54% / 3%): the search does not fix it.

## The plan (`rust/src/bot/erline.rs`, hook `Searchable::keep_moves`)
- **Fire.** When the whole line is payable this turn (ink drop included), only its next step is offered: ink,
  quest with an Olaf already out, a song or action (or Tod) for the second discard, Olaf, the Device, the ability.
  The bot's own ink choice is kept off the cards the line uses. Lethal and lethal defense still come first.
- **Device early.** With The Leviathan or an Olaf in hand and no Device out, a playable Device is played.
- The Device's choices: banish Olaf, play The Leviathan.
- Under the search the rollouts use the same plan (`roll` gets `-erl`).

Each part switched off in the first version (720 paired games, seed 50000, gain over MOOO; all parts on: +8.3):
no early Device +2.4, no firing -4.3, no "hold the last Olaf until payable" +7.8, no "keep one of each piece in
the mulligan" +8.5, no "fire without the second discard late" +9.3. The last three were dropped.

## Result
Same deals, hero bot only changed (`tools/er_audit_paired.py`):

| | Games | Before | With the plan | Difference (95%) |
|---|---|---|---|---|
| MOOO, seed 7000 | 720 | 27.2% | 33.2% | +6.0 +- 3.6 |
| MOOO, seed 50000 | 720 | 26.7% | 34.6% | +7.9 +- 3.4 |
| MOOO, both | 1,440 | 26.9% | 33.9% | +6.9 +- 2.5 |
| mooo+search, seed 50000 | 288 | 32.6% | 37.2% | +4.5 +- 6.1 |

With the plan (MOOO): The Leviathan lands in 61% of games (by turn 6: 42%, by turn 7: 52%), a Device is out at the
start of turn 5 in 61%, 3.2 characters banished per landing (2.8), 53% won when it lands (46%).

The seed 7000 deals were also used while building the plan; seed 50000 was run after. The search result is the
right direction but not separable from zero at this size.

## On by default (every bot)
`er_line` is on in every bot's settings; the plan names its three cards, so a deck without them plays move for
move as before (checked: 90 Circle of Life games, `mooo` and `mooo-noerl`, identical). `<bot>-noerl` is the bot
without it, and `<bot>-erl` still parses. Each bot with the plan on against the same bot with it off, seed 60000,
720 paired games each (`default_seed60000_*.jsonl`):

| Bot on the two Emerald/Ruby lists | Off | On | Difference (95%) |
|---|---|---|---|
| MOOO | 24.7% | 33.5% | +8.8 +- 3.6 |
| CODY | 26.7% | 35.8% | +9.2 +- 3.8 |
| MATT | 22.5% | 30.0% | +7.5 +- 3.4 |
| KRISTON | 25.0% | 33.9% | +8.9 +- 3.5 |

The tables above were run while the plan was opt-in (`mooo-erl` against `mooo`).

## What is left
- 39% of games still never land it, and they are lost (4%). About half of those never see one of the three pieces.
- 29% of games are lost by own turn 7: against Amber/Steel, Detectives, Princess Aggro and Emerald/Steel the deck
  needs to survive, not only combo faster.
- Half the games where it lands are still lost: The Leviathan is answered or raced.

## Rerun
    rust/target/release/er_audit --hero mooo --deck emerald-ruby-portugal --games 40 --seed 50000 --out a.jsonl
    rust/target/release/er_audit --hero mooo-erl --deck emerald-ruby-portugal --games 40 --seed 50000 --out b.jsonl
    python tools/er_audit_show.py a.jsonl b.jsonl
    python tools/er_audit_paired.py a.jsonl b.jsonl
