# Engine logic audit (2026-12-10)

Question: does the Rust engine (and the Python reference) break a rule or misread a card, and do the bots make
moves that are plain bugs rather than strategy gaps? Strategy gaps are in `results/control-audit` and
`results/deep-principles`, and are not repeated here.

## How it was checked

1. **Rules read against the official comprehensive rules**: `rust/src/game.rs` and `abilities.rs` end to end
   (set-up, mulligan, turn order, ink, costs and discounts, shift, singing, questing, challenges, damage and
   Resist, banish batches, locations, the win and loss checks).
2. **Cards read against the printed text** (`lorcana/data/core_cards.json`): all 115 different cards of the 9
   proven decks, in whichever of the three places they live (hand-written, parsed, custom).
3. **Invariant checker**, new: `rust/src/bin/rulecheck.rs`. At every decision it re-derives from scratch what
   must hold: every card in exactly one zone, nobody in play with lethal damage, lore and ink never negative, one
   ink a turn, only dry ready non-Reckless characters quest, challenges only into exerted characters (or with a
   "challenge ready" effect), Evasive needs Evasive or Alert, an exerted Bodyguard can't be passed, Reckless
   blocks the end of the turn, singers pay the song, Ward characters are never offered to the opponent's choice.
4. **Move judge**, mode `plays` of the same tool: flags moves nobody makes on purpose (the winning quests left
   on the table, a challenge that deals 0 and takes damage, an action card that changes nothing, a harmful
   effect aimed at an own card or a helpful one at an opposing card, a free card turned down).

```
rust/target/release/rulecheck random 1 40000                       # every Core card, random piles, random play
rust/target/release/rulecheck bots 1 300                           # mooo and matt on the proven decks
rust/target/release/rulecheck plays 1000 900 proven mooo,matt,cody # also judge the moves
rust/target/release/rulecheck plays 5000 30 proven mooo+search
```

Runs: 40,000 random games (1.2M turns, 4.2M decisions), 2,200 games of the three fast bots on the proven decks,
30 games of `mooo+search` and 30 of `mooo+search:lines=true`.

## Result in one line

The rules engine is sound: 4.2 million fuzzed decisions and no broken invariant, bar one Ward miss on a heal.
The flaws are in single cards, in what the bots know, and in one move filter.

## Confirmed flaws, most important first

| # | Flaw | Evidence | Status |
|---|---|---|---|
| 1 | **Bots cast action cards that do nothing.** The "empty action" filter (`sanity.empty_action`) switched itself off whenever a card of the bot's in play had "play" plus "played", "action" or "song" anywhere in its text: 126 cards match, among them Meilin Lee - Losing Control, Max Goof, Toulouse, Lenny and Nick Wilde. With one of them on the table, To Wither a Flower was cast with no damaged target and Malicious, Mean, and Scary into an empty board | 9 wasted actions in 900 games before, all three bots and the search bot (game 74: MOOO kills Luisa with two challenges, then casts To Wither a Flower at nothing) | Fixed in both engines: the exemption is now only a condition on what was played this turn ("if you've played 2 or more cards this turn"); "whenever you play a song" abilities are resolved by the filter's trial, so they need none. 2 left in 900 games, both real effects (see 8) |
| 2 | **Dale - Ready for His Shot added Challenger to willpower damage.** Spike Suit: "your characters deal damage with their {W} instead of their {S}". The Wilds Unknown release notes say strength modifiers don't change that damage, and Challenger +N is a strength bonus. Luisa Madrigal - Pushing Through (0/3, Challenger +2) hit for 5 next to Dale instead of 3 | `abilities.challenge_damage`; Dale is in 3 proven decks and Detectives | Fixed in both engines |
| 3 | **A revealed hand was forgotten.** Mowgli - Man Cub and Elisa Maza make the opponent reveal their hand, but only Lenny and the parsed cards marked the cards as seen (`known_hand`). The search then dealt the opponent a fresh random hand right after looking at the real one | `abilities.rs` on-play code for 10-19 and 14-16; Mowgli is in 2 proven decks | Fixed in both engines |
| 4 | **Damage aimed into Resist.** With no kill on offer the bots picked the most valuable opposing character even when its Resist soaked all of the damage (1 damage from Strength of a Raging Fire into Flash, Resist +1, with an unprotected character next to it) | game 1323, turn 18 | Fixed in both engines: a target the damage lands on comes first |
| 5 | **Judy Hopps - Helpful Officer could choose an opposing character with Ward** for her heal | the only invariant hit in the fuzz (3 in 4.2M decisions) | Fixed in both engines |
| 6 | **Mickey Mouse - Best in Town handed out ink drops behind the engine's back** (`ink_drops += 1` instead of `get_drop`), so Baymax - Amped Up's "a card into your inkwell instead" never applied to them | `abilities.end_of_turn` | Fixed in both engines |
| 7 | **Deck-out rule is the old one.** The engine makes a player lose when they end their turn with an empty deck. The current rule (1.9.1.2) is that a player loses when they tried to draw from an empty deck. The winner is almost always the same, one turn earlier | `Game::end_turn`; 0 of 2,200 bot games and 35 of 40,000 random games ended on an empty deck | Not changed: no measurable effect, and under the current rule an optional draw with an empty deck loses the game on the spot, which the bots don't guard against |
| 8 | **Bots don't know Lilo - Bundled Up's shield.** They aim damage at her on their own turn, where the first damage is prevented | game 1539, turn 11: 3 damage from Strength of a Raging Fire into Lilo with a 1/3 Stitch beside her | Not changed: card knowledge in the target pick, a strategy piece |
| 9 | **The search forgets cards it saw go to the bottom of a deck.** `search::determinize` reshuffles the opponent's whole deck with their unknown hand, so a character just tucked by Hades - Looking for a Deal or Above the Crowd can be dealt back into their hand in the next rollout (about 1 rollout in 9) | `bot/search.rs` `determinize`, `guess/mod.rs`; Hades is in 4 proven decks | Not changed: needs a "known bottom" set in the game state and its use in three places. Worth doing for control decks |

