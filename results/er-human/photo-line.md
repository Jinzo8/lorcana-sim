# Rivera Family Photo -> The Torn Corner line (Hayden's retest, 2026-12-11)

Hayden: strong players put the 1-cost Rivera Family Photo down on turn 1 and mill The Torn Corner (3) into play for
free with it (Mend the Photo), so they send the Corner back in the mulligan, rarely ink it, and if they draw it,
keep it as the deck's only card draw for when the discard reaches 10.

Same 800 deals as the README's tests (`circle --hero mooo+search --opps mooo+search,cody --hero-deck
emerald-ruby-portugal --opp-decks proven --seed 700000`), against `bench/phillip.jsonl` (the current default;
this build reproduces it exactly). Paired win-rate difference, 95% range.

| version | note changes | win | diff |
|---|---|---|---|
| current bot | - | 36.2% | - |
| photo-t1 | `play_first` Photo (first copy goes down as soon as it can) | 33.0% | -3.2 ± 3.2 |
| photo-line | + Photo ability first every turn (`engine_first` always) + mulligan keeps Photo/Device/Tod only | 32.1% | -4.1 ± 3.8 |
| photo-line-ink | photo-line + ink the Corner from hand (keep 2.0) | 32.5% | -3.8 ± 3.9 |
| photo-line-v2 (Hayden's) | photo-line + always send the Corner back (`mull_send`) + never ink the first Corner (keep 9.5) | 31.8% | **-4.5 ± 3.8** |
| photo-line-v3 | v2 without forcing the Photo's ability first | 34.8% | -1.5 ± 3.7 |

How the line was played (hero, per game; `tools/photo_line_stats.py`, base = 240 games with events):

| | Photo turn 1 | Photo uses | Corner cast | Corner free off a mill (games) | Corner draws | Corner inked | Corner mulliganed |
|---|---|---|---|---|---|---|---|
| current bot | 58% | 4.1 | 0.68 | 13% | 2.24 | 0.53 | 0.08 |
| photo-line-v2 | 56% | 6.4 | 0.48 | 25% | 2.17 | 0.46 | 0.46 |
| photo-line-v3 | 56% | 4.2 | 0.63 | 13% | 2.13 | 0.37 | 0.46 |

What it means: the bot already puts the Photo down on turn 1 whenever it has it (58% of games, humans 42%), so
`play_first` adds nothing there. Sending the Corner back doubles the free Corners (13% -> 25% of games) but not the
Corner draws (2.2 a game either way): the free one comes later than a cast one, and the extra Photo mills cost 1 ink
a turn the bot's Olaf/Device/Leviathan line needs. Nothing here beats the current bot; forcing the Photo's ability
each turn is the costly part (v2 -4.5 vs v3 -1.5).

Code: `play_first` rule (bot/enginefirst.rs) and `mull_send` (ink_plan, bot/notes.rs); off unless a note names them,
`deck_notes.json` unchanged.
