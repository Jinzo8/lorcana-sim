"""Offline gate for evaluation changes: does an eval rank Optimus's candidate moves the way an eval-free teacher does?

    python tools/rank_gate.py build --games 40 --out results/eval/gate.pkl.gz     # slow, once
    python tools/rank_gate.py score '{}' '{"vnet_blend":0.5,"learned_blend":0}' --gate results/eval/gate.pkl.gz

Build: plays Optimus self-play games on seeded random deck pairings and saves a share of its main-phase
decisions (--rate). For each candidate move it runs Optimus's own look-ahead rollout (play the move, finish the turn
greedily, the opponent's greedy reply) for --samples re-dealt hands, with today's default weights, and keeps the
position each rollout ends on: exactly the positions Optimus's evaluation is asked to judge. Each such
position is labelled by --playouts games played to the end by Megatron's rules-only playout policy, with the
hidden cards re-dealt from p's view (lorcana/mcts.py rehide). No evaluation function is involved in a label.

Score: an eval is a set of Optimus weights (merged over the defaults). For each decision it scores every
candidate as Optimus does (mean over the samples of evaluate -> win_prob) and picks the best. Reported:
regret = the teacher's best candidate minus the teacher's value of the pick (win-% points, lower is better),
how often the pick is the teacher's best, and the rank correlation between the eval and the teacher. Two evals
are paired over the same decisions.

What it checks and what it doesn't: only the evaluation at the end of the rollouts. The greedy rollout policy
also uses the eval in real play; here it stays at today's weights so every eval judges the same positions.
"""
import argparse, gzip, json, math, multiprocessing as mp, os, pickle, random, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lorcana.ai as AI   # noqa: E402
from lorcana.engine import GameOver   # noqa: E402

A = None


def _fix(g):
    for pl in g.players:   # banks saved before newer PlayerState fields: fill them with their defaults
        for f, v in (("revealed_ink", None), ("ink_log", []), ("skipped_ink_last", False),
                     ("mulligan_n", 0), ("turn_stats", [])):
            if not hasattr(pl, f):
                setattr(pl, f, set(pl.inkwell) if f == "revealed_ink" else type(v)(v))
    return g


def end_positions(pol, g, p, a, seeds):
    """The positions Optimus's rollout of move a ends on (one per seed), with the mover it evaluates for."""
    out = []
    real = AI.evaluate
    last = {}

    def spy(h, q, mover=None):
        last["h"], last["q"], last["m"] = h, q, mover
        return real(h, q, mover)

    AI.evaluate = spy
    try:
        for s in seeds:
            last.clear()
            pol._with_w(pol.rollout, g, p, a, s)
            if last.get("q") == p:
                h = last["h"].clone()
                h.policies = [None, None]
                out.append((h, last["m"]))
    finally:
        AI.evaluate = real
    return out


def label(h, p, n, seed):
    """p's share of wins over n playouts to the end (Megatron's rules-only playout policy, hidden cards re-dealt)."""
    from lorcana.mcts import MCTSPolicy, PlayoutPolicy, rehide, playout
    if h.ended:
        return 0.5 if h.winner is None else float(h.winner == p)
    m = MCTSPolicy(seed, value=None)
    tot = 0.0
    for k in range(n):
        rng = random.Random(seed * 1000 + k)
        x = h.clone()
        x.rng = random.Random(rng.random())
        try:
            rehide(x, p, rng, False, None, True)
        except Exception:
            pass
        pol = PlayoutPolicy(rng, m.pw, m.smart, None, m.sane, m.ink_cap, m.quest_lore, m.kill_boost, m.discard)
        tot += playout(x, p, pol, None)
    return tot / n


class _Rec(AI.LookaheadPolicy):
    saved = None

    def choose_action(self, g, p, actions):
        if not self.simulating and self.saved is not None:
            cands = [a for a in actions if a[0] != "ink"]
            if len(cands) >= 2 and self.rng.random() < A.rate:
                self.saved.append((g.clone(), p, cands))
        return super().choose_action(g, p, actions)


def build_one(i):
    """Game i: Optimus self-play on a seeded random deck pairing; a share of its main-phase decisions becomes
    gate decisions (every non-ink candidate, at most --max-cands by one-step greedy score, ending the turn kept)."""
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    r = random.Random(A.seed * 1000003 + i)
    names = sorted(DECKS)
    da, db = r.choice(names), r.choice(names)
    saved = []
    pols = [_Rec(A.seed + i * 2), _Rec(A.seed + i * 2 + 1)]
    for pl in pols:
        pl.saved = saved
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + i, first=i % 2)
    try:
        g.play_game()
    except Exception as e:   # keep what was saved before an engine error
        print(f"  game {i}: {type(e).__name__} {e}", flush=True)
    out = []
    for n, (root, p, cands) in enumerate(saved):
        pol = AI.LookaheadPolicy(1000 + i)
        root.policies = [pol, pol]
        pol._set_ctx(root, p)
        if len(cands) > A.max_cands:
            sc = {id(a): pol._with_w(pol.score_action, root, p, a) for a in cands if a[0] != "end"}
            keep = sorted((a for a in cands if a[0] != "end"), key=lambda a: -sc[id(a)])[:A.max_cands - 1]
            cands = keep + [a for a in cands if a[0] == "end"]
        cs = []
        for j, a in enumerate(cands):
            seeds = [(i * 1009 + n) * 7919 + j * 31 + s for s in range(A.samples)]
            try:
                ends = end_positions(pol, root, p, a, seeds)
            except Exception:
                ends = []
            rows = [{"snap": pickle.dumps(h), "mover": mover,
                     "y": label(h, p, A.playouts, (i * 1009 + n) * 100003 + j * 101 + e)}
                    for e, (h, mover) in enumerate(ends)]
            cs.append({"a": a, "ends": rows})
        root.policies = [None, None]
        out.append({"root": pickle.dumps(root), "p": p, "turn": root.turn, "deck": (da, db)[p], "game": i, "cands": cs})
    return i, out


