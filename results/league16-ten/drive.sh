#!/bin/bash
# keep up to 2 seasons running at once (2 threads each), seasons 1-5, seed = k+1; DONE marker when a season finishes
cd /home/user/lorcana-sim/rust
run() { k=$1; d=../results/league16-ten/season-$k
  /tmp/tgt/release/league_season --entries ../results/league16/entries.json --seed $((k+1)) --out $d --threads ${TH:-2} --legs 2 >> $d.log 2>&1 && touch $d/DONE; }
for k in 1 2 3 4 5; do
  [ -f ../results/league16-ten/season-$k/DONE ] && continue
  while [ $(jobs -rp | wc -l) -ge 2 ]; do sleep 5; done
  run $k &
  sleep 1
done
wait
