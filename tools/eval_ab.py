"""A/B test of two AI configurations in the duplicate format (evaluation-function experiments).

python tools/eval_ab.py '{"w":{"vnet_blend":0.5,"learned_blend":0}}' '{}' --games 400 --out results/eval/x.jsonl
python tools/eval_ab.py --report results/eval/x.jsonl

A config is {"ai": "opt" (LookaheadPolicy, default) | "meg" (MCTSPolicy) | "old" (lorcana_old Optimus),
"kw": {policy options}, "w": {Optimus evaluation weights, merged over the defaults}}.
Blocks of 4 games share one seed: both decks keep the same shuffles and each config plays each deck on the
play and on the draw, so deck luck cancels inside a block. The deck pairing per block is drawn at random from
every deck (mirrors included). Error bars are 95%, paired by block. Resumable through OUT.partial.
"""
import argparse, json, math, multiprocessing as mp, os, random, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.decks import DECKS
from lorcana.engine import Game

NAMES = sorted(DECKS)
A = None


def _init(a):
    global A
    A = a


def make(cfg, seed):
    kind = cfg.get("ai", "opt")
    kw = dict(cfg.get("kw", {}))
    if kind == "meg":
        from lorcana.mcts import MCTSPolicy
        if cfg.get("w"):
            kw["w"] = cfg["w"]
        return MCTSPolicy(seed, **kw)
    if kind == "old":
        from lorcana_old.ai import LookaheadPolicy as OldLP
        return OldLP(seed, **kw)
    from lorcana.ai import LookaheadPolicy
    return LookaheadPolicy(seed, w=cfg.get("w"), **kw)


def one(i):
    block, k = divmod(i, 4)
    r = random.Random(A.seed * 1000003 + block)
    da, db = r.choice(A.decks), r.choice(A.decks)
    a_seat, first = k % 2, k // 2
    t = time.time()
    seeds = [(A.seed + block) * 13 + 1 + a_seat, (A.seed + block) * 13 + 2 - a_seat]
    pols = [make(json.loads(A.a), seeds[0]), make(json.loads(A.b), seeds[1])]
    if a_seat == 1:
        pols = pols[::-1]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + block, first=first)
    w = g.play_game()
    sc = 1.0 if w == a_seat else 0.0 if w is not None else 0.5
    return {"i": i, "block": block, "score_a": sc, "a_deck": da if a_seat == 0 else db,
            "b_deck": db if a_seat == 0 else da, "a_first": first == a_seat, "turns": g.turn,
            "secs": round(time.time() - t, 1)}


def summary(rows):
    blocks = defaultdict(list)
    for x in rows:
        blocks[x["block"]].append(x["score_a"])
    bs = [sum(v) / len(v) for v in blocks.values()]
    m = sum(x["score_a"] for x in rows) / len(rows)
    sd = math.sqrt(sum((s - m) ** 2 for s in bs) / max(1, len(bs) - 1))
    return m, 1.96 * sd / math.sqrt(len(bs)), len(rows)


def report(rows, head=""):
    m, ci, n = summary(rows)
    print(f"{head}A score {100*m:.1f}% ± {100*ci:.1f} over {n} games (paired by block of 4)")
    by = defaultdict(list)
    for x in rows:
        by[x["a_deck"]].append(x["score_a"])
    print("  A's score by A's deck: " + ", ".join(f"{d} {100*sum(v)/len(v):.0f}% ({len(v)})"
                                                  for d, v in sorted(by.items())))
    print(f"  mean secs/game {sum(x['secs'] for x in rows)/len(rows):.1f}, turns {sum(x['turns'] for x in rows)/len(rows):.1f}")


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("a", nargs="?"); ap.add_argument("b", nargs="?")
    ap.add_argument("--games", type=int, default=400, help="multiple of 4")
    ap.add_argument("--seed", type=int, default=1210000)
    ap.add_argument("--decks", default=",".join(NAMES))
    ap.add_argument("--out", default="results/eval/ab.jsonl")
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--report")
    A = ap.parse_args()
    if A.report:
        rows = [json.loads(x) for x in open(A.report) if x.strip()]
        meta = rows[0] if rows and "meta" in rows[0] else None
        return report([x for x in rows if "meta" not in x], f"{meta['meta']}\n" if meta else "")
    A.decks = A.decks.split(",")
    A.games -= A.games % 4
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    part = A.out + ".partial"
    prior = [json.loads(x) for x in open(part) if x.strip()] if os.path.exists(part) else []
    prior = [x for x in prior if "meta" not in x and x["i"] < A.games]
    done = {x["i"] for x in prior}
    todo = [i for i in range(A.games) if i not in done]
    print(f"A={A.a} B={A.b}: {len(prior)} saved, {len(todo)} to play", flush=True)
    r = list(prior)
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as p, open(part, "a") as f:
        for x in p.imap_unordered(one, todo):
            f.write(json.dumps(x) + "\n"); f.flush()
            r.append(x)
            if len(r) % 40 == 0:
                m, ci, n = summary(r)
                print(f"  {n}/{A.games}: A {100*m:.1f}% ± {100*ci:.1f}", flush=True)
    r.sort(key=lambda x: x["i"])
    with open(A.out, "w") as f:
        f.write(json.dumps({"meta": f"A={A.a} B={A.b} seed={A.seed}"}) + "\n")
        for x in r:
            f.write(json.dumps(x) + "\n")
    os.remove(part)
    report(r)


if __name__ == "__main__":
    main()
