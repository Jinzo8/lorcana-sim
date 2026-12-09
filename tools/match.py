"""One audited best-of-3 match: newest Optimus (LookaheadPolicy) vs newest Megatron (MCTSPolicy).

Each AI gets a different random deck (porfiry-v1 left out as an old copy of porfiry), kept for the whole match.
Game 1's first player is a coin flip; the loser of each game goes first in the next. Every game runs with the
rules audit (tools/rules_audit.py) and is replayable from its printed seed and first player.

python tools/match.py [--seed N] [--log-dir results/match]
"""
import argparse, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules_audit as RA
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

NAMES = ("Optimus", "Megatron")   # seat 0 = Optimus, seat 1 = Megatron for every game


def play(deck_names, seed, first):
    RA.ISSUES.clear(); RA.EX.clear()
    g = Game([DECKS[deck_names[0]], DECKS[deck_names[1]]], [LookaheadPolicy(seed), MCTSPolicy(seed + 1)],
             seed=seed, first=first, log=True)
    g._audit = True
    g.play_game()
    return g, dict(RA.ISSUES), {k: list(v) for k, v in RA.EX.items()}


def match(seed, log_dir=None):
    rng = random.Random(seed)
    pool = sorted(d for d in DECKS if d != "porfiry-v1")
    decks = rng.sample(pool, 2)
    first = rng.randrange(2)
    wins = [0, 0]
    games = []
    for i in range(3):
        gs = seed * 10 + i
        g, iss, ex = play(decks, gs, first)
        w = g.winner
        games.append(dict(game=i + 1, seed=gs, first=NAMES[first], winner=NAMES[w] if w is not None else None,
                          lore=[g.players[0].lore, g.players[1].lore], turns=g.turn, issues=iss, examples=ex))
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
            with open(os.path.join(log_dir, f"match{seed}_game{i + 1}.log"), "w") as f:
                f.write("\n".join(g.log_lines))
        if w is None:
            break
        wins[w] += 1
        if max(wins) == 2:
            break
        first = 1 - w   # loser goes first
    return dict(decks=dict(zip(NAMES, decks)), score=dict(zip(NAMES, wins)),
                winner=NAMES[wins.index(2)] if max(wins) == 2 else None, games=games)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--log-dir", default=None)
    a = ap.parse_args()
    s = a.seed if a.seed is not None else random.SystemRandom().randrange(10 ** 6)
    r = match(s, a.log_dir)
    print(f"match seed {s}  decks: Optimus={r['decks']['Optimus']}  Megatron={r['decks']['Megatron']}")
    for gm in r["games"]:
        print(f"  G{gm['game']} seed={gm['seed']} first={gm['first']} winner={gm['winner']} "
              f"lore Opt {gm['lore'][0]} - Meg {gm['lore'][1]}  turns={gm['turns']}  issues={gm['issues'] or 'none'}")
        for k, v in gm["examples"].items():
            print(f"     {k}: {v}")
    print(f"winner: {r['winner']}  score Optimus {r['score']['Optimus']} - Megatron {r['score']['Megatron']}")
