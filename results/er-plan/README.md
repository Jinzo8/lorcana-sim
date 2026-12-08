# Optimus piloting Emerald/Ruby: the Leviathan game plan (2026-12-08)

Code: `lorcana/leviathan.py` (hooked into `LookaheadPolicy` as `er_plan=True`, on by default; `er_plan=False` = old
play). Tests: `tests/test_leviathan.py`. Check tool: `tools/er_check.py`.

## What competitive players do (Set 14 onward, free sources)

- **It's a combo deck.** Dig with cheap draw, fill the discard with actions and songs so Olaf - Snowman of Action
  costs little or nothing, then Retro Evolution Device banishes Olaf and plays The Leviathan for free. With 2+
  cards put into the discard that turn, Leviathan banishes opposing characters with up to 10 total strength.
  Backup: Malicious, Mean, and Scary into Prince Phillip. Wipe first, then pivot to winning.
  ([Metafy "Ultimate Ruby/Emerald guide Set 14"](https://metafy.gg/guides/view/the-ultimate-ruby-slash-emerald-guide-set--FTCAipB2Y8a),
  free introduction; the rest of that guide is paid and was not used.
  [Lorcana Player, European Championship 2026 report](https://lorcanaplayer.com/european-championship-2026-results/).)
- **Set 14 engine:** Rivera Family Photo (mill 2, then 1 lore a turn with 10+ cards in the discard) and The Torn
  Corner (draw with 10+ in the discard) fix the deck's card flow.
- **Lists and results** ([lorcanahunter.com, archetype "Emerald / Ruby - Set 14"](https://lorcanahunter.com/archetype/7942),
  40 Core decks Oct 23 to Dec 5 2026): 46% win rate, 5% of the field, 8 top-8s. Core of every list: 4 Olaf,
  4 Leviathan, 4 Retro Device, 4 Malicious, 4 Inner Strength, 4 Improvise, 4 Tod, ~4 Another Tale to Spin,
  ~4 Max Goof - Karaoke Star, ~4 Torn Corner, ~3 Rivera Photo, ~3 Phillip. Worst matchup Amber/Sapphire
  Detectives (19% over 34 matches), best Steel/Emerald (68% over 25).
- **Repo deck:** `emerald-ruby-worlds` (Saddler_hs, Worlds, Dec 4) has the full core but runs flex cards most lists
  dropped (Hercules, Roller Bob, Stegmutt, Sabotage, Piercing Attack) and only 2 Rivera Photos. Added
  `EMERALD_RUBY_PORTUGAL` (Octavio Almeida, Portugal Open #3, Dec 5, the latest top-cut list) in
  `decks.EXTRA_DECKS`, outside `DECKS` so the 8-deck benchmarks don't shift.

## What was wrong (logs, current main)

Optimus inked or discarded Retro Evolution Device in 8 of 9 games, inked nearly every Rivera Photo, and rarely
lined up Olaf + Device + Leviathan in one turn, because each step looks poor to a one-move ranking. When it did
wipe, it sometimes turned its own Leviathan into a Phillip to kill two small characters.

## What changed

1. **Combo-turn search** before the normal search: short lines of plays, songs and item abilities on copies of the
   game (our deck reshuffled first, so nothing peeks). If a line wipes at least 4 points of opposing board value,
   net of our own characters it banishes, play its first step. A character the line will banish quests first.
2. **Keep values:** the Device, Photo, Torn Corner, Olaf, Leviathan, Phillip and Malicious stay out of the inkwell
   and out of Tod / Strike discards; actions and songs are preferred discards (they fuel Olaf).
3. **Evaluation term** for the discard pile (actions for Olaf, the 10-card line) and for the engine items in play.

Hard rules (lethal, lethal defense) still run first and are unchanged.

## Results (Megatron vs Optimus, Optimus on Emerald/Ruby, same seeds on vs off)

| Test | Plan off | Plan on |
|---|---|---|
| Worlds list, 90 games (mvo_logic seeds 1212000-1221000) | 13 wins (14%), 4.5 avg lore | **28 wins (31%)**, 9.0 avg lore |
| Portugal list, 48 games (`er_check.py`, seed 1230000) | 7 wins (15%), 5.8 avg lore | **13 wins (27%)**, 9.0 avg lore |
| Standard 72-game test, seed 1210000: E/R slice (9 games) | 1 win, 4.0 avg lore | 1 win, 6.4 avg lore |
| Standard 72-game test, seed 1210000: whole test | 38-34 (Megatron-Optimus) | 38-34, other decks unchanged |

Games where Optimus resolves a Leviathan wipe by about its 6th turn are mostly wins; most remaining losses are
games where the combo never comes together (Retro Device discarded by the opponent, or no Olaf), and fast decks
(Amber/Steel, Princess Aggro) still beat it before the wipe.

Tried and dropped: forcing the Device and Photo onto the board as soon as affordable (11/45 vs 14/45), a bigger
Device-in-play bonus (14/45, no change), and `hwm=false, initiative=0` on top of the plan (11/45).
