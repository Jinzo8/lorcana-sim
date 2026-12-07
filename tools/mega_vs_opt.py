"""Megatron (MCTSPolicy) vs Optimus (LookaheadPolicy), Detectives vs Amber/Steel, decks swap every game.

Rules (Hayden, 2026-12-07): the AIs swap decks every game; the loser of the previous game goes first in the
next one; Megatron goes first in game 1. A draw (turn cap) passes the play to the player who was second.

Loser-goes-first makes every game depend on the one before it, so one chain of 3,000 games can only use one
core. The run is split into --chains independent chains (one per core), each following the same rules from
its own game 1 (Megatron first, Megatron on deck A). Game k of chain c uses seed --seed + c * 100000 + k.

python tools/mega_vs_opt.py --games 3000 --chains 4 --out results/mega-vs-opt-3000/games.jsonl
"""
import argparse, gzip, json, multiprocessing as mp, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

A = None
NAMES = ("megatron", "optimus")


def play(seed, mega_deck, first_name, logdir, tag):
    """Seat 0 is always Megatron. Returns the per-game record."""
    opt_deck = A.deck_b if mega_deck == A.deck_a else A.deck_a
    pols = [MCTSPolicy(seed * 13 + 2), LookaheadPolicy(seed * 13 + 1)]
    first = NAMES.index(first_name)
    g = Game([DECKS[mega_deck], DECKS[opt_deck]], pols, seed=seed, first=first, log=bool(logdir))
    g.track = {}
    t0 = time.time()
    w = g.play_game()
    lore = [g.players[p].lore for p in (0, 1)]
    if w is None:
        how = "draw"
    elif lore[w] >= 20:
        how = "lore"
    else:
        how = "deck-out"
    if logdir:
        with gzip.open(os.path.join(logdir, f"{tag}.log.gz"), "wt") as lf:
            lf.write("\n".join(g.log_lines))
    t = g.track
    P = lambda x: dict(zip(NAMES, x))
    return {
        "seed": seed, "first": first_name, "winner": None if w is None else NAMES[w], "how": how,
        "deck": P([mega_deck, opt_deck]), "turns": g.turn, "lore": P(lore),
        "ink": P([len(g.players[p].inkwell) for p in (0, 1)]),
        "missed_ink": P([g.players[p].missed_ink for p in (0, 1)]),
        "deck_left": P([len(g.players[p].deck) for p in (0, 1)]),
        "mulligan": P(t.get("mulligan", [0, 0])), "opening": P(t.get("opening", [[], []])),
        "plays": P(t.get("plays", [[], []])), "quest_lore": P(t.get("quest_lore", [{}, {}])),
        "secs": round(time.time() - t0, 1),
    }


def chain(c, n):
    out = f"{A.out[:-6]}.chain{c}.jsonl"
    done = []
    if os.path.exists(out):                      # resume an interrupted chain
        done = [json.loads(l) for l in open(out) if l.strip()]
    first, mega_deck = "megatron", A.deck_a
    for r in done:
        first = [x for x in NAMES if x != (r["winner"] or r["first"])][0]
        mega_deck = A.deck_b if r["deck"]["megatron"] == A.deck_a else A.deck_a
    with open(out, "a") as f:
        for k in range(len(done), n):
            r = play(A.seed + c * 100000 + k, mega_deck, first, A.logdir, f"c{c}g{k:04d}")
            r.update(chain=c, game=k)
            f.write(json.dumps(r) + "\n"); f.flush()
            first = [x for x in NAMES if x != (r["winner"] or r["first"])][0]
            mega_deck = A.deck_b if mega_deck == A.deck_a else A.deck_a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=3000)
    ap.add_argument("--chains", type=int, default=os.cpu_count())
    ap.add_argument("--seed", type=int, default=20261208)
    ap.add_argument("--deck-a", default="amber-steel-worlds", help="Megatron's deck in game 1 of each chain")
    ap.add_argument("--deck-b", default="detectives-worlds")
    ap.add_argument("--no-logs", action="store_true")
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    A.logdir = None if A.no_logs else os.path.join(os.path.dirname(A.out), "logs")
    if A.logdir:
        os.makedirs(A.logdir, exist_ok=True)
    per = [A.games // A.chains + (c < A.games % A.chains) for c in range(A.chains)]
    procs = [mp.Process(target=chain, args=(c, per[c])) for c in range(A.chains)]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
