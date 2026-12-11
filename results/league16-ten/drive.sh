#!/bin/bash
# up to MAX seasons at once (2 threads each), seasons 1-5, seed = k+1; skips seasons already DONE or already running
cd /home/user/lorcana-sim/rust
MAX=${MAX:-3}
running() { pgrep -f "league_season --entries ../results/league16/entries.json --seed $1 " >/dev/null; }
run() { k=$1; d=../results/league16-ten/season-$k
  /tmp/tgt/release/league_season --entries ../results/league16/entries.json --seed $((k+1)) --out $d --threads 2 --legs 2 >> $d.log 2>&1 && touch $d/DONE; }
while true; do
  todo=0
  for k in 1 2 3 4 5; do
    [ -f ../results/league16-ten/season-$k/DONE ] && continue
    todo=1
    running $((k+1)) && continue
    [ $(pgrep -fc "league_season --entries") -ge $MAX ] && continue
    run $k & sleep 2
  done
  [ $todo = 0 ] && break
  sleep 10
done
