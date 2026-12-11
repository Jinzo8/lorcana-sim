#!/usr/bin/env bash
# The engine's safety nets in one run (about 3 minutes after the build). CI runs it on every pull request
# (.github/workflows/tests.yml); locally, from anywhere: rust/parity/ci.sh
#   1. the rules fuzzer: random games over every Core card, and bot games, checked after every action
#   2. engine parity: Python and Rust play the same random games, every decision compared
#   3. bot parity: CODY, MATT and MOOO (v4) pick the same move in Python and Rust, and so does MOOO with DEVEN's
#      card-text features ("mooo-deven": ability value, IR keep value, search over effect choices)
#   4. overlay advice parity: the overlay's whole answer from Rust matches the Python one (rust/parity/advise_full.py)
# Needs the release binaries: cd rust && cargo build --release (CI builds without LTO to save time).
set -euo pipefail
cd "$(dirname "$0")/../.."
BIN=rust/target/release

echo "== rules fuzzer"
$BIN/rulecheck random 1 5000
$BIN/rulecheck bots 1 60

echo "== IR tags (rust/data/ir_tags.json, DEVEN's ability values) match the Python cards"
python3 rust/tools/gen_ir_tags.py --out "${TMPDIR:-/tmp}/ir_tags.json" > /dev/null
cmp -s "${TMPDIR:-/tmp}/ir_tags.json" rust/data/ir_tags.json || { echo "rust/data/ir_tags.json is stale: python rust/tools/gen_ir_tags.py"; exit 1; }

echo "== engine parity"
# decks that between them hold every hand-written card
while read -r pool; do
  python3 rust/parity/check.py --games 60 --deck-a "$pool" --deck-b "$pool"
done < <(python3 rust/parity/pools.py handwritten)
python3 rust/parity/check.py --games 100 --deck-a amber-steel-worlds --deck-b circle-of-life-worlds
python3 rust/parity/check.py --games 100 --deck-a detectives-worlds --deck-b amethyst-steel-ccq
python3 rust/parity/check.py --games 100 --deck-a emerald-steel-mexico --deck-b amethyst-ruby-glasgow
python3 rust/parity/check.py --games 100 --deck-a princess-aggro-worlds --deck-b amber-amethyst-glasgow

echo "== bot parity"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
bots() {
  python3 rust/parity/py_bots.py "$1" "$2" "$3" "$4" 1 5 > "$tmp/py.txt"
  $BIN/bottrace "$1-v4" "$2-v4" "$3" "$4" 1 5 > "$tmp/rs.txt"
  if ! cmp -s "$tmp/py.txt" "$tmp/rs.txt"; then
    echo "BOTS DIVERGED: $*"
    diff "$tmp/py.txt" "$tmp/rs.txt" | head -6
    exit 1
  fi
  echo "IDENTICAL: $* ($(wc -l < "$tmp/py.txt") trace lines)"
}
bots cody mooo amber-steel-worlds circle-of-life-worlds
bots mooo matt detectives-worlds amethyst-steel-ccq
bots matt cody princess-aggro-worlds emerald-amethyst-red
bots mooo mooo amethyst-ruby-glasgow emerald-steel-mexico
bots cody matt amber-amethyst-glasgow amber-steel-worlds
bots mooo-deven mooo-deven amber-amethyst-glasgow amethyst-ruby
bots mooo-deven cody circle-of-life-worlds detectives-worlds

echo "== overlay advice parity"
python3 rust/parity/advise_full.py --n 20
echo "all checks passed"
