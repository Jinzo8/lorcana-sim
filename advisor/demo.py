"""Sample positions for testing the advisor without duels.ink.

    python -m advisor.demo [--turn 7] [--seed 3]     # prints a position and the advice for it
"""
import argparse
import json

from lorcana.ai import GreedyPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

from .state import export_state


def sample_state(turn=7, seed=3, me=0):
    """Play a greedy game up to the start of `turn`'s main phase and snapshot it for player `me`."""
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], [GreedyPolicy(seed), GreedyPolicy(seed + 1)],
             seed=seed, first=0)
    g.setup()
    while g.turn < turn - 1 and not g.ended:
        g.take_turn()
    g.begin_turn()
    state = export_state(g, g.active, my_deck="porfiry" if g.active == 0 else "amber-steel-worlds",
                         opp_deck="amber-steel-worlds" if g.active == 0 else "porfiry")
    return state


def sample_mulligan_snapshot(seed=3, deck="porfiry"):
    """A duels.ink-style snapshot at our mulligan (we are player 1, going first), with a 7-card hand.
    Card pictures point at /demo-card/<id>.svg so the overlay's on-card badges can be tried on /demo."""
    import random
    from lorcana.cards import CARDS
    lib = list(DECKS[deck])
    random.Random(seed).shuffle(lib)
    hand = []
    for i, cid in enumerate(lib[:7]):
        d = CARDS[cid]
        hand.append({"id": cid, "instanceId": f"demo-{seed}-{i}", "fullName": d.full_name, "cost": d.cost,
                     "inkable": d.inkable, "type": d.type, "imageUrl": f"/demo-card/{cid}.svg"})
    side = {"lore": 0, "inkDrops": 0, "field": [], "items": [], "inkwell": [], "discard": []}
    return {"id": f"demo-mulligan-{seed}", "viewingAs": 1, "currentPlayer": 1, "firstPlayer": 1, "turnNumber": 1,
            "status": "mulligan", "mulliganState": {"currentMulliganPlayer": 1, "myDone": False},
            "myPlayer": dict(side, hand=hand, deckCount=53),
            "opponent": dict(side, handCount=7, deckCount=53), "pendingPrompts": []}


def demo_card_svg(cid):
    """A plain stand-in card picture for the test page: the card's cost and name."""
    from html import escape
    from lorcana.cards import CARDS
    d = CARDS.get(cid)
    name, cost = (d.full_name, d.cost) if d else (cid, "?")
    lines = [escape(p) for p in name.split(" - ")]
    text = "".join(f'<text x="100" y="{150 + 24 * i}" font-size="{17 if i == 0 else 13}" text-anchor="middle" '
                   f'fill="#eee" font-family="sans-serif">{t}</text>' for i, t in enumerate(lines))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="280" viewBox="0 0 200 280">'
            f'<rect x="2" y="2" width="196" height="276" rx="12" fill="#2a2f4f" stroke="#c9a94a" stroke-width="3"/>'
            f'<circle cx="30" cy="32" r="20" fill="#c9a94a"/><text x="30" y="40" font-size="22" text-anchor="middle" '
            f'fill="#111" font-family="sans-serif">{cost}</text>{text}</svg>').encode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--turn", type=int, default=7)
    ap.add_argument("--seed", type=int, default=3)
    args = ap.parse_args()
    from .advise import advise
    st = sample_state(args.turn, args.seed)
    print(json.dumps(st, indent=1)[:3000])
    print(json.dumps(advise(st), indent=1))


if __name__ == "__main__":
    main()
