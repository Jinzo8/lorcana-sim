#!/bin/bash
# New vs old mirror series: each deck, the current bot vs its original version, 10 Bo3 rounds (seeds from 860000)
cd "$(dirname "$0")/../../.."
for f in results/bo3-league/oldnew16/mirror-*.json; do
  t=$(basename "$f" .json)
  rust/target/release/bo3_league --entries "$f" --rounds 10 --seed 860000 --threads 4 \
    --out results/bo3-league/oldnew16/$t.jsonl > results/bo3-league/oldnew16/$t.txt 2>&1
done
