# Emerald/Ruby human games: counts (2026-12-11)

Built with `tools/human_games.py --no-sim` from lorcana-sim/data/live-games (527 logs) + data/replays (api/ + account2/, ~8.5k replays),
then `tools/er_subset.py`. Raw data stays local (gitignored).

- all human games: 8,858 (685,021 decision lines)
- games with an Emerald/Ruby seat: 157 (159 E/R seats), 6,996 E/R-seat decisions
- source: 98 replays, 59 live (spectate/own)
- queue: S14-BO1 89, S14-BO3 24, S14-QP 23, unknown 19, core-bo3 1, core-bo1 1
- ratings: 97 games have the E/R seat's rating; 83 of them are 1600+
- E/R seat results: 81 wins / 159
- complete from start: 108
- human_agree: 5,840 candidate positions, 4,179 scored (767 human move illegal in sim, 894 single-move), --every 1

Caveat: the er_study mulligan block reports >100% send-back rates and 9.16 cards/game, so it is likely double-counting (bug in er_study, not the data).
