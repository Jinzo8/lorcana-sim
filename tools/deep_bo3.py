"""Optimus vs Megatron best-of-3 matches for macro study (2026-12-08).

Each match: fresh random decks for both AIs (drawn from the pool, mirrors allowed), game 1 first player by
coin flip, the loser of each game goes first in the next. Both AIs use their current defaults.
Every game's full log is saved (gzip) with an end-of-turn snapshot of both sides:
[turn, active, unspent ink of the active player, [hand, chars, board lore, ink, lore, deck, board cost, discard] x2]
and a start-of-turn row after readying (from match ~25 on): [turn, active, lore, lore from every legal quest, legal plays, hand]

python tools/deep_bo3.py --matches 1000 --out results/deep-bo3      # resumable: skips finished matches
"""
import argparse, gzip, json, multiprocessing as mp, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.mcts import MCTSPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.abilities import lore_value

EXCLUDE = os.environ.get("DEEP_EXCLUDE", "porfiry-v1").split(",")   # porfiry-v1 is an older copy of porfiry
POOL = sorted(d for d in DECKS if d not in EXCLUDE)
TL = {}
_end = Game.end_turn


def _end_turn(self):
    tl = TL.get(id(self))
    if tl is not None:
        row = [self.turn, self.active, self.ink_available(self.active)]
        for q in (0, 1):
            pl = self.players[q]
            ch = self.chars(q)
            row.append([len(pl.hand), len(ch), sum(lore_value(self, u) for u in ch), len(pl.inkwell), pl.lore,
                        len(pl.deck), sum(self.c(u).d.cost for u in ch), len(pl.discard)])
        tl.append(row)
    return _end(self)


Game.end_turn = _end_turn
_begin = Game.begin_turn
ST = {}


def _begin_turn(self):
    r = _begin(self)
    st = ST.get(id(self))
    if st is not None:   # start of turn: lore + lore from every character that can legally quest now (= on-board lethal check)
        acts = self.legal_actions()
        q = sum(lore_value(self, a[1]) for a in acts if a[0] == "quest")
        castable = sum(1 for a in acts if a[0] in ("play", "shift", "sing"))
        st.append([self.turn, self.active, self.players[self.active].lore, q, castable, len(self.players[self.active].hand)])
    return r


Game.begin_turn = _begin_turn
A = None


def play(mid, gi, dm, do, mfirst, seed):
    pols = [MCTSPolicy(seed * 31 + 1), LookaheadPolicy(seed * 31 + 2)]   # seat 0 = Megatron, seat 1 = Optimus
    g = Game([DECKS[dm], DECKS[do]], pols, seed=seed, first=0 if mfirst else 1, log=True)
    TL[id(g)] = tl = []
    ST[id(g)] = st = []
    t0 = time.time()
    w = g.play_game()
    TL.pop(id(g), None); ST.pop(id(g), None)
    with gzip.open(os.path.join(A.out, "logs", f"m{mid:04d}_g{gi}.log.gz"), "wt") as lf:
        lf.write("\n".join(g.log_lines))
    pl = g.players
    return {"g": gi, "first": "megatron" if mfirst else "optimus", "seed": seed,
            "winner": {0: "megatron", 1: "optimus", None: None}[w], "turns": g.turn,
            "lore": [pl[0].lore, pl[1].lore], "deck_left": [len(pl[0].deck), len(pl[1].deck)],
            "ink": [len(pl[0].inkwell), len(pl[1].inkwell)], "timeline": tl, "starts": st, "secs": round(time.time() - t0, 1)}


def match(mid):
    r = random.Random(A.seed * 1000003 + mid)
    dm, do = r.choice(POOL), r.choice(POOL)
    mfirst = r.random() < 0.5
    wins = {"megatron": 0, "optimus": 0}
    games = []
    while max(wins.values()) < 2 and len(games) < 6:
        res = play(mid, len(games), dm, do, mfirst, A.seed * 100 + mid * 10 + len(games))
        games.append(res)
        if res["winner"] is None:
            continue                     # draw: replay, same first player
        wins[res["winner"]] += 1
        mfirst = res["winner"] == "optimus"   # loser goes first
    return {"match": mid, "deck_megatron": dm, "deck_optimus": do,
            "winner": max(wins, key=wins.get), "score": wins, "games": games}


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--matches", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=81208)
    ap.add_argument("--out", required=True)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    A = ap.parse_args()
    os.makedirs(os.path.join(A.out, "logs"), exist_ok=True)
    path = os.path.join(A.out, "matches.jsonl")
    done = set()
    if os.path.exists(path):
        done = {json.loads(l)["match"] for l in open(path) if l.strip()}
    jobs = [i for i in range(A.matches) if i not in done]
    print(f"{len(done)} done, {len(jobs)} to run, pool {POOL}", flush=True)
    t0 = time.time()
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as pool, open(path, "a") as f:
        for k, m in enumerate(pool.imap_unordered(match, jobs)):
            f.write(json.dumps(m) + "\n"); f.flush()
            if (k + 1) % 10 == 0:
                print(f"{k+1}/{len(jobs)} {time.time()-t0:.0f}s", flush=True)
    print("done", flush=True)