def build():
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    part = A.out + ".partial"
    done = {}
    if os.path.exists(part):
        with open(part, "rb") as f:
            while True:
                try:
                    i, d = pickle.load(f)
                    done[i] = d
                except EOFError:
                    break
    todo = [i for i in range(A.games) if i not in done]
    print(f"{len(done)} games done, {len(todo)} to build", flush=True)
    with mp.Pool(A.procs or None, initializer=_init, initargs=(A,)) as pool, open(part, "ab") as f:
        for i, d in pool.imap_unordered(build_one, todo):
            pickle.dump((i, d), f); f.flush()
            done[i] = d
            print(f"  game {i}: {len(d)} decisions ({len(done)}/{A.games} games)", flush=True)
    ds = [x for i in sorted(done) for x in done[i]]
    with gzip.open(A.out, "wb") as f:
        pickle.dump({"samples": A.samples, "playouts": A.playouts, "decisions": ds}, f)
    os.remove(part)
    print(f"{len(ds)} decisions -> {A.out}")


def _init(a):
    global A
    A = a


def score_one(args):
    d, w = args
    pol = AI.LookaheadPolicy(0, w=w)
    pol._set_ctx(_fix(pickle.loads(d["root"])), d["p"])   # the strategy context Optimus had at this decision
    vals, ys = [], []
    for c in d["cands"]:
        if not c["ends"]:
            continue
        es, yy = [], []
        for e in c["ends"]:
            h = pickle.loads(e["snap"])
            v = pol._with_w(AI.evaluate, h, d["p"], e["mover"])
            es.append(AI.win_prob(v, pol._wp) if pol._wp else v)
            yy.append(e["y"])
        vals.append(sum(es) / len(es)); ys.append(sum(yy) / len(yy))
    if len(vals) < 2:
        return None
    pick = max(range(len(vals)), key=lambda i: vals[i])
    best = max(ys)
    return best - ys[pick], ys[pick] >= best - 1e-12, spearman(vals, ys)


def spearman(a, b):
    def rk(x):
        o = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        for n, i in enumerate(o):
            r[i] = n
        return r
    ra, rb = rk(a), rk(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else 0.0


def mean_ci(xs):
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else float("nan")
    return m, 1.96 * sd / math.sqrt(n)


def score():
    with gzip.open(A.gate, "rb") as f:
        gate = pickle.load(f)
    ds = gate["decisions"]
    res = []
    with mp.Pool(A.procs or None) as pool:
        for w_s in A.evals:
            w = json.loads(w_s)
            r = pool.map(score_one, [(d, w) for d in ds], chunksize=4)
            res.append(r)
            ok = [x for x in r if x]
            m, ci = mean_ci([100 * x[0] for x in ok])
            print(f"{w_s}: regret {m:.2f} ± {ci:.2f} win-% points, teacher's best {100*sum(x[1] for x in ok)/len(ok):.0f}%, "
                  f"rank corr {sum(x[2] for x in ok)/len(ok):.3f} ({len(ok)} decisions)", flush=True)
    if len(res) >= 2:
        for j in range(1, len(res)):
            diff = [100 * (b[0] - a[0]) for a, b in zip(res[0], res[j]) if a and b]
            m, ci = mean_ci(diff)
            print(f"paired regret, {A.evals[j]} minus {A.evals[0]}: {m:+.2f} ± {ci:.2f} (negative = better)")


def main():
    global A
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--games", type=int, default=40)
    b.add_argument("--seed", type=int, default=1211000)
    b.add_argument("--rate", type=float, default=0.25, help="share of main-phase decisions saved")
    b.add_argument("--max-cands", type=int, default=8)
    b.add_argument("--samples", type=int, default=2)
    b.add_argument("--playouts", type=int, default=24)
    b.add_argument("--out", default="results/eval/gate.pkl.gz")
    b.add_argument("--procs", type=int, default=0)
    s = sub.add_parser("score")
    s.add_argument("evals", nargs="+", help="Optimus weight sets (JSON), first = baseline")
    s.add_argument("--gate", default="results/eval/gate.pkl.gz")
    s.add_argument("--procs", type=int, default=0)
    A = ap.parse_args()
    build() if A.cmd == "build" else score()


if __name__ == "__main__":
    main()
