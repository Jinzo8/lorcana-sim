"""Simulate many games between two decks and print statistics.

Usage: python run.py [--games N] [--deck-a porfiry] [--deck-b amber-steel-worlds] [--seed S] [--log]
"""
import argparse
import statistics
import time

from lorcana.ai import GreedyPolicy, LookaheadPolicy
AIS = {'greedy': GreedyPolicy, 'lookahead': LookaheadPolicy}
from lorcana.decks import DECKS, validate
from lorcana.engine import Game


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--deck-a", default="porfiry")
    ap.add_argument("--deck-b", default="amber-steel-worlds")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ai-a", default="greedy")
    ap.add_argument("--ai-b", default="greedy")
    ap.add_argument("--log", action="store_true", help="print the log of the first game")
    args = ap.parse_args()
    a, b = DECKS[args.deck_a], DECKS[args.deck_b]
    validate(a); validate(b)
    wins = [0, 0, 0]
    wins_otp = [0, 0]; games_otp = [0, 0]
    turns, lore_a, lore_b, missed = [], [], [], [0, 0]
    t0 = time.time()
    for i in range(args.games):
        first = i % 2
        g = Game([a, b], [AIS[args.ai_a](args.seed * 1000 + i), AIS[args.ai_b](args.seed * 2000 + i)],
                 seed=args.seed * 7919 + i, first=first, log=(args.log and i == 0))
        w = g.play_game()
        wins[2 if w is None else w] += 1
        games_otp[first] += 1
        if w == first:
            wins_otp[first] += 1
        turns.append(g.turn)
        lore_a.append(g.players[0].lore); lore_b.append(g.players[1].lore)
        missed[0] += g.players[0].missed_ink; missed[1] += g.players[1].missed_ink
        if args.log and i == 0:
            print("\n".join(g.log_lines)); print()
    n = args.games
    print(f"{args.deck_a} vs {args.deck_b}: {n} games in {time.time()-t0:.1f}s")
    print(f"  {args.deck_a} wins {wins[0]} ({100*wins[0]/n:.1f}%), {args.deck_b} wins {wins[1]} ({100*wins[1]/n:.1f}%), draws {wins[2]}")
    print(f"  {args.deck_a} on the play: {wins_otp[0]}/{games_otp[0]}; {args.deck_b} on the play: {wins_otp[1]}/{games_otp[1]}")
    print(f"  avg game length {statistics.mean(turns):.1f} turns; avg final lore {statistics.mean(lore_a):.1f} vs {statistics.mean(lore_b):.1f}")
    print(f"  missed ink drops in first 6 turns per game: {args.deck_a} {missed[0]/n:.2f}, {args.deck_b} {missed[1]/n:.2f}")


if __name__ == "__main__":
    main()