## Engine simplifications that are not rule breaks but cost the bots options

- Abilities with only a discard as cost (Jasmine - Fearless Princess "Challenger +3 this turn", Demona -
  Imperious Spellcaster) are offered once a turn, to keep the search finite. The rules allow repeating them.
- Some choices are made by a fixed rule and never reach the bot: Aladdin & Genie's Sleight of Hand (bottoms the
  cards costing more than ink + 3), Luisa Madrigal - Confident Climber (takes damage from her most valuable
  damaged ally), Belle - Snowfield Strategist (always inks the banished character).
- Several "chosen character" effects only offer one side of the table (Piercing Attack, Mulan's Triple Shot,
  Wasabi's Twin Blades: opposing only; Shere Khan's New Incentive, Mulan - Martial Arts Master: own only).
- Medallion Weights draws after the challenge, also when the target was a location (printed: "another character").

## Suspicions, not confirmed

- **The bot parity check no longer passes on `main`.** `python rust/parity/py_bots.py cody mooo
  amber-steel-worlds circle-of-life-worlds 1 6` against `bottrace cody-v4 mooo-v4 ...` differs from line 67
  (Python ends the turn, Rust quests), before any change of this audit. The README records all 361 pairings as
  identical on 2026-12-09, so something merged on 2026-12-10 changed the `-v4` bots or the Python side. The
  engine parity check (`check.py`) is still identical.
- "Ready chosen character" effects ignore "can't ready" (Stone by Day). No proven deck holds both.
- Moving damage counters counts as removing damage for "whenever you remove damage" abilities.
- Vanish (7 legacy cards, sets 7 and 8) is parsed and does nothing.
- `eval.rs` and `principles.rs` add the printed Challenger to `challenge_damage` when they size up attackers,
  which overstates them next to Dale. These mirror the learned evaluation, so they were left alone.

## Checked and found right

Support given to an opposing character looked like a bug (19 times in 400 games) and is not: the bot does it to
lift a character to 5 strength and then banishes it with Judy Hopps - Always Vigilant or Gaston. Pluto (0
strength) challenging into a 3-strength character next to Belle - Snowfield Strategist is also on purpose: Pluto
goes to the inkwell. No bot ended a turn with the winning quests on the table in 2,260 games.

## Verification of the fixes

- New tests: `rust/tests/rules.rs` and `tests/test_engine_audit.py` (7 cases each, the same positions on both
  engines).
