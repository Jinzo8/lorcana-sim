# Shared principles for KRISTON and STARSCREEN (2026-12-10)

Hayden: "should we build some of these principles into the engine pieces that every bot uses", then "okay lets
actually do it just for kriston and starscreen".

`rust/src/bot/core.rs` (Python: `lorcana/core_principles.py`) holds the parts of `docs/fundamentals.md` that helped
at every weight in the KRISTON v2 tests (`results/kriston-v2/`):

- Ink 1-2: ink past the usual stop when behind late; keep the last card mid-game; don't ink a 5+ card from a hand
  with 3+ cheap ones.
- 11, board threat: a play that covers new opposing questers gets +0.3 for each.
- 12, turn order:
  - a quest by a character that has a good challenge to make first: -0.5;
  - an action, song or ability that draws before we quest: +0.3;
  - payoff conditions (`bot/conditions.rs`, from the STARSCREEN branch, Rust only): a payoff spent with its
    condition false -6 nats, a move that makes a waiting payoff's condition true +3.

Only KRISTON, KRISTON-LITE and STARSCREEN use it (`BotConfig.core = 1`). Every other bot is unchanged.

- Turning it off: append `-nocore` to the bot name (`starscreen-nocore`, `kriston-nocore+search:leaf=value`).
- Ablation: `LORCANA_PV_OFF=ink,p11,p12,cond` turns single parts off.

KRISTON-LITE plays the same moves in Python and Rust: 48 of 48 traced games are identical (`rust/parity/py_bots.py`
vs `bottrace` with `-v4` names; the Rust-only condition check is off via `LORCANA_PV_OFF=cond`). Getting there fixed
a mismatch that main already had. Rust computed KRISTON's start-of-turn assessment at the first move it scored, not
at the first decision of the turn, so after a hard-rule move (such as a challenge to stop lethal) it judged the turn
from the wrong position. It now runs at the turn's first decision, as in Python.

## Results (same seeds, paired)

| Bot | Matchup | Games | With the module | Without | Difference |
| --- | --- | --- | --- | --- | --- |
| KRISTON-LITE (no search) | Am/St vs CODY on Princess | 2,000 | 58.1% | 57.2% | +0.9 ±1.2 |
| KRISTON-LITE (no search) | Princess vs CODY on Am/St | 2,000 | 59.4% | 58.2% | +1.1 ±1.4 |
| KRISTON + search (league settings) | Circle of Life vs MOOO on Ru/Am | 1,000 | 73.0% | 74.0% | -1.0 ±1.5 |
| STARSCREEN (search) | Emerald/Ruby vs MOOO on Princess | 1,000 | 8.8% | 9.6% | -0.8 ±1.3 |

Reading:

- **Without search**, the module helps by about a point on both decks, consistent with the KRISTON v2 ablation.
- **With search**, it makes no measurable difference: both search bots are within a point, inside the noise, with
  only 42-56 of 1,000 games changing result. The search already orders the turn and checks the quests.
- **STARSCREEN's league deck** (Emerald/Ruby) is a 9% matchup against Princess, so this run says little about
  STARSCREEN. A mirror or league run would be the better test.

The bots now run on the d1 move model and deck notes (main), so these numbers aren't comparable with
`results/kriston-v2/`, which used v4.
