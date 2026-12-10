#!/bin/bash
# run seasons in order until time budget; each season seed = k+1
cd /home/user/lorcana-sim/rust
end=$(( $(date +%s) + ${1:-560} ))
for k in 1 2 3 4 5; do
  d=../results/league16-ten/season-$k
  if [ -f $d/DONE ]; then continue; fi
  left=$(( end - $(date +%s) )); [ $left -le 5 ] && exit 0
  timeout $left /tmp/tgt/release/league_season --entries ../results/league16/entries.json --seed $((k+1)) --out $d --threads 4 --legs ${LEGS:-2} > $d.log 2>&1
  rc=$?
  if [ $rc -eq 0 ]; then touch $d/DONE; echo "season $k done"; else echo "season $k paused rc=$rc"; exit 0; fi
done
