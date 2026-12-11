#!/bin/bash
# Leave-one-out feature test: FULL (MOOO-F2's flat-36 search, every feature on) vs FULL minus one feature, mirror
# matches on each deck. Usage: run.sh THREADS TAG [TAG...]   (tags: es as det ams pri col merida mickey)
cd "$(dirname "$0")/../.."
T=$1; shift
for t in "$@"; do
  rust/target/release/bo3_league --entries results/feature-ablation/entries-$t.json --focus FULL --rounds 20 \
    --seed 870000 --threads $T --out results/feature-ablation/$t.jsonl > results/feature-ablation/$t.txt 2>&1
done
