# KRISTON vs MATT (2026-12-10), study 1 decks, seed 1209, first player alternates

KRISTON has no Rust port, so its games ran on the Python engine (move-for-move identical to Rust per rust/README parity).
MATT vs MATT baselines ran on the Rust engine (tools/matt_baseline_rust.py), 2,000 games each, same shuffles for the first 200.

| KRISTON deck | KRISTON win | going 1st / 2nd | MATT vs MATT, same 200 shuffles | paired diff | MATT vs MATT, 2,000 |
|---|---|---|---|---|---|
| Amethyst/Steel | 54.5% ±6.9 (109-91) | 65% / 44% | 48.0% | +6.5 ±8.6 | 44.0% |
| Princess Aggro | 65.0% ±6.6 (130-70) | 81% / 49% | 52.5% | +12.5 ±8.5 | 56.3% |

Overall KRISTON 239-161 (59.8%). Reports: k-as-report.txt, k-pr-report.txt (tools/fundamentals_report.py).
Paired diff is vs MATT piloting the same deck on the same shuffles (policy randomness differs, so not exact counterfactuals).
