#!/bin/bash
# Deck notes test: the full bot with and without deck notes on a deck that has notes (Circle of Life, Emerald/Ruby),
# each against the full bot on the other test decks. 8 Bo3 rounds, seed 880000.
cd "$(dirname "$0")/../.."
for t in col er; do
  for who in NOTES NONOTES; do
    rust/target/release/bo3_league --entries results/notes-test/entries-$t.json --focus $who-$t --rounds 8 \
      --seed 880000 --threads 4 --out results/notes-test/$who-$t.jsonl > results/notes-test/$who-$t.txt 2>&1
  done
done
