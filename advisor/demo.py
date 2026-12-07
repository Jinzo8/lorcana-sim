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
