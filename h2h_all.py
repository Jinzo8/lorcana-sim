"""Head-to-head of two AI configs across every deck pairing (incl. mirrors), both seats, both play orders.

python h2h_all.py NEW OLD --games 800
python h2h_all.py NEW OLD --target 3 --games 2000     # stop once the 95% interval is within +/-3 points
python h2h_all.py megatron optimus --games 240        # the independent rival (Megatron) vs the main AI (Optimus)
python h2h_all.py NEW OLD --sprt 0,3 --games 2000     # stop as soon as the evidence says "no gain" or "+3 points"
Each config: {"ai": "lookahead"|"greedy"|"mcts", "kw": {policy options}, "w": {evaluation weights} | "base" | "path.json"}.
(Default weights come from lorcana/eval_weights.json; "base" = the PR #2 hand-picked set.)

Variance reduction (common random numbers): games come in blocks of 4 that share one seed, so both decks
get the exact same shuffles in all 4 games. Within a block each AI plays each deck once going first and
once going second, so the same shuffled deck and the same opening hand are played by both AIs
("duplicate" format). Card luck and matchup luck then cancel inside a block, and the error bar is
computed from block scores (paired) instead of treating games as independent coin flips.
The naive (unpaired) interval is also printed for comparison.
"""
import argparse, itertools, json, math, multiprocessing as mp, os
from collections import defaultdict
from lorcana.ai import BASE_W, GreedyPolicy, HumanPolicy, LookaheadPolicy, load_weights
from lorcana.bots import bot_config
from lorcana.decks import DECKS, EXTRA_DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy
from lorcana.ismcts import ISMCTSPolicy

AIS = {"greedy": GreedyPolicy, "lookahead": LookaheadPolicy, "mcts": MCTSPolicy}
# nicknames: Optimus = the main look-ahead AI, Megatron = the independent Monte Carlo rival (lorcana/mcts.py)
AIS["optimus"], AIS["megatron"] = LookaheadPolicy, MCTSPolicy
# ISMCTS: Megatron with a search tree over its own turn (lorcana/ismcts.py)
AIS["ismcts"] = ISMCTSPolicy
# human: no search, plays the human move model's top move (lorcana/humannet.py, tools/human_policy2.py)
AIS["human"] = HumanPolicy
ALIASES = {"optimus": {"ai": "optimus"}, "megatron": {"ai": "megatron"}, "ismcts": {"ai": "ismcts"}, "human": {"ai": "human"}}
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
    """A JSON config, or a nickname: optimus / megatron / greedy / lookahead / mcts, or a bot (cody / mooo / matt /
    zach, lorcana/bots.py)."""
    bot = bot_config(s)
    if bot is not None:
        return bot
    if s.lower() in ALIASES:
        return dict(ALIASES[s.lower()])
    if s.lower() in AIS:
        return {"ai": s.lower()}
    return json.loads(s)


def ai_name(s):
    if bot_config(s) is not None:
        return s.upper()
    c = config(s)
    nick = {"optimus": "Optimus", "lookahead": "Optimus", "megatron": "Megatron", "mcts": "Megatron", "ismcts": "ISMCTS", "human": "Human-net"}.get(c.get("ai", "lookahead"))
    extra = {k: v for k, v in c.items() if k != "ai"}
    return nick + (" " + json.dumps(extra) if extra and nick else "") if nick else s


def make(cfg, seed):
    pol = AIS[cfg.get("ai", "lookahead")](seed, w=weights(cfg.get("w")), **cfg.get("kw", {}))
    if cfg.get("mull_style"):   # named bots: how they read the opponent's colours at the mulligan (lorcana/matchup.py)
        pol.mull_style = cfg["mull_style"]
    if cfg.get("mull_human") is not None:   # named bots: mulligan like duels.ink players at this temperature
        pol.mull_human = cfg["mull_human"]
    return pol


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
    g = Game([{**DECKS, **EXTRA_DECKS}[da], {**DECKS, **EXTRA_DECKS}[db]], pols, seed=A.seed + block, first=first)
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


