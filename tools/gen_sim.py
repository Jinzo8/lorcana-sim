"""Round-robin across AI generations: the latest AI vs checkpoints from before it learned from human play.

python tools/gen_sim.py --games 64 --out results/generations/rr.jsonl
python tools/gen_sim.py --report results/generations/rr.jsonl

Contestants (all under the current rules engine, each with its own defaults unless noted):
  opt-latest   Optimus at main 14cd2b4: human policy prior on (human_prior 2, from 1,044 S14 games)
  opt-prehuman Optimus as of PR #69 (403e018), the last main before any human-game training. The AI code
               then is the current code with human_prior 0 (human_ink was added off by default), so it is
               run that way
  opt-pr40     Optimus at 8b63501, before PR #40 (lorcana_old/)
  meg-latest   Megatron at main (never trained on human play; outside yardstick)
Each pairing plays blocks of 4 games on one seed: both decks keep the same shuffles, each AI plays each deck
on the play and on the draw (duplicate format). Deck pairing per block is drawn at random from every deck.
Error bars are 95%, paired by block. Resumable through OUT.partial.
"""
import argparse, itertools, json, math, multiprocessing as mp, os, random, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.decks import DECKS
from lorcana.engine import Game
import lorcana.ai as NA, lorcana.mcts as NM
import lorcana_old.ai as OA

AIS = {
    "opt-latest": (NA.LookaheadPolicy, {}),
    "opt-prehuman": (NA.LookaheadPolicy, {"human_prior": 0.0}),
    "opt-pr40": (OA.LookaheadPolicy, {}),
    "meg-latest": (NM.MCTSPolicy, {}),
}
NAMES = sorted(DECKS)
A = None


def _init(a):
    global A
    A = a


def pairs():
    return list(itertools.combinations(A.ais.split(","), 2))


def one(task):
    pi, i = task
    a, b = pairs()[pi]
    block, k = divmod(i, 4)
    r = random.Random(A.seed * 1000003 + block)
    da, db = r.choice(NAMES), r.choice(NAMES)
    a_seat, first = k % 2, k // 2
    t = time.time()
    seeds = [(A.seed + block) * 13 + 1 + a_seat, (A.seed + block) * 13 + 2 - a_seat]
    pols = [AIS[a][0](seeds[0], **AIS[a][1]), AIS[b][0](seeds[1], **AIS[b][1])]
    if a_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + block, first=first)
    w = g.play_game()
    sc = 1.0 if w == a_seat else 0.0 if w is not None else 0.5
    return {"a": a, "b": b, "i": i, "block": block, "score_a": sc, "a_deck": da if a_seat == 0 else db,
            "b_deck": db if a_seat == 0 else da, "a_first": first == a_seat, "turns": g.turn,
            "secs": round(time.time() - t, 1)}


def report(rows):
    by = defaultdict(list)
    for x in rows:
        by[x["a"], x["b"]].append(x)
    pts, n = defaultdict(float), defaultdict(int)
    print("| A | B | Games | A win rate | 95% (paired) |\n|---|---|---|---|---|")
    for (a, b), xs in by.items():
        blocks = defaultdict(list)
        for x in xs:
            blocks[x["block"]].append(x["score_a"])
        bs = [sum(v) / len(v) for v in blocks.values()]
        m = sum(x["score_a"] for x in xs) / len(xs)
        sd = math.sqrt(sum((s - m) ** 2 for s in bs) / max(1, len(bs) - 1))
        ci = 1.96 * sd / math.sqrt(len(bs))
        print(f"| {a} | {b} | {len(xs)} | {100*m:.1f}% | ± {100*ci:.1f} |")
        pts[a] += m * len(xs); pts[b] += (1 - m) * len(xs); n[a] += len(xs); n[b] += len(xs)
    print("\n| AI | Games | Overall score |\n|---|---|---|")
    for k in sorted(pts, key=lambda k: -pts[k] / n[k]):
        print(f"| {k} | {n[k]} | {100*pts[k]/n[k]:.1f}% |")


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=64, help="games per pairing (multiple of 4)")
    ap.add_argument("--ais", default=",".join(AIS))
    ap.add_argument("--seed", type=int, default=1209000)
    ap.add_argument("--out", default="results/generations/rr.jsonl")
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--report")
    A = ap.parse_args()
    if A.report:
        return report([json.loads(x) for x in open(A.report) if x.strip()])
    A.games -= A.games % 4
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    part = A.out + ".partial"
    prior = [json.loads(x) for x in open(part) if x.strip()] if os.path.exists(part) else []
    prior = [x for x in prior if x["i"] < A.games]  # a run cut down to fewer games keeps only its range
    done = {(x["a"], x["b"], x["i"]) for x in prior}
    P = pairs()
    # interleave pairings so partial results cover every pairing
    todo = [(pi, i) for i in range(A.games) for pi in range(len(P)) if (*P[pi], i) not in done]
    print(f"{len(prior)} saved, {len(todo)} to play", flush=True)
    r = list(prior)
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as p, open(part, "a") as f:
        for x in p.imap_unordered(one, todo):
            f.write(json.dumps(x) + "\n"); f.flush()
            r.append(x)
            if len(r) % 24 == 0:
                print(f"  {len(r)}/{A.games * len(P)} games", flush=True)
    r.sort(key=lambda x: (x["a"], x["b"], x["i"]))
    with open(A.out, "w") as f:
        for x in r:
            f.write(json.dumps(x) + "\n")
    os.remove(part)
    report(r)


if __name__ == "__main__":
    main()
