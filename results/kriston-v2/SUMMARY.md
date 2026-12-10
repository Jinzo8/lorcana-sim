# KRISTON v2 (2026-12-10): every principle of the full fundamentals doc

Hayden: "Let's add everything from the new fundamentals doc", then "run some non search games but weigh the
fundamentals heavy and see what changes".

KRISTON and KRISTON-LITE now use version 2 of the start-of-turn assessment (`pv: 2`, `lorcana/principles.py`,
`rust/src/bot/principles.rs`): principles 1-6 as before plus 7-17, Ink 1-2 and Mulligan 3 from
`docs/fundamentals.md`. `kriston-v1` / `kriston-lite-v1` keep the six-principle version. Python and Rust play the
same moves (48 of 48 traced games identical, `rust/parity/py_bots.py` vs `bottrace`, KRISTON-LITE vs CODY and MATT
on both seats).

| Principle | What v2 adds |
| --- | --- |
| 7 on time | early (own turn <= 5) developing counts 1.3x, and passing with a castable card costs 1.3x |
| 8 who wins if nothing changes | with even clocks a challenge counts 1.15x; the racer's safe quests count 0.75 lore (was 0.5) |
| 9 reserve | from own turn 5, playing the last card in hand onto a board their next turn can reach entirely: -0.4 |
| 10 paid off | a character's value is its future lore, card and attack, no longer its cost |
| 11 board threat | a character's value includes 0.3 per opposing quester it can banish; a play that covers new questers +0.3 each |
| 12 turn order | a quest by a character that has a good challenge (exchange > 0.5) to make: -0.5; a draw before questing +0.3 |
| 13 answers | an action, song or ability is worth the threat it removes (theirs x1.3 when defending, minus ours) |
| 14/17 payoffs | against a clock of 3 turns or less, developing counts 1.3x |
| 15 waiting | the defender's charge for a risky quest is cut to 0.4x when nothing in hand can change the board next turn |
| 16 resources | passing with any castable card (not only characters) costs 0.25 |
| Ink 1 | late (own turn 7+), behind by 3+ with 3+ cards: ink past the usual stop; own turns 4-6, last card: keep it |
| Ink 2 | with 3+ cheap cards in hand, don't ink a 5+ card |
| Mulligan 3 | a hand that keeps 4+ inkables keeps one uninkable instead of sending them all back |

Mulligan 1-2 were tried as an override (a working hand, 2+ cheap and 4+ inkables, sends back only 5+ cards) and
dropped: it cut Princess's mulligans from 2.7 to 0.7 cards and cost 3.6 points vs CODY (capping at 2-3 cards: 0.7).
The bot's own duels.ink-like mulligan stays. Rust switch to retry: `LORCANA_MULL_V=strict|cap2|cap3`.

## No search: KRISTON-LITE vs CODY (study 1 decks, seeds 1209*100000+i, 2,000 games a row, ±2.2)

`python tools/rust_bot_games.py kriston-lite@W cody <deck> <cody deck> 2000 out.jsonl` (`@W` sets the principles weight).
Paired differences on the same seeds (95% interval):

| Bot | On Am/St | vs v1 | vs MOOO | On Princess | vs v1 | vs MOOO |
| --- | --- | --- | --- | --- | --- | --- |
| MOOO (control) | 46.6% | | | 59.2% | | |
| KRISTON-LITE v1 (six principles) | 48.4% | | | 61.9% | | |
| **KRISTON-LITE v2, w=1** | **50.1%** | **+1.7 ±1.5** | **+3.5 ±1.8** | **63.5%** | **+1.6 ±1.4** | **+4.3 ±1.9** |
| v2, w=2 | 49.2% | +0.8 | +2.6 | 62.5% | +0.5 | +3.3 |
| v2, w=4 | 45.5% | -2.9 | -1.1 | 60.1% | -1.8 | +1.0 |
| v2, w=8 | 40.8% | -7.6 | -5.8 | 57.8% | -4.2 | -1.4 |

(The v1 and MOOO rows were rerun on this branch: the Shere Khan fix and MOOO's fundamentals term moved them by a
point or two from `results/kriston-lite-vs-cody/`.)

**Heavy weights:** same story as the six principles. At w=1 v2 is the best no-search bot here on both decks;
doubling the weight gives part of that back, and at 4-8 the bot gets worse than MOOO. Ablation at w=8 (`ablate/ablate-w8.txt`, one part off at a time): the new parts barely matter at heavy
weight (each within ±1 point) except principle 13, which costs Am/St 2.7 points when weighed heavily (its removal
estimate aims at the biggest quester and doesn't see every target), and principle 11, which still helps (+1.9 Am/St).
The loss at heavy weight comes from the old quest and challenge terms overriding the human model.

Ablation at w=1 (`ablate/ablate.txt`, run with the dropped mulligan override, which never fired for Am/St): ink
+1.7 / +0.9, principle 11 +0.9 / +1.0, principle 13 -0.6 on Am/St, the rest within ±0.3 (they mostly break
near-ties).

## Circle of Life (KRISTON) vs Ruby/Amethyst (MOOO), as in results/col-vs-ra/

| Run | Win rate | Paired diff |
| --- | --- | --- |
| No search, 4,000 games: MOOO / v1 / v2 | 49.4% / 51.0% / 51.6% | v2 vs v1 +0.6 ±1.1, vs MOOO +2.2 ±1.4 |
| Search (`+search`, default settings), first 1,000 seeds: v1 / MOOO / v2 | 74.1% / 73.1% / 73.5% | v2 vs v1 -0.6 ±1.9, vs MOOO +0.4 ±2.4 |

With search the principles still add nothing measurable: the 36 playouts per move already see what the principles
describe. (v1+search reproduced the old run exactly on the first 60 seeds.)

Not run here: full KRISTON (ZACH's Python search, ~20 min per 200 games) with v2. `kriston` now means v2 and
`kriston-v1` the old bot, so `batch.py --ai-a kriston` vs `--ai-a kriston-v1` on the study 1 seeds is the test.
