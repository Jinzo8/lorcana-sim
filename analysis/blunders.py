"""Count wasted turns in a sim100 run: a non-final turn that ended with an affordable character still in hand."""
import json, sys
from lorcana.cards import CARDS
NAME = {c.full_name: c for c in CARDS.values()}
for path in sys.argv[1:]:
    res = [json.loads(l) for l in open(path)]
    turns = waste = nothing = 0
    for r in res:
        for t in r["audit"][:-1]:
            turns += 1
            chars = [n for n in t["unplayed_affordable"] if NAME[n].type == "character" and NAME[n].id != "14-15"]
            if chars:
                waste += 1
            if not t["acts"] or t["acts"] == ["ink"]:
                nothing += 1
    print(f"{path}: {turns} turns; ended with a playable character still in hand: {waste} ({100*waste/turns:.1f}%); "
          f"did nothing but ink: {nothing}; avg unspent ink {sum(t['unspent'] for r in res for t in r['audit'])/sum(len(r['audit']) for r in res):.2f}")
