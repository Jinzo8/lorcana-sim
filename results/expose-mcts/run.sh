#!/bin/bash
# MCTS with vs without the free-kill penalty: MOOO-M2's MCTS-100 bot, mirror matches on the 8 test decks, 10 Bo3 rounds.
cd "$(dirname "$0")/../.."
for i in 0 1 2 3 4 5 6 7; do
  rust/target/release/bo3_league --entries results/expose-mcts/entries-$i.json --rounds 10 --seed 890000 --threads 4 \
    --out results/expose-mcts/deck$i.jsonl > results/expose-mcts/deck$i.txt 2>&1
done
