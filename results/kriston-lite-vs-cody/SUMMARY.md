# KRISTON-LITE vs CODY (2026-12-10): the principles without the search, on the Rust engine

KRISTON-LITE = MOOO (human move model's top move, guard, gain 0.3, trade 2, challenge lean 1) + the start-of-turn
principles assessment (lorcana/principles.py, rust/src/bot/principles.rs), every move nudged by w x bonus (logit per
lore, default w = 1). Python and Rust traces identical on 50 games (rust/parity/py_bots.py vs bottrace).
Study 1 decks, seeds 1209*100000+i, first player alternates, 2,000 games per row (±2.2 pts), tools/rust_bot_games.py.

Win rate of the named bot vs CODY:

| Bot | On Amethyst/Steel | On Princess Aggro |
|---|---|---|
| CODY (mirror) | 47.0% | 53.0% |
| MOOO (no principles, control) | 51.3% | 60.6% |
| KRISTON-LITE w=0.375 | 50.9% | 61.1% |
| KRISTON-LITE w=1 (default) | 49.4% | 60.8% |
| KRISTON-LITE w=2 | 47.9% | 59.2% |
| KRISTON-LITE w=4 | 45.6% | 57.9% |
| KRISTON-LITE w=8 | 41.0% | 55.5% |

Ablation at w=4 (only that part on), Am/St / Princess: quest term 40.6 / 59.9, challenge term 48.0 / 59.6,
develop (play/end) term 50.8 / 59.7. Quest term without its defender penalty: w=1 49.8 / 60.3, w=4 46.2 / 58.5.

Reading: with no search, the principles add nothing over MOOO and hurt as their weight grows; the quest term costs
the most on the defending deck. With ZACH's 2-candidate search the same layer gave +7.5 on Am/St (fundamentals.md):
the search checks the nudged move, so the principles help pick candidates but are not a move chooser on their own.
