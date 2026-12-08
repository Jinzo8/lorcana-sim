"""Win odds from the hand kept after the mulligan, and deck-vs-deck matchup win rates.

Fixed-hand design: deal a hand, let the deck's mulligan choose what to keep, then replay that exact kept
hand many times against fresh shuffles (the rest of the deck, the opponent's deck and hand, play order).
The win rate over those replays estimates P(win | kept hand) with the hidden information averaged out,
so hands can be compared directly instead of through one noisy game each.

python -m handodds.sim hands --deck porfiry --opp amber-steel-worlds --hands 40 --reps 100 --out results/handodds/x.jsonl
python -m handodds.sim matrix --games 200 --out results/handodds/matrix.jsonl
--ai greedy (fast, ~0.1 s/game) | optimus (LookaheadPolicy, ~20 s/game: run on the big machine)
"""
import argparse, itertools, json, multiprocessing as mp, os, random, time
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

OPT = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all", "w": {"learned": 1}}


def make_policy(ai, seed):
    if ai == "greedy":
        return GreedyPolicy(seed)
    if ai == "optimus":
        return LookaheadPolicy(seed, **OPT)
    if ai == "megatron":
        from lorcana.mcts import MCTSPolicy
        return MCTSPolicy(seed)
    raise ValueError(ai)


def kept_hand(deck, opp, ai, seed, first):
    """The hand the deck's own mulligan keeps from a random deal (def_ids) and what it was dealt."""
    pols = [make_policy(ai, seed * 7 + 1), make_policy(ai, seed * 7 + 2)]
    g = Game([DECKS[deck], DECKS[opp]], pols, seed=seed, first=first)
    g.setup()
    return g.opening[0]["kept"], g.opening[0]["dealt"]


def play_fixed(job):
    """Play one game where player 0 starts with exactly `hand` (no mulligan). The seed depends only on the
    replay number, so every hand meets the same opponent shuffles (common random numbers)."""
    hid, deck, opp, hand, first, seed, ai = job
    pols = [make_policy(ai, seed * 31 + 1), make_policy(ai, seed * 31 + 2)]
    pols[0].mulligan = lambda g, p, h: []
    g = Game([DECKS[deck], DECKS[opp]], pols, seed=seed, first=first)
    pl = g.players[0]
    front, rest, want = [], [], list(hand)
    for u in pl.deck:
        d = g.c(u).def_id
        if d in want:
            want.remove(d); front.append(u)
        else:
            rest.append(u)
    assert not want, want
    pl.deck[:] = front + rest   # draw() pops from the front
    w = g.play_game()
    return {"hand_id": hid, "deck": deck, "opp": opp, "first": first, "winner": w, "turns": g.turn,
            "lore": [g.players[0].lore, g.players[1].lore], "opp_mull": len(g.opening[1]["bottomed"])}


def play_free(job):
    i, da, db, first, seed, ai = job
    pols = [make_policy(ai, seed * 31 + 1), make_policy(ai, seed * 31 + 2)]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=first)
    w = g.play_game()
    return {"i": i, "decks": [da, db], "first": first, "winner": w, "turns": g.turn,
            "kept": [g.opening[0]["kept"], g.opening[1]["kept"]],
            "mull": [len(g.opening[0]["bottomed"]), len(g.opening[1]["bottomed"])]}


def run(jobs, fn, out, procs):
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    t0 = time.time()
    with open(out, "a") as f, mp.Pool(procs) as pool:
        for k, r in enumerate(pool.imap_unordered(fn, jobs, chunksize=8)):
            f.write(json.dumps(r) + "\n")
            if (k + 1) % 1000 == 0:
                f.flush(); print(f"{k+1}/{len(jobs)} games, {time.time()-t0:.0f}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["hands", "matrix"])
    ap.add_argument("--deck"); ap.add_argument("--opp")
    ap.add_argument("--hands", type=int, default=40)
    ap.add_argument("--reps", type=int, default=100, help="replays per hand, half on the play")
    ap.add_argument("--games", type=int, default=200, help="matrix: games per deck pair")
    ap.add_argument("--decks", default=",".join(DECKS))
    ap.add_argument("--ai", default="greedy")
    ap.add_argument("--seed", type=int, default=9_100_000)
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.mode == "hands":
        hands_path = a.out.replace(".jsonl", "-hands.json")
        hands = []
        for h in range(a.hands):
            kept, dealt = kept_hand(a.deck, a.opp, a.ai, a.seed + 1000 * h, first=h % 2)
            hands.append({"hand_id": h, "kept": kept, "dealt": dealt, "dealt_first": h % 2})
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        json.dump({"deck": a.deck, "opp": a.opp, "ai": a.ai, "hands": hands}, open(hands_path, "w"))
        jobs = [(h["hand_id"], a.deck, a.opp, h["kept"], r % 2, a.seed + 7_000_000 + r, a.ai)
                for h in hands for r in range(a.reps)]
        random.Random(1).shuffle(jobs)
        run(jobs, play_fixed, a.out, a.procs)
    else:
        names = a.decks.split(",")
        jobs, i = [], 0
        for da, db in itertools.combinations(names, 2):
            for k in range(a.games):
                jobs.append((i, da, db, k % 2, a.seed + i, a.ai)); i += 1
        run(jobs, play_free, a.out, a.procs)


if __name__ == "__main__":
    main()
