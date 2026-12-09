"""Megatron vs Optimus series with random decks, newest DEFAULT configs of both AIs, loser goes first (Megatron starts game 1).

Every game is played BOTH ways (Megatron first and Optimus first) on the same decks and the same shuffles,
in parallel. The official series then chains through them: game 1 uses the Megatron-first copy, and each
later game uses the copy where the previous game's loser goes first. The unused copies form a paired
(duplicate-format) data set for measuring first-player advantage with shared card luck cancelled.

python tools/mvo_series.py --games 300 --out results/mvo-series-2026-12-09      # resumable: skips finished jobs
"""
import argparse, gzip, json, multiprocessing as mp, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

from lorcana.abilities import lore_value

EXCLUDE = os.environ.get("SERIES_EXCLUDE", "").split(",")   # e.g. emerald-ruby-worlds
POOL = sorted(d for d in DECKS if d not in EXCLUDE)
TL = {}
_end = Game.end_turn


def _end_turn(self):
    tl = TL.get(id(self))
    if tl is not None:   # snapshot at the end of every turn: hand, board, board lore, inkwell, lore, deck
        row = [self.turn, self.active]
        for q in (0, 1):
            pl = self.players[q]
            ch = self.chars(q)
            row.append([len(pl.hand), len(ch), sum(lore_value(self, u) for u in ch), len(pl.inkwell), pl.lore,
                        len(pl.deck), sum(self.c(u).d.cost for u in ch)])
        tl.append(row)
    return _end(self)


Game.end_turn = _end_turn
# "maximum logic" settings (slower than the defaults)
# newest models = each AI's current defaults (Optimus: human_prior 2, tcg P1-P4/P9; Megatron: 12-08 fixes)
OPTIMUS = {}
MEGATRON = {}
A = None


def decks_for(i):
    r = random.Random(A.seed * 1000003 + i)
    return r.choice(POOL), r.choice(POOL)   # Megatron's deck, Optimus's deck (mirrors allowed)


def one(job):
    i, mfirst = job
    dm, do = decks_for(i)
    seed = A.seed + i
    pols = [MCTSPolicy(seed * 31 + 1, **MEGATRON), LookaheadPolicy(seed * 31 + 2, **OPTIMUS)]  # seat 0 = Megatron
    g = Game([DECKS[dm], DECKS[do]], pols, seed=seed, first=0 if mfirst else 1, log=True)
    TL[id(g)] = tl = []
    t0 = time.time()
    w = g.play_game()
    TL.pop(id(g), None)
    tag = f"g{i:04d}_{'M' if mfirst else 'O'}"
    with gzip.open(os.path.join(A.out, "logs", tag + ".log.gz"), "wt") as lf:
        lf.write("\n".join(g.log_lines))
    pl = g.players
    return {"i": i, "first": "megatron" if mfirst else "optimus", "seed": seed,
            "deck_megatron": dm, "deck_optimus": do,
            "winner": {0: "megatron", 1: "optimus", None: None}[w], "turns": g.turn,
            "lore": [pl[0].lore, pl[1].lore], "deck_left": [len(pl[0].deck), len(pl[1].deck)],
            "ink": [len(pl[0].inkwell), len(pl[1].inkwell)] if hasattr(pl[0], "inkwell") else None,
            "timeline": tl,   # [turn, active, [hand, chars, board_lore, ink, lore, deck, board_cost] x2]
            "secs": round(time.time() - t0, 1)}


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=20261209)
    ap.add_argument("--out", required=True)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--limit", type=int, default=0, help="stop after this many new jobs (0 = all)")
    A = ap.parse_args()
    os.makedirs(os.path.join(A.out, "logs"), exist_ok=True)
    path = os.path.join(A.out, "games.jsonl")
    done = set()
    if os.path.exists(path):
        for ln in open(path):
            if ln.strip():
                r = json.loads(ln); done.add((r["i"], r["first"] == "megatron"))
    # game order: both copies of game i before game i+1, so the series can be resolved in prefix order
    jobs = [(i, m) for i in range(A.games) for m in (True, False) if (i, m) not in done]
    if A.limit:
        jobs = jobs[:A.limit]
    print(f"{len(done)} done, {len(jobs)} to run", flush=True)
    t0 = time.time()
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as pool, open(path, "a") as f:
        for k, r in enumerate(pool.imap_unordered(one, jobs)):
            f.write(json.dumps(r) + "\n"); f.flush()
            if (k + 1) % 20 == 0:
                print(f"{k+1}/{len(jobs)} {time.time()-t0:.0f}s", flush=True)
