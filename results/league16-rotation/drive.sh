#!/bin/bash
# Runs the rotations (regular season only, --playoff 1), up to MAX at once with 2 threads each.
# Rotation "off O": entry i pilots the deck of entry (i + O) mod 16 in results/league16/entries.json; seeds: off0 101, off4 102, off8 103, off12 104, off7 107, off13 113.
# Offsets 0 4 7 13 are the design (see README); 8 and 12 were started first and stopped part way (kept as data).
cd "$(dirname "$0")/../../rust"
MAX=${MAX:-2}
OFFS=${OFFS:-"0 4 7 13"}
BIN=${BIN:-/tmp/tgt/release/league_season}
D=../results/league16-rotation
seed_of() { case $1 in 0) echo 101;; 4) echo 102;; 8) echo 103;; 12) echo 104;; *) echo $((100+$1));; esac; }
running() { pgrep -f "league_season --entries $D/entries-off$1.json" >/dev/null; }
while true; do
  todo=0
  for o in $OFFS; do
    [ -f $D/r-off$o/DONE ] && continue
    todo=1; running $o && continue
    [ $(pgrep -fc "league_season --entries $D/") -ge $MAX ] && continue
    ( $BIN --entries $D/entries-off$o.json --seed $(seed_of $o) --out $D/r-off$o --threads 2 --playoff 1 >> $D/r-off$o.log 2>&1 && touch $D/r-off$o/DONE ) &
    sleep 2
  done
  [ $todo = 0 ] && break
  sleep 15
done
