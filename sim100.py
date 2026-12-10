"""Sim a mixed set of games across every deck pairing, keep full logs and per-turn decision stats.

python sim100.py --games 100 --out results/sim100-baseline [--kw '{}'] [--w '{}']
Writes <out>.jsonl (one line per game, with per-turn stats) and <out>-logs.txt (all game logs).
"""
import argparse, itertools, json, multiprocessing as mp, os, time, traceback
from collections import Counter, defaultdict

from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS, EXTRA_DECKS, deck_pool

ALL_DECKS = {**DECKS, **EXTRA_DECKS}
from lorcana.engine import Game, GameOver

A = None


class AuditGame(Game):
    """Game that records per-turn ink use and inking decisions."""
    def take_turn(self):
        self.begin_turn()
        p = self.active
        pl = self.players[p]
        start_ink = self.ink_available(p)
        start_lore = pl.lore
        hand_inkable = any(self.c(u).d.inkable for u in pl.hand)
        pol = self.policies[p]
        acts_taken = []
        try:
            while True:
                actions = self.legal_actions()
                act = pol.choose_action(self, p, actions)
                if act[0] == "end":
                    break
                acts_taken.append(act[0])
                self.do(act)
        finally:
            if self.logging:
                total_ink = len(pl.inkwell) + pl.ink_drops
                unspent = self.ink_available(p)
                # cheapest card still in hand that we could have afforded with the unspent ink
                playable_left = [self.c(u).d.full_name for u in pl.hand
                                 if self.c(u).d.type in ("character", "action") and self.char_cost(p, u, self.c(u).d.cost) <= unspent]
                self.audit.append({"turn": self.turn, "p": p, "ink_total": total_ink, "unspent": unspent,
                                   "inked": pl.inked, "had_inkable": hand_inkable or pl.inked,
                                   "lore_gain": pl.lore - start_lore, "acts": acts_taken,
                                   "hand": len(pl.hand), "hand_names": [self.c(u).d.full_name for u in pl.hand], "unplayed_affordable": playable_left,
                                   "board": [len(self.chars(0)), len(self.chars(1))]})
        self.end_turn()


def one(job):
    i, da, db, first = job
    new = json.loads(A.kw)
    pols = [LookaheadPolicy(i * 31 + 1, w=json.loads(A.w), **new), LookaheadPolicy(i * 31 + 2, w=json.loads(A.w), **new)]
    g = AuditGame([ALL_DECKS[da], ALL_DECKS[db]], pols, seed=A.seed + i, first=first, log=True)
    g.audit = []
    err = None
    try:
        g.play_game()
    except Exception:
        err = traceback.format_exc()
    return {"i": i, "deck_a": da, "deck_b": db, "first": first, "winner": g.winner, "turns": g.turn,
            "lore": [g.players[0].lore, g.players[1].lore], "missed_ink": [g.players[0].missed_ink, g.players[1].missed_ink],
            "audit": g.audit, "error": err, "log": g.log_lines}


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--seed", type=int, default=424242)
    ap.add_argument("--kw", default="{}")
    ap.add_argument("--w", default="{}")
    ap.add_argument("--out", default="results/sim100-baseline")
    ap.add_argument("--decks", default="proven", help="proven (default, decks.PROVEN_DECKS), classic (decks.DECKS) or a,b,..")
    A = ap.parse_args()
    names = deck_pool(A.decks)
    pairs = list(itertools.combinations(names, 2)) + [(n, n) for n in names]   # every pairing + every mirror
    jobs = [(i, *pairs[i % len(pairs)], (i // len(pairs)) % 2) for i in range(A.games)]
    t0 = time.time()
    with mp.Pool() as pool:
        res = pool.map(one, jobs, chunksize=1)
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    with open(A.out + ".jsonl", "w") as f, open(A.out + "-logs.txt", "w") as lf:
        for r in res:
            f.write(json.dumps({k: v for k, v in r.items() if k != "log"}) + "\n")
            lf.write(f"===== game {r['i']}: {r['deck_a']} (P0) vs {r['deck_b']} (P1), P{r['first']} first, winner P{r['winner']} =====\n")
            lf.write("\n".join(r["log"]) + "\n" + (r["error"] or "") + "\n")
    errs = [r for r in res if r["error"]]
    print(f"{len(res)} games in {time.time()-t0:.0f}s, errors: {len(errs)}")
    by = defaultdict(lambda: [0, 0, 0])
    for r in res:
        k = (r["deck_a"], r["deck_b"])
        by[k][0 if r["winner"] == 0 else 1 if r["winner"] == 1 else 2] += 1
    for k, v in by.items():
        print(f"  {k[0]:>20} vs {k[1]:<20} {v[0]}-{v[1]} (draws {v[2]})")
    fw = sum(1 for r in res if r["winner"] == r["first"])
    print(f"first player wins {fw}/{len(res)}; avg turns {sum(r['turns'] for r in res)/len(res):.1f}")
    au = [t for r in res for t in r["audit"]]
    early = [t for t in au if t["turn"] <= 12]
    print(f"turns audited {len(au)}; turns 1-12 with no ink though inkable in hand: "
          f"{sum(1 for t in early if not t['inked'] and t['had_inkable'])}/{len(early)}")
    print(f"avg unspent ink per turn: {sum(t['unspent'] for t in au)/len(au):.2f}; "
          f"turns that ended with an affordable card unplayed: {sum(1 for t in au if t['unplayed_affordable'])}")
    if errs:
        print(errs[0]["error"])


if __name__ == "__main__":
    main()
