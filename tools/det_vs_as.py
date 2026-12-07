"""Optimus (Detectives) vs Megatron (Amber/Steel), Optimus always on the play.
python tools/det_vs_as.py --games 200 --out results/detectives-vs-amber-steel/run.jsonl"""
import argparse, json, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game, MAX_TURNS

A = None


def one(i):
    seed = A.seed + i
    pols = [LookaheadPolicy(seed * 13 + 1), MCTSPolicy(seed * 13 + 2)]
    g = Game([DECKS["detectives-worlds"], DECKS["amber-steel-worlds"]], pols, seed=seed, first=0, log=True)
    w = g.play_game()
    lore = [g.players[p].lore for p in (0, 1)]
    deck = [len(g.players[p].deck) for p in (0, 1)]
    if w is None:
        how = "draw/turn-cap"
    elif lore[w] >= 20:
        how = "lore"
    else:
        how = "other (deck-out?)"
    import gzip
    with gzip.open(os.path.join(os.path.dirname(A.out), "logs", f"game{i:03d}.log.gz"), "wt") as lf:
        lf.write("\n".join(g.log_lines))
    return {"i": i, "seed": seed, "winner": {0: "optimus", 1: "megatron", None: None}[w], "turns": g.turn,
            "lore": lore, "deck_left": deck, "how": how}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261207)
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    os.makedirs(os.path.join(os.path.dirname(A.out), "logs"), exist_ok=True)
    with mp.Pool() as p, open(A.out, "w") as f:
        for r in p.imap_unordered(one, range(A.games)):
            f.write(json.dumps(r) + "\n"); f.flush()
