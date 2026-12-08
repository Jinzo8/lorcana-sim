"""Head-to-head of two AI configs across every deck pairing (incl. mirrors), both seats, both play orders.

python h2h_all.py NEW OLD --games 800
python h2h_all.py NEW OLD --target 3 --games 2000     # stop once the 95% interval is within +/-3 points
python h2h_all.py megatron optimus --games 240        # the independent rival (Megatron) vs the main AI (Optimus)
Each config: {"ai": "lookahead"|"greedy"|"mcts", "kw": {policy options}, "w": {evaluation weights} | "base" | "path.json"}.
(Default weights come from lorcana/eval_weights.json; "base" = the PR #2 hand-picked set.)

Variance reduction (common random numbers): games come in blocks of 4 that share one seed, so both decks
get the exact same shuffles in all 4 games. Within a block each AI plays each deck once going first and
once going second, so the same shuffled deck and the same opening hand are played by both AIs
("duplicate" format). Card luck and matchup luck then cancel inside a block, and the error bar is
computed from block scores (paired) instead of treating games as independent coin flips.
The naive (unpaired) interval is also printed for comparison.
"""
import argparse, itertools, json, math, multiprocessing as mp
from collections import defaultdict
from lorcana.ai import BASE_W, GreedyPolicy, LookaheadPolicy, load_weights
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy
from lorcana.ismcts import ISMCTSPolicy

AIS = {"greedy": GreedyPolicy, "lookahead": LookaheadPolicy, "mcts": MCTSPolicy}
# nicknames: Optimus = the main look-ahead AI, Megatron = the independent Monte Carlo rival (lorcana/mcts.py)
AIS["optimus"], AIS["megatron"] = LookaheadPolicy, MCTSPolicy
# ISMCTS: Megatron with a search tree over its own turn (lorcana/ismcts.py)
AIS["ismcts"] = ISMCTSPolicy
ALIASES = {"optimus": {"ai": "optimus"}, "megatron": {"ai": "megatron"}, "ismcts": {"ai": "ismcts"}}
A = None


def _init(args):
    """Pool initializer: on Windows (spawn) workers re-import this module, so A must be passed in."""
    global A
    A = args
NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]


def weights(w):
    """w: dict of overrides, "base" (PR #2 hand-picked values), or a path to a weights JSON file."""
    if w == "base":
        return dict(BASE_W)
    if isinstance(w, str):
        return load_weights(w)
    return w


def config(s):
    """A JSON config, or a nickname: optimus / megatron."""
    return dict(ALIASES[s.lower()]) if s.lower() in ALIASES else json.loads(s)


def ai_name(s):
    c = config(s)
    nick = {"optimus": "Optimus", "lookahead": "Optimus", "megatron": "Megatron", "mcts": "Megatron", "ismcts": "ISMCTS"}.get(c.get("ai", "lookahead"))
    extra = {k: v for k, v in c.items() if k != "ai"}
    return nick + (" " + json.dumps(extra) if extra and nick else "") if nick else s


def make(cfg, seed):
    return AIS[cfg.get("ai", "lookahead")](seed, w=weights(cfg.get("w")), **cfg.get("kw", {}))


def one(i):
    if A.decks:
        names = A.decks.split(",")
        PAIRS[:] = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
    if A.only:
        PAIRS[:] = [x for x in PAIRS if A.only in x]
    new, old = config(A.new), config(A.old)
    block, k = divmod(i, 4)
    da, db = PAIRS[block % len(PAIRS)]
    new_seat, first = k % 2, k // 2
    # policy seeds follow the seat and the block, not the AI, so both AIs see the same rollout seeds
    pols = [make(new, (A.seed + block) * 13 + 1 + new_seat), make(old, (A.seed + block) * 13 + 2 - new_seat)]
    if new_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + block, first=first)
    w = g.play_game()
    sc = 1.0 if w == new_seat else 0.0 if w is not None else 0.5
    new_deck = da if new_seat == 0 else db
    return {"i": i, "block": block, "score": sc, "new_deck": new_deck, "pair": [da, db], "turns": g.turn}


