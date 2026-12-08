"""Generate training data for the value and policy nets (phase 3), resumably.

    python tools/gen_data.py --ai greedy  --games 20000 --out data/greedy     # fast: value data
    python tools/gen_data.py --ai optimus --games 1000  --out data/optimus    # slow: value + policy data

Every game is played across a random deck pairing. Saved per chunk of games (data/<name>/partNNNN.pkl.gz;
existing parts are skipped, so a stopped run resumes):
- value rows: (dense, card bag, result) for both players at the end of every turn and at every logged
  decision, where result is 1 if that player went on to win, 0 if they lost, 0.5 for a draw;
- search rows: (dense, card bag, result, search value) at every decision the look-ahead searched, where search
  value is its best candidate's rollout score as a chance to win (a search-backed label for the value net);
- policy rows (main-phase decisions with 2+ moves, not inking): (dense, one row per legal move with its kind,
  card, challenged card and one-step greedy score gain, index of the move the AI chose).
"""
import argparse, gzip, json, multiprocessing as mp, os, pickle, random, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lorcana import encode as E   # noqa: E402
from lorcana.ai import GreedyPolicy, LookaheadPolicy, evaluate   # noqa: E402
from lorcana.decks import DECKS   # noqa: E402
from lorcana.engine import Game   # noqa: E402

A = None
POOL = sorted(DECKS)


def action_rows(pol, g, p, actions):
    """(kind, card, target, greedy gain) per action, with the policy's own weights."""
    def gains():
        base = evaluate(g, p)
        out = []
        for a in actions:
            out.append(0.0 if a[0] == "end" else GreedyPolicy.score_action(pol, g, p, a) - base)
        return out
    gs = pol._with_w(gains)
    return [(E.action_kind(a), *E.action_cards(g, a), gv) for a, gv in zip(actions, gs)]


def make_logger(base):
    class Logger(base):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.log_pos = []   # (turn, dense, sparse)
            self.log_pol = []   # (dense, rows, chosen)
            self.log_search = []   # (dense, sparse, search value) where the look-ahead searched

        def choose_action(self, g, p, actions):
            if self.simulating:
                return super().choose_action(g, p, actions)
            acts = actions
            if len(acts) > 1 and "no_sanity" not in self.feat:
                from lorcana.sanity import prune
                acts = prune(g, p, acts, challenges=True)
            self.last_value = None
            choice = self._with_w(self._choose_action, g, p, acts)
            d, s = E.encode(g, p)
            self.log_pos.append((d, s))
            if getattr(self, "last_value", None) is not None:
                self.log_search.append((d, s, self.last_value))
            if len(acts) >= 2 and not any(a[0] == "ink" for a in acts) and choice in acts:
                self.log_pol.append((d, action_rows(self, g, p, acts), acts.index(choice)))
            return choice
    return Logger


def one(i):
    rng = random.Random(A.seed + i)
    da, db = rng.choice(POOL), rng.choice(POOL)
    cls = make_logger(LookaheadPolicy if A.ai == "optimus" else GreedyPolicy)
    cfg = json.loads(A.config)
    import h2h_all
    w = h2h_all.weights(cfg.get("w")) if cfg.get("w") else None
    pols = [cls(A.seed * 3 + 2 * i, w=w, **cfg.get("kw", {})), cls(A.seed * 3 + 2 * i + 1, w=w, **cfg.get("kw", {}))]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + i, first=i % 2)
    ends = []
    g.setup()
    try:
        while not g.ended:
            g.take_turn()
            if not g.ended:
                for p in (0, 1):
                    ends.append((p, *E.encode(g, p)))
    except Exception:
        pass
    if not g.ended:
        return [], [], []
    w = g.winner
    res = lambda p: 0.5 if w is None else 1.0 if w == p else 0.0
    val = [(d, s, res(p)) for p, d, s in ends]
    pol, srch = [], []
    for p, pl in enumerate(pols):
        val += [(d, s, res(p)) for d, s in pl.log_pos]
        pol += [(d, rows, c, res(p)) for d, rows, c in pl.log_pol]
        srch += [(d, s, res(p), sv) for d, s, sv in pl.log_search]
    return val, pol, srch


def part(k):
    path = os.path.join(A.out, f"part{k:04d}.pkl.gz")
    if os.path.exists(path):
        return k, None
    val, pol, srch = [], [], []
    for i in range(k * A.chunk, min(A.games, (k + 1) * A.chunk)):
        v, p, sr = one(i)
        val += v
        pol += p
        srch += sr
    with gzip.open(path + ".tmp", "wb") as f:
        pickle.dump({"value": val, "policy": pol, "search": srch, "ai": A.ai}, f)
    os.replace(path + ".tmp", path)
    return k, (len(val), len(pol), len(srch))


def load(dirs):
    val, pol = [], []
    for d in dirs:
        for name in sorted(os.listdir(d)):
            if name.endswith(".pkl.gz"):
                with gzip.open(os.path.join(d, name)) as f:
                    x = pickle.load(f)
                val += x["value"]
                pol += x["policy"]
    return val, pol


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", choices=["greedy", "optimus"], default="greedy")
    ap.add_argument("--games", type=int, default=2000)
    ap.add_argument("--chunk", type=int, default=0, help="games per saved part (default 200 greedy, 4 optimus)")
    ap.add_argument("--seed", type=int, default=0, help="default: 610000 greedy, 620000 optimus")
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default="{}", help='AI options as JSON: {"kw": {...}, "w": {...}} (h2h_all.py style)')
    ap.add_argument("--procs", type=int, default=0)
    A = ap.parse_args()
    A.chunk = A.chunk or (200 if A.ai == "greedy" else 4)
    A.seed = A.seed or (610000 if A.ai == "greedy" else 620000)
    os.makedirs(A.out, exist_ok=True)
    n = (A.games + A.chunk - 1) // A.chunk
    with mp.Pool(A.procs or None) as pool:
        for k, r in pool.imap_unordered(part, range(n)):
            print(f"  part {k}: " + ("already done" if r is None else f"{r[0]} positions, {r[1]} decisions, {r[2]} searched"), flush=True)


if __name__ == "__main__":
    main()
