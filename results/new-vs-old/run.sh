#!/bin/bash
# New (main at 4546fa7) vs old (before PRs 38/42/39) AIs, 100 games each, same rules engine, fresh seed.
OLD_OPT='{"ai":"optimus","kw":{"lethal_defense":false,"feat":["no_sanity"]}}'
OLD_MEG='{"ai":"megatron","kw":{"ink_cap":null,"quest_lore":false,"hand_w":0,"zero_quest":true,"skip_waste":false,"choices":"raw"}}'
cd "$(dirname "$0")/../.."
time python h2h_all.py optimus "$OLD_OPT" --games 100 --seed 912000 --out results/new-vs-old/optimus-100.jsonl > results/new-vs-old/optimus-100.txt
time python h2h_all.py megatron "$OLD_MEG" --games 100 --seed 912000 --out results/new-vs-old/megatron-100.jsonl > results/new-vs-old/megatron-100.txt
