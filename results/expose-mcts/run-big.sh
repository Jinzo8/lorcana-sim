#!/bin/bash
# MCTS with vs without the free-kill penalty: MOOO-M2's MCTS-100 bot, mirror matches on the 8 test decks, 30 Bo3 rounds (bigger test).
cd "$(dirname "$0")/../.."
for i in 0 1 2 3 4 5 6 7; do
  rust/target/release/bo3_league --entries results/expose-mcts/entries-$i.json --rounds 30 --seed 891000 --threads 4 \
    --out results/expose-mcts/big$i.jsonl > results/expose-mcts/big$i.txt 2>&1
done