def mean_ci(xs):
    """Mean and 95% half-width from the sample standard deviation."""
    n = len(xs)
    m = sum(xs) / n
    if n < 2:
        return m, float("nan")
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m, 1.96 * math.sqrt(var / n)


def summarize(r):
    """Paired estimate: average over complete blocks of 4 games; naive: games as independent flips."""
    blocks = defaultdict(list)
    for x in r:
        blocks[x["block"]].append(x["score"])
    full = [sum(v) / 4 for v in blocks.values() if len(v) == 4]
    m, paired = mean_ci(full)
    naive = 1.96 * math.sqrt(0.25 / len(r))
    return m, paired, naive, len(full)


def report(r, label):
    m, paired, naive, nb = summarize(r)
    print(f"{ai_name(A.new)} vs {ai_name(A.old)}: {ai_name(A.new).split()[0]} scores {100*m:.1f}% +/- {100*paired:.1f} (paired, {nb} blocks of 4)"
          f" [naive +/- {100*naive:.1f}] over {len(r)} games, avg {sum(x['turns'] for x in r)/len(r):.1f} turns{label}",
          flush=True)
    by = defaultdict(list)
    for x in r:
        by[x["new_deck"]].append(x["score"])
    print(f"  by {ai_name(A.new).split()[0]}'s deck: " + ", ".join(f"{d} {100*sum(v)/len(v):.0f}% ({len(v)})" for d, v in by.items()))
    # per deck pairing: the new AI's score over whole blocks, where both AIs played both sides of the pairing,
    # so deck strength cancels and what is left is the AI difference in that matchup
    mu = defaultdict(lambda: defaultdict(list))
    for x in r:
        mu[tuple(x["pair"])][x["block"]].append(x["score"])
    print(f"  by pairing ({ai_name(A.new).split()[0]}'s edge, both sides played by both AIs):")
    for pair, blocks in sorted(mu.items()):
        full = [sum(v) / 4 for v in blocks.values() if len(v) == 4]
        if full:
            m, ci = mean_ci(full)
            print(f"    {pair[0]:22s} vs {pair[1]:22s} {100*m:5.1f}% +/- {100*ci:4.1f} ({4*len(full)} games)")

def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("new"); ap.add_argument("old")
    ap.add_argument("--games", type=int, default=200, help="games (max games with --target)")
    ap.add_argument("--seed", type=int, default=777000)
    ap.add_argument("--target", type=float, default=0.0,
                    help="stop early once the paired 95%% half-width is at most this many points")
    ap.add_argument("--chunk", type=int, default=120, help="games per round with --target (multiple of 4)")
    ap.add_argument("--out", help="write one JSON line per game here")
    ap.add_argument("--only", help="only deck pairings that include this deck")
    ap.add_argument("--decks", help="comma-separated deck pool (default: every deck)")
    A = ap.parse_args()
    if A.decks:
        names = A.decks.split(",")
        PAIRS[:] = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
    if A.only:
        PAIRS[:] = [x for x in PAIRS if A.only in x]
    r = []
    with mp.Pool(initializer=_init, initargs=(A,)) as p:
        if A.target:
            start = 0
            while start < A.games:
                n = min(A.chunk, A.games - start)
                r += p.map(one, range(start, start + n), chunksize=2)
                start += n
                m, paired, _, nb = summarize(r)
                print(f"  ...{len(r)} games: {100*m:.1f}% +/- {100*paired:.1f}", flush=True)
                if nb >= 10 and 100 * paired <= A.target:
                    break
        else:
            r = p.map(one, range(A.games), chunksize=2)
    report(r, "")
    if A.out:
        with open(A.out, "w") as f:
            for x in r:
                f.write(json.dumps(x) + "\n")


if __name__ == "__main__":
    main()
