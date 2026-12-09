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


def sample_board_snapshot(turn=9, seed=5, decks=("circle-of-life-worlds", "emerald-ruby-worlds")):
    """A duels.ink-style snapshot in the middle of a sim game, from the active player's seat, for
    trying the hover info on /demo. Our remaining deck order is included, like duels.ink sends it."""
    from lorcana.cards import CARDS
    g = Game([DECKS[decks[0]], DECKS[decks[1]]], [GreedyPolicy(seed), GreedyPolicy(seed + 1)], seed=seed, first=0)
    g.setup()
    while g.turn < turn - 1 and not g.ended:
        g.take_turn()
    g.begin_turn()
    me = g.active

    def card(u, **extra):
        c = g.c(u)
        d = CARDS[c.def_id]
        return dict({"id": c.def_id, "instanceId": f"c{u}", "fullName": d.full_name, "type": d.type, "cost": d.cost,
                     "inkable": d.inkable, "lore": d.lore, "imageUrl": f"/demo-card/{c.def_id}.svg"}, **extra)

    def side(p, mine):
        pl = g.players[p]
        field = [card(u, exerted=g.c(u).exerted, damage=g.c(u).damage, justPlayed=g.c(u).entered_turn >= g.turn)
                 for u in pl.play]
        out = {"lore": pl.lore, "inkDrops": 0, "deckCount": len(pl.deck),
               "field": [c for c in field if c["type"] == "character"],
               "items": [c for c in field if c["type"] != "character"],
               # the card inked most recently is face up, as duels.ink shows ink added this turn
               "inkwell": [{"hidden": True, "exerted": g.c(u).exerted} for u in pl.inkwell[:-1]]
               + [{"hidden": False, "card": card(u, exerted=g.c(u).exerted)} for u in pl.inkwell[-1:]],
               "discard": [card(u) for u in pl.discard]}
        if mine:
            out["hand"] = [card(u) for u in pl.hand]
            out["deckOrder"] = [g.c(u).def_id for u in reversed(pl.deck)]   # duels.ink: bottom first
        else:
            out["handCount"] = len(pl.hand)
        return out

    return {"id": f"demo-board-{seed}", "viewingAs": me + 1, "currentPlayer": me + 1, "firstPlayer": 1,
            "turnNumber": (g.turn + 1) // 2, "status": "playing", "hasInkedThisTurn": False,
            "myPlayer": side(me, True), "opponent": side(1 - me, False), "pendingPrompts": []}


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
