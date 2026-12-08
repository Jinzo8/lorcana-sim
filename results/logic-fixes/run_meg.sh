#!/bin/bash
# Each Megatron fix vs Megatron with only the hard rules, 120 paired games (h2h_all.py, every deck pairing).
cd "$(dirname "$0")/../.."
BASE='{"ai":"megatron"}'
for v in end_guard dev_stop futile; do
  python h2h_all.py "{\"ai\":\"megatron\",\"kw\":{\"$v\":true}}" "$BASE" --games 120 --seed 1209000 > results/logic-fixes/meg-$v.txt
done
python h2h_all.py '{"ai":"megatron","kw":{"quest_risk":0.05}}' "$BASE" --games 120 --seed 1209000 > results/logic-fixes/meg-quest_risk.txt
# second round
python h2h_all.py '{"ai":"megatron","kw":{"dev_stop":"only"}}' "$BASE" --games 120 --seed 1209000 > results/logic-fixes/meg-dev_stop_only.txt
python h2h_all.py '{"ai":"megatron","kw":{"play_guard":true}}' megatron --games 120 --seed 1209000 > results/logic-fixes/meg-play_guard.txt
