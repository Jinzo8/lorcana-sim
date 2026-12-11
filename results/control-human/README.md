# Control decks in human games: where the bots differ (2026-12-11)

Hayden asked for every human game where a human pilots a control deck, and for the gaps in bot play, especially
against aggro. Data: the 230 games imported on 2026-12-10/11 (`/mnt/project-files/spectate-2026-12-10/`: 221
spectated, 9 Hayden's own), with ~2,070 human turns replayed through `mooo+search` by `tools/spectate_vs_bot.py`.
Script: `python tools/spectate_control.py <dir>` (full output in `output.txt`).

The 5,990 to 8,476 older duels.ink replays are on Hayden's PC only and are not in this analysis.

## How a deck was labelled control

Per seat, from the distinct cards it showed (seats with fewer than 5 distinct cards are "unknown"):

- **control**: shows 2 or more sweepers / hard removal / inevitability cards (Malicious Mean and Scary, To Wither a
  Flower, Circle of Life, The Leviathan, Olaf - Snowman of Action, Milo Thatch - Getting His Hands Dirty, Aladdin &
  Genie, Don Karnage - Debonair Pirate, Chernabog, Raging Storm, Strange Things, Prince Phillip, Three Arrows, He
  Hurled His Thunderbolt, Windstorm, Red Moon Ritual, Retro Evolution Device), or 1 with an average shown cost of
  3.4 or more.
- **aggro**: Amber/Steel, or closest proven list is Amber/Steel or Princess Aggro, or mono Amber / Emerald-Steel
  with an average shown cost of 2.8 or less.
- **midrange**: the rest (Detectives, Porfiry, Amethyst/Steel Merlin's Shop, ...).

| Label | Seats | Main decks |
| --- | --- | --- |
| control | 139 | Amber/Emerald Circle of Life 54, Emerald/Ruby Leviathan 29, Sapphire/Steel Three Arrows 15, Amethyst/Emerald 15, Amber/Amethyst Raging Storm 11, Amber/Ruby 8 |
| aggro | 69 | Amber/Steel 24, Princess (Amber/Emerald) 18, Emerald/Steel 15, Amber 7, Amber/Amethyst Princess 5 |
| midrange | 191 | Detectives/Porfiry 94, Amethyst/Steel 34, ... |

**Sample sizes.** Control seats: 139 (control vs aggro: 19 games with a result). Complete control turns with a bot
line: 763, of which **76 are against aggro**. The aggro-specific numbers below are thin; most of the evidence comes
from all control turns.

**Human control vs aggro went 10-9.** In the sim, the same control decks win 18.5% (Circle of Life vs Amber/Steel)
and 22% (vs Princess) with MOOO (`results/control-audit`), and 20.6% with the search on. 19 games carry a ±23-point
95% range, so this says "humans do far better", not by how much.

## What is NOT a gap

Turn by turn, on the same position with the same cards, the bot plays control about as well as the humans:

- **Sweepers clear as much as the humans'.** Opposing characters gone per cast (snapshot diff, human / sim audit):
  Malicious 0.74 / 0.77, To Wither a Flower 1.93 / 2.01. So the audit's "sweepers fire without set-up" is not a
  gap against people.
- **Challenge targets match.** Vs aggro, human/bot targets: lore 1.34/1.34, cost 2.10/2.00 (29 vs 32 challenges).
  Vs other decks: lore 1.38/1.36, cost 3.67/3.54.
- **Same plays.** Against aggro the bot left 17 of 150 human plays unplayed (neither played nor inked).
- **Holding back** is the known gap: humans keep 27% of the characters the bot quests ready, exposed 60% vs 45%.
  Same rate against aggro (15 of 56). `expose=0.01` is already on.

So the gap is across turns, in which cards the bot keeps, not in how it plays a turn.

## Gaps, biggest first

### 1. The bot inks its song engine (all control decks; strongest finding)

Share of used copies that went to the inkwell (inked / (inked + played)), human control seats vs the sim's
control audit with the same deck (MOOO; the ink pick is the wrapped bot's instinct with or without the search):

| Card | Human | Bot (sim) |
| --- | --- | --- |
| Max Goof - Rebellious Teen (returns a song ≤3 from discard) | 5/30 = 17% | 76% |
| Strike a Good Match (song, draw 2 discard 1) | 7/44 = 16% | 68% |
| Meilin Lee - Losing Control (digs for a song) | 8/59 = 14% | 41% |
| Circle of Life | 7/44 = 16% | 41% |
| Milo Thatch - Getting His Hands Dirty | 4/28 = 14% | 36% |
| Junior Woodchuck Guidebook (Amethyst/Emerald) | 3/18 = 17% | 70% |
| Strange Things / Another Tale to Spin / Olaf (Emerald/Ruby) | 11% / 6% / 2% | 89% / 76% / 39% |
| Angel - Siren Singer (control card, both ink it) | 24/32 = 75% | 70% |

Spectating usually starts mid-game, which lowers human ink shares overall. But Angel - Siren Singer comes out the
same for both, and after turn 8 Max Goof - Rebellious Teen is still inked 5/28 by humans. Humans keep the cards
that bring Malicious back and fill the discard for Max Goof - Karaoke Star (+3 lore with 5 songs). Against a wide
aggro board a second Malicious is the card that turns the game (it removes 1.27 per cast against aggro).

Why: `keep_values` in `rust/src/bot/greedy.rs` uses a per-card human ink model (`lorcana/data/human_ink.json`)
fitted over all decks. It rates Max Goof - Rebellious Teen +0.24 and Strike a Good Match +0.08 (ink readily).
Hand-coded `KEY_CARDS` keep Circle of Life, Malicious and Wither but not the cards that recur or find them.

**Piece:** deck-aware keep weight, opt-in `song_keep=W`. In a deck with enough songs and song payoffs, add a keep
bonus to songs (cost ≤ 4) and to cards whose text fetches, returns or rewards songs. Found from card text, not
names, so it works for any deck.
**Test (short):** (a) `control_audit --deck circle-of-life-worlds` 200 games: the ink share of Max Goof and
Strike should fall toward humans (behaviour check, minutes). (b) `tools/control_paired.py` with the hero on Circle
of Life and Amethyst/Emerald vs Amber/Steel and Princess, 128 paired deals with the search on (~20 min).
Earlier ink pieces measured ~0 (PR 173 `ink_search` -1.7 ± 4.1), so (b) can come back flat.

### 2. Malicious cast as set-up, with nothing to kill (control vs all; 25 turns)

In 25 turns a human cast Malicious when the bot, with the same cards, did not. At the start of those turns 0.08
opposing characters could die to it (0.41 when both cast it). The humans followed with To Wither a Flower the same
turn, kept the board damaged for Don Karnage - So Suave (-1 lore for each damaged opponent while he is exerted)
or Prince Phillip, or used it to cut Olaf's cost and fill the discard for Leviathan and Milo. `lines.rs` finds the
same-turn Malicious + Wither line, but nothing values damage that pays off next turn, or the lore Don Karnage takes
away. Against aggro this is 3 turns of 76, so it is mostly a general control gap.
**Piece:** opt-in leaf term `dmg_setup=W`: value per damaged opposing character when we hold or have in play a
"damaged" payoff (text: "each opposing damaged", "damaged character"). **Test:** control audit (Malicious cast with
no kill should go up, Wither / Phillip removed-per-cast up), then the same 128 paired deals.

### 3. Singing the cheap songs (weak)

Humans sang Malicious 57 of 92 times (62%), the bot 29 of 76 (38%), with Strike a Good Match at 43% vs 26%. The bot
in these replays holds only the cards the human used, so its ink is less tight and paying costs it less. That
makes this number unreliable. Check it in the sim (control audit: ink left unspent on turns a song was paid for)
before building anything.

## What would make this stronger

Control vs aggro is 19 games here. The older duels.ink replays on Hayden's PC show the owner's full hand and
decklist. Running the same labels over them would give exact ink choices (no spectating bias) and enough control
vs aggro games to measure mulligans and the early turns, which the spectated games mostly miss.

## First try at gap 1: `song_keep` (opt-in, 2026-12-11)

`rust/src/bot/greedy.rs` `song_keep`: in a deck with 6+ songs costing 4 or less and 4+ other cards whose text
mentions songs, cheap songs and those cards get `W` keep-value points in the ink choice. Off by default; on with
`+cfg:song_keep=W` (e.g. `mooo+cfg:song_keep=2`).

Behaviour check, `control_audit --hero <bot> --opp mooo --deck circle-of-life-worlds --vs
amber-steel-worlds,princess-aggro-worlds --games 100` (200 games each, same seeds):

| | win | Max Goof - Rebellious Teen ink / play / stuck | Strike a Good Match ink / play | Meilin Lee ink / play |
| --- | --- | --- | --- | --- |
| mooo | 26.5% | 78 / 12 / 5 | 59 / 27 | 38 / 54 |
| song_keep=2 | 28.0% | 73 / 11 / 8 | 58 / 28 | 35 / 56 |
| song_keep=6 | 26.5% | 66 / 14 / 10 | 50 / 33 | 29 / 58 |

The keep bonus barely moves the ink choice and does not change results. Kept copies of Max Goof - Rebellious Teen
mostly end up stuck in hand: the bot plays it 11-14% of the time it sees it, where humans play it in 25 of the 30
uses. So the gap is in what the bot plays as well as what it inks. It does not value playing a 2/2 whose effect
returns Malicious from the discard. A next try would add that value to the move choice (the song in the discard,
weighted by how many opposing characters it would kill), not only to the ink choice.

## Second try: `recur` (opt-in, 2026-12-11)

Why the bot inks Max Goof - Rebellious Teen: in `ink_pick`, the learned ink net term (`INK_VNET`) rates inking him
5 to 7 keep points better than any other card, on top of his low keep value as a 2/2. That outweighs a flat bonus.

`recur_keep` (`rust/src/bot/greedy.rs`, `+cfg:recur=W`): a card whose text says "return a ... card from your discard
to your hand" gets W x the keep value of the best card it could return now (kind and cost limit read from the
text), or half of the best one still in the deck before one is in the discard. Used in the ink and the discard
choices. In the proven lists it fires on Max Goof - Rebellious Teen, Fangmeyer - Icy Officer (the Detective
restriction is not read), Buzz Lightyear - Jungle Ranger and Hercules - Young Rescuer.

Behaviour, same control audit as above (200 MOOO games):

| | win | Max Goof - Rebellious Teen ink / play / discard / stuck |
| --- | --- | --- |
| mooo | 26.5% | 78 / 12 / 6 / 5 |
| recur=1 | 26.5% | 67 / 16 / 10 / 8 |
| recur=2 | 26.0% | 56 / 20 / 13 / 11 |
| recur=3 | 27.5% | 41 / 31 / 16 / 12 |

Paired test with the search on: Circle of Life (`mooo+search` vs `mooo+search+cfg:recur=3`) against `mooo+search`
on Amber/Steel and Princess Aggro, 32 deals each, both seats, same seeds (`recur/`, jobs `base-*.jsonl`, the recur
arm differs only in the bot name): **28/128 -> 29/128 (+0.8 points, about ±5)**, 11 games changed result
(Amber/Steel 10 -> 11, Princess 18 -> 18).

The bot now keeps and plays Max Goof the way humans do, but it doesn't win more. One extra Malicious a game doesn't
swing these matchups for the bot. The control decks lose to aggro by turn 5 (opponent at ~11 lore), before a
recurred sweeper matters.

**Default (Hayden, 2026-12-11):** `recur=3` is on for every roster bot (`bot_config`); `+cfg:recur=0` turns it off.
The ladder gauntlet entries are pinned with `+cfg:mull_model=0,recur=0` so they play as rated.

## Control vs aggro with the search bots, and the mulligan (2026-12-11)

`mooo+search` on both sides, Circle of Life and Emerald/Amethyst vs Amber/Steel and Princess Aggro, 16 deals each,
both seats (jobs `mull-sweep/jobs-*.jsonl`; the control seat's bot name is the only change between arms).

**Early turns match humans.** Over the control deck's first five turns the bot plays 0.26 / 0.69 / 0.93 / 0.85 /
0.96 characters per turn and quests 0.6 times in all. Human control seats in the spectated games: 0.33 / 0.62 /
0.72 / 0.84 / 0.92 characters per turn, and they quest about as little (12 to 88 turns per turn number). Aggro
plays 7.5 characters and quests 8.2 times in those five turns, in the sim and with people alike.

**The mulligan does not.** Against Amber/Steel and Princess, Circle of Life sends back Malicious, To Wither a Flower,
Circle of Life and Prince Phillip about 100% of the time, but keeps Milo Thatch (7) 93% and Don Karnage (6) 99%.
duels.ink players keep (all matchups pooled): Malicious 32%, Wither 24%, Milo 12%, Don Karnage 16%. In keep-7 MOOO
games (`mull_data --hero-mull keep7`, 668 Circle of Life hands vs those two decks) hands holding Malicious won
29.1% vs 17.6% without, Wither 27.4% vs 19.7%. The learned model averages over every opponent (the runners don't
show colours before the mulligan), and the human keep rates are pooled too, so neither sees the matchup.

**`mull_sweep=W`** (`rust/src/bot/mullmodel.rs` `sweep_bonus`, opt-in `+cfg:mull_sweep=1`): a keep that holds a
card costing 4 or less whose text hits "each opposing" character gets +0.1 x W win chance, unless the opponent is
shown as slow. Composes with `hand_mull`. Malicious kept 0% -> 83%, Wither 0% -> 53%; cards sent back 3.8 -> 3.4.

Paired, 128 games per arm:

| Run | All | Circle of Life | Emerald/Amethyst |
| --- | --- | --- | --- |
| main db4d460 | 20.3% -> 20.3% (+0.0 ± 7.2) | +4.7 ± 12.7 | -4.7 ± 6.8 |
| main 2af8346 (`mull-sweep/`) | 18.0% -> 20.3% (+2.3 ± 7.0) | 18.8% -> 26.6% (+7.8 ± 12.6) | 17.2% -> 14.1% (-3.1 ± 6.1) |

Neither run is significant. The direction is the same both times: Circle of Life gains and Emerald/Amethyst loses
a little.

Circle of Life only, 64 fresh deals per aggro deck, both seats, current main (`mull-sweep/col-256/`, 256 games per
arm): **27.0% -> 30.1% (+3.1 ± 5.3)**; vs Amber/Steel 27.3% -> 26.6% (-0.8 ± 6.7), vs Princess 26.6% -> 33.6%
(+7.0 ± 8.2); 48 results changed. All three Circle of Life runs together: **+4.2 ± 4.6 over 384 paired games**.
That leans positive, just short of significant. The gain is against Princess, not Amber/Steel. Emerald/Amethyst
should stay off.

**v2 (Hayden, 2026-12-11): Wither needs a damage source, and Malicious + Wither is an opening combo.** To Wither a
Flower ("each opposing damaged") now counts only when the keep also holds a card that deals damage by itself
(text: "deal ... damage" or "damage counter", e.g. Malicious, Don Karnage - Debonair Pirate, Piercing Attack).
A keep holding a damage sweeper and a damaged-only sweeper (Malicious + Wither) gets double the bonus. Same 1,500
keep-or-not deals: hands dealt both now keep both 38 of 44 (v1: 0; old: 0); Wither without Malicious is kept 17 of
51 (v1: 40). Same 256 paired games: **27.0% -> 28.9% (+2.0 ± 4.8)**; Amber/Steel -1.6 ± 6.5, Princess +5.5 ± 7.0
(`col-256/paired-sweep-v2.jsonl`). Same picture as v1: small, positive, not proven.

**Default (Hayden, 2026-12-11):** on for any deck holding both Malicious, Mean, and Scary and To Wither a Flower
(read from card text: a cheap "each opposing" sweeper that deals damage plus one that hits damaged characters).
Among the proven lists that is Circle of Life; Emerald/Ruby (outside the pool) has both too. Emerald/Amethyst has
Malicious but no Wither, so it mulligans as before. Roster bots get `mull_sweep_col` (weight 1 for such decks).
Decks the learned mulligan model doesn't know (Emerald/Ruby) use the keep-rate mulligan, which has no win-chance
scale to add to, so `mullmodel::sweep_keep` takes a sent-back sweeper out of the mulligan when keeping it raises
the bonus. Check, 3,000 MOOO mulligans across the 9 proven decks plus Emerald/Ruby, vs Amber/Steel and Princess:
Circle of Life kept Malicious 18 of 20 and both cards 5 of 6; Emerald/Ruby 0 of 27 before, 26 of 27 after (both
cards 7 of 8); Emerald/Amethyst 0 of 28. `+cfg:mull_sweep_col=0` turns it off; `+cfg:mull_sweep=W` turns it on
for every deck. The ladder gauntlet is pinned with `mull_sweep_col=0`. No win-rate test on Emerald/Ruby.