- All Rust tests and the Python suite pass.
- Engine parity (`rust/parity/check.py`): identical on 1,500 games over 5 pairings of named decks and 750 games
  over the pools holding every hand-written card.
- The fuzz after the fixes: 40,000 games, no violation.
- Not measured: the effect on win rates. The wasted-action fix changes about 1 game in 100 for Circle of Life.

## Follow-ups (2026-12-10, PR 199)

What was done about the open points above, in the order of the five lessons from the audit.

| # | Point | Outcome |
|---|---|---|
| 1 | The search forgot cards it saw go to the bottom of a deck (flaw 9) | Fixed. `PlayerState.known_bottom` / `known_top` hold what both players know about a deck's two ends (tucks, cards put back from the discard, Kevin, Gazelle, Safety Rope; a placeholder stands for a facedown card put under a known one; shuffles clear them). `search::determinize` and the hand-guess redeals put those cards back in place and no longer count them as possible hand cards. Rust only: the Python engine has no search that uses it |
| 1 | Bots did not know Lilo - Bundled Up's shield | Fixed in both engines: the damage pick skips a character whose next damage is prevented (`abilities::shielded`) |
| 2 | Hand-written cards outside the proven decks were unchecked | The remaining 13 were read against the printed cards. One flaw: **He Hurled His Thunderbolt** dealt its 4 damage and skipped "your Deity characters gain Challenger +2 this turn" (fixed in both engines). A new test compares cost, stats, inkable, type and seven keywords of every hand-written Core card with `lorcana/data/core_cards.json`: 91 ids, no difference. A correction to the audit: hand-written cards with abilities do carry their printed text in `rust/data/cards.json`; only the plain ones have none |
| 3 | Decisions that read card text | Six places read text. All were checked against every Core card and are right today: the "your other characters" test in `generic::your_banished` (9 cards, now `sees_own_banish`), Stone by Day in `eval.rs` (15 cards, an ability name), "inkwell are exerted" and the play-count clause in `sanity.rs`, the ability-use key, and `plan::digs`. `digs` had two false hits (Goliath - Clan Leader and Ink Amplifier, where only the opponent draws), fixed. A test lists the cards the banish test touches, so a new one fails until someone reads it |
| 4 | Choices made by a fixed rule | Belle - Snowfield Strategist's "you may" and each card of Sleight of Hand now go through `decide`, Luisa - Confident Climber's source through the new `prefer` (both engines). The default answer is the old rule, so no bot plays differently until one overrides it; the search and learned policies can now do that |
| 4 | One-sided targets | Only one changes a result: Wasabi's Twin Blades says "another chosen character" with no "may", so with no opposing character left to choose one of ours takes the damage (fixed in both engines; the default is the least valuable one that survives). The others are equal to correct play: Triple Shot is "up to", nobody gives Shere Khan's or Mulan's bonus to an opposing character, and Piercing Attack with no opposing target is already never cast |
| 4 | Discard-cost abilities once a turn (Jasmine, Demona) | Left as is. Lifting the cap lets the bots discard their hand for repeated Challenger +3; it needs a bot-side rule first |
| 5 | Bot parity failing on `main` (first suspicion) | Not a bot difference. `rust/parity/py_bots.py` carries a plain-float copy of the bots' pick, and that copy never got the fundamentals term MOOO plays with. With it added, CODY, MATT and MOOO agree with the Rust `-v4` bots move for move again |
| 5 | Checks that nobody runs | `rust/parity/ci.sh` runs the rules fuzzer, engine parity on nine deck pairs and bot parity on five in about two minutes. CI runs the Rust tests and that script on every pull request (job `engine`) |

`rulecheck` now also checks `known_bottom` and `known_top` against the real deck after every action; that check
found four places that moved deck cards around the bookkeeping while this was being written.

Verification: all Rust tests (13 in `tests/rules.rs`) and the Python suite pass; `rulecheck random` clean on
60,000 games over two seeds; `ci.sh` identical throughout; 150 judged games of CODY, MATT and MOOO and 24 of
MOOO with search on the proven decks show no wasted action. Those 150 games hold two "challenge that deals 0
damage" hits by CODY and MATT piloting Detectives (Higgins into Angel behind Resist, Pluto into Hamm). The first
is the same move in the same game on `main`; neither was looked into further.

Not measured: win rates. The search change only matters in games where a card is tucked or put on top of a deck.
