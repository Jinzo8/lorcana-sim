#!/bin/bash
# usage: run.sh NAME BOT  -> results/er-vs-as-human/bench/NAME.jsonl ; hero on E/R Portugal on the play vs mooo+search:expose=0 A/S, seed 46, 100 deals
cd "$(dirname "$0")/../../rust"
N=${3:-100}
echo "[{\"name\":\"H\",\"bot\":\"$2\",\"deck\":\"emerald-ruby-portugal\"},{\"name\":\"MOOO-NOEXPOSE\",\"bot\":\"mooo+search:expose=0\",\"deck\":\"amber-steel-worlds\"}]" > results/er-vs-as-human/bench/$1.entries.json
rm -f results/er-vs-as-human/bench/$1.jsonl
echo "{\"a\":\"H\",\"b\":\"MOOO-NOEXPOSE\"}" > results/er-vs-as-human/bench/$1.games.jsonl
./target/release/tourney_swap --games results/er-vs-as-human/bench/$1.games.jsonl --entries results/er-vs-as-human/bench/$1.entries.json --a-first --no-swap --n $N --seed ${4:-46} --out results/er-vs-as-human/bench/$1.jsonl --threads 4 > results/er-vs-as-human/bench/$1.log 2>&1
python3 -c "
import json;r=[json.loads(l) for l in open('results/er-vs-as-human/bench/$1.jsonl')];print('$1',len(r),sum(x['w'] for x in r))"
