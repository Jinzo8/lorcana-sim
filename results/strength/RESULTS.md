# Beyond the human baseline: first round (2026-12-09)

Starting point: main after PR 76 (look-ahead AI with `human_prior` 2, the human-style default).
Two ideas built on the human policy net, each tested against that default with `h2h_all.py --sprt 0,3`
(paired blocks, every deck pairing and mirror). Both runs were stopped before the sequential test
decided, once it was clear the gain is at most a couple of points.

| Idea | Option | Games | Score vs default (95%) | SPRT log-likelihood at stop |
| --- | --- | --- | --- | --- |
| Human net picks 2 extra moves for the search to look at (the moves people play that the one-step ranking leaves out; AlphaGo-style candidate prior) | `human_k: 2` | 606 | 51.2% ± 1.6 | -2.08 after 576 (reject at -2.94) |
| Rollout opponent replies like a person: greedy gain + 3 x log P_human(move) instead of plain greedy | `human_roll: 3` | 536 | 51.3% ± 2.3 | -1.36 after 432 |

Both lean slightly positive (about +1 point) but neither is a clear gain, so the defaults are unchanged.
Speed: `human_k` adds 2 candidates on wide decisions; `human_roll` costs ~6% per decision.

Position bank screen (`bank-screen.txt`): the bank's teacher is the pre-human-prior AI, so it favours turning the
human prior down (prior 0 and 1 both score lower regret than 2) even though prior 2 won head-to-head. It can't judge
human-prior ideas; rebuild it with a stronger teacher before relying on it for this line of work.

Also fixed: `tools/position_bank.py score` crashed on the saved bank (positions pickled before `PlayerState`
gained `revealed_ink`, `ink_log`, ...); missing fields are now filled with their defaults.

Files: `h2h-humank2-stopped-606.jsonl`, `h2h-humanroll3-stopped.jsonl` (one line per game), `*-sprt.txt` (run logs).
