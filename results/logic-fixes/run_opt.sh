#!/bin/bash
# Optimus with the Emerald/Ruby control deck: fewer stacked quest-risk penalties vs default, 120 paired games
cd "$(dirname "$0")/../.."
python h2h_all.py '{"ai":"optimus","kw":{"hwm":false,"initiative":0}}' optimus --games 120 --seed 1209500 --only emerald-ruby-worlds > results/logic-fixes/opt-er-no_hwm_init.txt
python h2h_all.py '{"ai":"optimus","kw":{"mtg":false}}' optimus --games 120 --seed 1209500 --only emerald-ruby-worlds > results/logic-fixes/opt-er-mtg_off.txt
