#!/bin/bash
# Round 4: each new idea vs the current AI, 1,000 games over all 15 deck pairings (both seats, both
# play orders). Per-game results go to results/round4/games/*.jsonl, so a rerun resumes where it stopped.
cd "$(dirname "$0")/../.."
G=results/round4/games; mkdir -p $G
OUT=results/round4/h2h-tests.txt
t() { if ! grep -qF "$1" $OUT 2>/dev/null; then python3 h2h_all.py "$1" '{"kw":{}}' --games 1000 --seed $3 --out $G/$2.jsonl >> $OUT; fi; }
t '{"kw":{"samples":4,"top_k":4}}' more-guesses 4100000
t '{"kw":{"prune":true}}' prune 4100000
t '{"kw":{"noise_roll":1.0}}' noisy-playouts 4100000
t '{"w":{"burst":0.15}}' burst 4100000
t '{"kw":{"role":0.5}}' role 4100000
[ -f lorcana/mull_tables.json ] || { python3 gen_openers.py --games 3000 --out results/round4/keep7-all-decks.jsonl --resume \
  && python3 build_mull_tables.py results/round4/keep7-all-decks.jsonl; }
t '{"kw":{"mull":"tables"}}' mull-tables-game1 4300000
t '{"kw":{"mull":"tables-known"}}' mull-tables-known 4300000
