# Overlay move choice: Rust search vs Python Optimus (2026-12-10)

Hayden asked whether the duels.ink overlay could pick its moves with the Rust port. The Rust port has no
`LookaheadPolicy` (Optimus, the overlay's AI until now). It has its own search (`rust/src/bot/search.rs`), so
this test checks that the search is at least as strong before switching.

## Test

All three AIs play the same opponent, Python MOOO (the v4 bot; Rust's `mooo-v4` plays it move for move), on
the same 96 deals: `tools/bot_league.py`'s duplicate format, seed 9100, the 8-deck pool's pairings and mirrors,
each AI in both seats and going first and second once per deal.

- Optimus: overlay settings (`top_k` 6, `samples` 6, `all_challenges`), Python. `opt_vs.py 96 9100 <out> 4`
- ZACH (`zach`, 96 playouts) and MOOO + search (`mooo+search`, 36 playouts, value leaf), Rust: `rs_jobs.py <bot>
  96 9100 > jobs.jsonl`, then `rust/target/release/games --threads 4 < jobs.jsonl`
- `score.py <results> <bot> [jobs]` prints the win rates.

| AI | Win rate vs MOOO v4 (±1.96 SE) | Going first | Going second | Paired vs Optimus (same deals) |
| --- | --- | --- | --- | --- |
| Optimus (Python) | 60.4% ± 9.8 | 32/48 | 26/48 | |
| ZACH (Rust) | 65.6% ± 9.5 | 36/48 | 27/48 | +5.2 ± 10.6 |
| **MOOO + search (Rust)** | **69.8% ± 9.2** | 39/48 | 28/48 | +9.4 ± 10.9 |

With 96 games, neither gap is significant. What the test does show is that the Rust search is no weaker than
Optimus against a shared opponent. The Rust bots also mulligan like MOOO, while Optimus uses its own mulligan, so
this compares the whole player and not only the move choice. (The overlay's mulligan advice stays the Python
learned model.)

## Speed (one advise call: move + rest-of-turn plan + scored options; 4-core cloud container)

| Position (advisor/demo.py) | Optimus (Python) | ZACH (Rust) | MOOO + search (Rust) |
| --- | --- | --- | --- |
| `sample_state(turn=7, seed=3)` | 7.1 s | 3.0 s | 1.1 s |
| `sample_state(turn=11, seed=4)`, big board | 11.4 s | 15.3 s | 4.6 s |
| `sample_board_snapshot()` | 0.6 s | 0.5 s | 0.3 s |

ZACH searches every step of the plan with 96 playouts 3 turns deep, so on big boards it is slower than Python.
MOOO + search is as strong in these tests and 2.5 to 3x faster, so it is the overlay's default
(`LORCANA_ADVISE_BOT` picks another roster bot with a search).
