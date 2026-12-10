# No-search dataset: Amethyst/Steel (amethyst-steel-ccq) vs Ruby/Amethyst (amethyst-ruby-glasgow), 2026-12-10

Seeds 1209*100000+i, first player alternates. Rust: 10,000 games per row (tools/rust_bot_games.py, ±1.0 pt).
Logged: the first 600 games of each KRISTON-LITE row replayed in Python with batch.py --logs (same seeds; 1,200 of
1,200 match the Rust winner and turn count). Reports: kl-as-report.txt, kl-ra-report.txt (tools/fundamentals_report.py).

| Row (A vs B) | A win | A first / second |
|---|---|---|
| KRISTON-LITE (Am/St) vs CODY (Ru/Am) | 52.0% | 56% / 48% |
| MOOO (Am/St) vs CODY (Ru/Am) | 51.7% | 56% / 47% |
| KRISTON-LITE (Ru/Am) vs CODY (Am/St) | 58.8% | 64% / 53% |
| MOOO (Ru/Am) vs CODY (Am/St) | 59.8% | 64% / 55% |
| CODY (Am/St) vs CODY (Ru/Am) | 43.7% | 49% / 39% |

**2026-12-10: these rows predate the Shere Khan ink-drop fix (results/rules-audit/REPORT.md); rerun rows in results/rules-audit/rerun/ put Am/St about 0.9 points lower.**

Files: kl-*.jsonl / mooo-*.jsonl / cody-as.jsonl (Rust, with per-turn stats: quested, challenged, chars played,
unspent ink), kl-*-logged.jsonl + kl-*-logs/ (Python logs).
