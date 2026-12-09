"""Position test bank: a fixed set of real decisions, each candidate move labelled by a deep, slow search,
so an AI change can be screened in minutes before any head-to-head.

    python tools/position_bank.py build --games 60 --out results/bank/bank.pkl.gz        # once (slow; resumes if stopped)
    python tools/position_bank.py score optimus --bank results/bank/bank.pkl.gz          # one AI
    python tools/position_bank.py score NEW OLD --bank results/bank/bank.pkl.gz          # paired comparison

Build: Optimus plays itself across every deck pairing; at a random 1 in 4 of its main-phase decisions
(not inking, at least two candidate moves) the game is saved and every candidate is scored by the
teacher: the look-ahead rollout with --samples re-dealt hands (default 12) and one extra turn, keeping
the better of "finish the turn greedily" and "then end the turn", as in analysis/teacher.py. Scores are
turned into a chance to win with ai.win_prob, so a label reads "this move wins about 61%".

Score: each AI config (same JSON or nickname as h2h_all.py) picks a move in every saved position.
Reported: regret = the teacher's best chance to win minus that of the AI's pick (in win-% points, lower is
better), how often the AI picked the teacher's best move, and how often it lost more than 5 points.
With two configs, the difference in regret is paired over the same positions.

Caveats: the teacher is a stronger version of Optimus, so the bank rewards thinking like Optimus. It is a
screen for regressions and for search/eval changes, not a verdict: confirm gains with h2h_all.py --sprt.
The teacher also re-deals the opponent's hand, so labels are averages over hidden cards, not omniscient.
"""
import argparse, gzip, itertools, json, math, multiprocessing as mp, os, pickle, random, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy, win_prob   # noqa: E402
from lorcana.decks import DECKS   # noqa: E402
from lorcana.engine import Game   # noqa: E402
import h2h_all   # noqa: E402

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]
A = None


def snapshot(g):
    h = g.clone()
    h.policies = None
    return pickle.dumps(h, protocol=pickle.HIGHEST_PROTOCOL)


def act_label(g, a):
    if a[0] == "end" or len(a) < 2:
        return a[0]
    n = g.cr(a[1]).d.full_name
    if a[0] == "challenge" and len(a) > 2:
        return f"challenge {n} -> {g.cr(a[2]).d.full_name}"
    return f"{a[0]} {n}"


class Recorder(LookaheadPolicy):
    """Optimus that saves a random share of its main-phase decisions and labels them with the teacher."""

    def __init__(self, *a, rate=0.25, samples=12, extra=1, **k):
        super().__init__(*a, **k)
        self.positions = []
        self.prng = random.Random(k.get("seed", 0))
        self.rate, self.t_samples, self.t_extra = rate, samples, extra

    def choose_action(self, g, p, actions):
        if (not self.simulating and not any(a[0] == "ink" for a in actions)
                and sum(a[0] != "end" for a in actions) >= 1 and len(actions) >= 2
                and self.prng.random() < self.rate):
            self.positions.append(self._label(g, p, actions))
        return super().choose_action(g, p, actions)

    def _label(self, g, p, actions):
        snap = snapshot(g)
        seeds = [self.prng.random() for _ in range(self.t_samples)]
        old = self.extra_turns
        self.extra_turns = self.t_extra

        def score_all():
            vals = []
            for a in actions:
                v = [self.rollout(g, p, a, s) for s in seeds]
                if a[0] != "end":
                    alt = [self.rollout(g, p, a, s, cont=False) for s in seeds]
                    if sum(alt) > sum(v):
                        v = alt
                vals.append(sum(win_prob(min(max(x, -300), 300)) for x in v) / len(v))
            return vals

        try:
            vals = self._with_w(score_all)
        finally:
            self.extra_turns = old
        return {"snap": snap, "p": p, "actions": actions, "values": vals,
                "labels": [act_label(g, a) for a in actions], "turn": g.turn,
                "lore": [g.players[p].lore, g.players[1 - p].lore]}


def build_one(i):
    block, first = divmod(i, 2)
    da, db = PAIRS[block % len(PAIRS)]
    kw = dict(rate=A.rate, samples=A.samples, extra=A.extra)
    pols = [Recorder(seed=A.seed * 7 + i * 2 + s, **kw) for s in (0, 1)]
    g = Game([DECKS[da], DECKS[db]], pols, seed=A.seed + block, first=first)
    g.play_game()
    out = []
    for s, pol in enumerate(pols):
        for pos in pol.positions:
            pos.update(deck=[da, db][pos["p"]], opp=[da, db][1 - pos["p"]], game=i)
            out.append(pos)
    return out


def part_path(i):
    return os.path.join(A.out + ".parts", f"game{i:04d}.pkl.gz")


def build_part(i):
    """Label one game and save it at once, so a stopped build resumes where it left off."""
    pos = build_one(i)
    tmp = part_path(i) + ".tmp"
    with gzip.open(tmp, "wb") as f:
        pickle.dump(pos, f)
    os.replace(tmp, part_path(i))
    return i, len(pos)


