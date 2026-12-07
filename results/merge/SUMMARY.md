# Bringing branch claude/project-thread-8n4tn4 into main (2026-12-07)

That branch (Bo3 match memory, opponent decklist tracking, learned win-probability eval, matchup
mulligan, per-card tracking, detectives deck) had split from main before today's overlay and
all-cards work. Main's overlay, engine and card database were kept; the branch's AI work was
added on top.

| Test (h2h_all.py, paired) | Result |
| --- | --- |
| Decklist tracking on (new default) vs peeking at the opponent's real deck (main's old rollouts) | 52.5% ± 3.3 over 400 games: kept |
| Learned eval (`w: {"learned": 1}`) vs main's tuned eval | 47.0% ± 4.6 over 200 games: stays opt-in |

Other changes: rollouts no longer replay the real game's future shuffles, game-1 model mulligans no
longer read the opponent's real deck (Bo3 games 2-3 use what was seen), the overlay passes the
opponent deck from its settings as known. The learned-eval weights moved to
`lorcana/learned_weights.json` (main's `eval_weights.json` holds the tuned hand weights).
