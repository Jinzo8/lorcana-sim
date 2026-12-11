# Draw and to-hand plays: full-hand replays vs the bot (2026-12-11)

The spectated games only show the cards a player used, so they undercount draw and "put into your hand" plays
(abilities.md). This uses full-hand replays instead: the POV player's own games, where the replay holds their
whole hand every turn. `tools/human_games.py --replays DIR` imports them; `tools/spectate_vs_bot.py --full-hand`
replays only the POV seat's turns through `mooo+search` with the real hand.

Sample: the first 300 replays, 2,712 complete POV turns.

## What the bot does differently

| | humans | bot |
| --- | --- | --- |
| Activated draw / to-hand abilities (Carpetbag, Torn Corner, Guidebook ...) | 24 | 19 |
| Draw / to-hand actions and songs cast | 620 | 520 |
| Strike a Good Match cast | 181 | 105 |
| Strike a Good Match inked | 89 | 195 |
| How Far I'll Go cast | 27 | 3 |
| Ohana Means Family cast | 22 | 7 |

Activated abilities are level. The gap is in the draw actions: the bot inks them.

## Cause 1: three cards did nothing in the engine (fixed)

Of 4,201 human card plays, 61 were of cards whose text the generic parser skipped. Three of them draw or put
cards into hand:

- **How Far I'll Go** (27 plays): "Look at the top 2 cards ... one into your hand, the other into your inkwell
  facedown and exerted" did not parse, so the song was a 4-cost blank. New effect `look_ink`.
- **Tramp - Street-Smart Dog** (12 plays): "draw a card for each other character you have in play, then choose
  and discard that many cards" was unparsed (only the cost reduction worked). New effect `loot_per`.
- **Lady - Miss Park Avenue** (3 plays): "return up to 2 character cards with cost 2 or less **each** from your
  discard" failed on the word "each". Parser rule loosened.

Both engines (lorcana/generic.py, rust/src/generic.rs), regenerated rust/data/abilities.json, tests in
tests/test_draw_cards.py. Parity: 300 games with all three cards (4 copies each) identical in Python and Rust;
`rust/parity/ci.sh` passes.

Rerun on the 24 replays (235 POV turns) that hold one of these cards:

| | humans | bot before | bot after |
| --- | --- | --- | --- |
| How Far I'll Go cast | 27 | 3 | 22 |
| Tramp - Street-Smart Dog played | 12 | 5 | 6 |
| Lady - Miss Park Avenue played | 3 | 2 | 2 |

Three old printings in the replays were also missing from the alias table (`EXTRA_ALT` in tools/build_card_db.py):
Strike a Good Match 3-96 -> 11-94, HeiHei Persistent Presence 2-43 -> 11-58, HeiHei Bumbling Rooster 4-75 -> 9-86.

## Cause 2: the ink choice throws away draw spells (opt-in, no gain)

On the 556 turns where the human held Strike a Good Match, they inked it 89 times; the bot 196. An opt-in keep
bonus for draw / to-hand actions, `+cfg:draw_keep=W` (rust/src/bot/greedy.rs `draw_keep`), moves that:

| bot | Strike inked | Strike cast | ink pick = human's |
| --- | --- | --- | --- |
| mooo+search | 196 | 98 | 183 |
| draw_keep=3 | 174 | 103 | 179 |
| draw_keep=6 | 132 | 122 | 182 |

More human-like, but the overall ink-pick agreement does not move, and on the ladder it changes almost nothing:
proven decks 840 paired games, draw_keep=2 changed 4 results (+2 wins), draw_keep=4 changed 12 (-6); E/R decks
492 paired, +1 and -2. Left off by default.

## Not a gap

- Activated draw abilities: 24 human vs 19 bot.
- Akood and the other draw songs are level once singing is counted.

## Draw value on by default for search bots (Hayden, 2026-12-11)

Hayden: "We should be valuing draw cards higher across all decks". Tried, paired on the proven-deck ladder
(vs cody, matt, mooo; /tmp scratch ladder, same build):

| change | bot | games | diff (pts of win rate) | results changed |
| --- | --- | --- | --- | --- |
| +0.4 / +0.8 per card in hand in `evaluate` | mooo | 840 | 0.0 | 0 |
| `+cfg:draw_play=1` (move-logit bonus for draw plays) | mooo | 840 | -0.6 +- 0.7 | 9 |
| `+cfg:draw_play=2` | mooo | 840 | -1.8 +- 1.0 | 19 |
| `draw_play=2,draw_keep=3` | mooo | 840 | -1.4 +- 1.1 | 24 |
| `+search:leaf_cards=0.15` (hand difference at the leaves) | mooo+search | 132 | -2.3 +- 6.1 | 17 |
| `+cfg:draw_play=1,draw_keep=3` | mooo+search | 132 | +2.3 +- 2.6 | 3 |

The position score's hand weight barely reaches the move choice (gain weight 0.3, and every play spends a card).
Hayden chose the last row ON BY DEFAULT for every search bot (rust/src/bot/roster.rs); `-nodraw` turns it off,
and the ladder gauntlets are pinned `-nodraw`. Rollouts play as before. Plain bots and `leaf_cards` stay off.