def sprt_llr(scores, p0, p1):
    """Log-likelihood ratio of H1 (mean block score p1) vs H0 (p0), normal approximation over block scores.
    The same generalized SPRT that chess-engine test farms run on paired game results: block scores
    (0, .25, .5, .75, 1) are roughly normal with a variance estimated from the data."""
    n = len(scores)
    if n < 2:
        return 0.0
    m = sum(scores) / n
    var = sum((x - m) ** 2 for x in scores) / (n - 1)
    var = max(var, 1e-4)   # all blocks equal (e.g. an A/A test) would divide by zero
    return n * (p1 - p0) * (2 * m - p0 - p1) / (2 * var)


def sprt_bounds(alpha, beta):
    """Wald's stopping bounds: accept H0 below lo, accept H1 above hi."""
    return math.log(beta / (1 - alpha)), math.log((1 - beta) / alpha)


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
    ap.add_argument("--sprt", help="P0,P1 in points above 50%%: stop once a sequential test decides between "
                    "'NEW scores 50+P0%%' (no gain) and '50+P1%%' (a real gain), e.g. 0,3. --games is the cap")
    ap.add_argument("--alpha", type=float, default=0.05, help="SPRT false-positive rate")
    ap.add_argument("--beta", type=float, default=0.05, help="SPRT false-negative rate")
    ap.add_argument("--sprt-step", type=int, default=0,
                    help="SPRT: blocks between decisions (default: one full rotation of deck pairings, so every "
                         "decision rests on the same mix of matchups)")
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
        if A.sprt:
            p0, p1 = (0.5 + float(x) / 100 for x in A.sprt.split(","))
            lo, hi = sprt_bounds(A.alpha, A.beta)
            step = A.sprt_step or max(len(PAIRS), 10)
            blocks, verdict = defaultdict(list), None
            done = []   # complete block scores, in block order (games arrive in order with imap)
            # resumable: with --out, finished games are saved as they arrive and skipped on the next run
            prior = []
            if A.out and os.path.exists(A.out + ".partial"):
                with open(A.out + ".partial") as f:
                    prior = [json.loads(x) for x in f if x.strip()]
                print(f"  resuming after {len(prior)} saved games", flush=True)
            part = open(A.out + ".partial", "a") if A.out else None

            def stream():
                yield from prior
                for x in p.imap(one, range(len(prior), A.games), chunksize=2):
                    if part:
                        part.write(json.dumps(x) + "\n")
                        part.flush()
                    yield x
            for x in stream():
                r.append(x)
                blocks[x["block"]].append(x["score"])
                if len(blocks[x["block"]]) < 4:
                    continue
                done.append(sum(blocks[x["block"]]) / 4)
                if len(done) % step:
                    continue
                llr = sprt_llr(done, p0, p1)
                print(f"  ...{len(r)} games: LLR {llr:+.2f} (bounds {lo:.2f}, {hi:.2f})", flush=True)
                if llr >= hi or llr <= lo:
                    verdict = "H1" if llr >= hi else "H0"
                    p.terminate()
                    break
            llr = sprt_llr(done, p0, p1)
            if verdict == "H1":
                msg = f"accept: NEW is better (evidence favours +{100*(p1-0.5):g} points over +{100*(p0-0.5):g})"
            elif verdict == "H0":
                msg = f"reject: no gain shown (evidence favours +{100*(p0-0.5):g} points over +{100*(p1-0.5):g})"
            else:
                msg = "inconclusive: hit the --games cap before the test decided"
            print(f"SPRT [{100*(p0-0.5):g}, {100*(p1-0.5):g}] alpha {A.alpha} beta {A.beta}: {msg}; "
                  f"LLR {llr:+.2f} after {len(r)} games", flush=True)
            if part:
                part.close()   # Windows can't delete the .partial file below while it is still open
        elif A.target:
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
        if os.path.exists(A.out + ".partial"):
            os.remove(A.out + ".partial")


if __name__ == "__main__":
    main()