def build():
    os.makedirs(A.out + ".parts", exist_ok=True)
    todo = [i for i in range(A.games) if not os.path.exists(part_path(i))]
    print(f"{A.games - len(todo)} of {A.games} games already labelled; labelling {len(todo)}", flush=True)
    with mp.Pool(A.procs or None) as pool:
        for n, (i, k) in enumerate(pool.imap_unordered(build_part, todo), 1):
            print(f"  game {i}: {k} positions ({n}/{len(todo)})", flush=True)
    bank = []
    for i in range(A.games):
        with gzip.open(part_path(i), "rb") as f:
            bank += pickle.load(f)
    bank.sort(key=lambda x: (x["game"], x["turn"]))
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    with gzip.open(A.out, "wb") as f:
        pickle.dump({"version": 1, "teacher": {"samples": A.samples, "extra_turns": A.extra}, "positions": bank}, f)
    print(f"{len(bank)} positions from {A.games} games -> {A.out}")


def score_one(args):
    k, cfg_s, pos = args
    cfg = h2h_all.config(cfg_s)
    pol = h2h_all.make(cfg, 1000 + k)   # same seed for every config: differences come from the AI, not the dice
    g = pickle.loads(pos["snap"])
    for pl in g.players:   # banks saved before newer PlayerState fields: fill them with their defaults
        for f, v in (("revealed_ink", None), ("ink_log", []), ("skipped_ink_last", False),
                     ("mulligan_n", 0), ("turn_stats", [])):
            if not hasattr(pl, f):
                setattr(pl, f, set(pl.inkwell) if f == "revealed_ink" else type(v)(v))
    g.policies = [pol, pol]
    choice = pol.choose_action(g, pos["p"], list(pos["actions"]))
    vals = pos["values"]
    i = pos["actions"].index(choice) if choice in pos["actions"] else None
    best = max(vals)
    if i is None:   # a move the teacher did not score (should not happen): count it as the worst
        return k, best - min(vals), False
    return k, best - vals[i], vals[i] >= best - 1e-12


def score_cfg(pool, cfg, positions):
    res = dict((k, (r, hit)) for k, r, hit in pool.imap_unordered(
        score_one, [(k, cfg, pos) for k, pos in enumerate(positions)], chunksize=4))
    return [res[k] for k in range(len(positions))]


def mean_ci(xs):
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else float("nan")
    return m, 1.96 * sd / math.sqrt(n)


def describe(name, res):
    reg = [100 * r for r, _ in res]
    m, ci = mean_ci(reg)
    agree = 100 * sum(h for _, h in res) / len(res)
    big = 100 * sum(r > 5 for r in reg) / len(reg)
    print(f"{name}: regret {m:.2f} +/- {ci:.2f} win-% points per decision, picks the teacher's move {agree:.0f}%, "
          f"loses >5 points {big:.1f}% of decisions ({len(res)} positions)")


def score():
    with gzip.open(A.bank, "rb") as f:
        bank = pickle.load(f)
    positions = bank["positions"]
    if A.limit:
        positions = positions[:A.limit]
    with mp.Pool(A.procs or None) as pool:
        results = [score_cfg(pool, c, positions) for c in A.configs]
    for c, res in zip(A.configs, results):
        describe(h2h_all.ai_name(c), res)
    if len(results) == 2:
        d = [100 * (a[0] - b[0]) for a, b in zip(*results)]
        m, ci = mean_ci(d)
        verdict = "better" if m + ci < 0 else "worse" if m - ci > 0 else "no clear difference"
        print(f"paired: first minus second regret {m:+.2f} +/- {ci:.2f} points -> first is {verdict}")
        by = {}
        for pos, (a, b) in zip(positions, zip(*results)):
            by.setdefault(pos["deck"], []).append(100 * (a[0] - b[0]))
        print("  by deck played: " + ", ".join(f"{k} {sum(v)/len(v):+.2f} ({len(v)})" for k, v in sorted(by.items())))


def main():
    global A
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--games", type=int, default=60)
    b.add_argument("--seed", type=int, default=424000)
    b.add_argument("--rate", type=float, default=0.25, help="share of main-phase decisions saved")
    b.add_argument("--samples", type=int, default=12, help="teacher: re-dealt hands per candidate")
    b.add_argument("--extra", type=int, default=1, help="teacher: extra turns played out")
    b.add_argument("--out", default="results/bank/bank.pkl.gz")
    b.add_argument("--procs", type=int, default=0)
    s = sub.add_parser("score")
    s.add_argument("configs", nargs="+", help="one or two AI configs (h2h_all.py syntax)")
    s.add_argument("--bank", default="results/bank/bank.pkl.gz")
    s.add_argument("--limit", type=int, default=0, help="only the first N positions")
    s.add_argument("--procs", type=int, default=0)
    A = ap.parse_args()
    build() if A.cmd == "build" else score()


if __name__ == "__main__":
    main()
