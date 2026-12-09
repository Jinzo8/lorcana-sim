"""AlphaZero-style self-improvement loop for ISMCTS (lorcana/ismcts.py).

Every generation:
  1. Self-play: the current best ISMCTS plays itself (random deck pairs from lorcana/decks.py). Every searched
     decision is logged: position features, the legal moves, the search's root visit shares, and who won.
  2. Train: the value net (lorcana/valuenet.py format) on who won from each logged position, and the policy
     net (lorcana/policynet.py) on the visit shares, using the last --window generations of games. Both start
     from the current best nets' weights.
  3. Gate: the new nets (candidate) play the current best in paired games (h2h_all.py). The candidate becomes
     the new best only if it scores at least --accept. Otherwise the old best stays and plays the next round.
  Then it repeats. Stop it any time; --resume (the default when state.json exists) carries on.

  python tools/alphazero.py --gens 10                       # everything under az/
  python tools/alphazero.py --gens 1 --games 8 --gate 8 --iters 30 --out az-smoke   # quick smoke test

Run 3 options (all off by default, so run 1/2 commands and resumes behave as before; see results/az-run3/PLAN.md):
  --qmix 0.5             value target = (1 - qmix) * who won + qmix * the search's own root value (KataGo-style;
                         far less noisy than win/loss alone). Held-out checks still score against who won.
  --full-iters 600 --full-frac 0.25   playout cap randomization: a quarter of self-play decisions get a deep
                         search and only those train the policy net; the rest use --iters (cheap, value data only)
  --dirichlet 0.3        AlphaZero root noise in self-play (needs a prior), --noise-frac 0.25
  --gate-sprt 0,3        gate by h2h_all.py's sequential test (stops early; --gate is the cap). Kept only if the
                         test accepts; if it hits the cap undecided, the --accept score rule decides
  --bench-vs optimus     yardstick for accepted generations (default megatron)

Outputs, in --out: state.json (best nets, history), gen_N/selfplay.jsonl, gen_N/value.json, gen_N/policy.json,
gen_N/gate.txt, and LOG.md (one line per generation). To use a generation's nets elsewhere:
  python h2h_all.py '{"ai":"ismcts","kw":{"value":"az/gen_3/value.json","prior":"az/gen_3/policy.json"}}' megatron
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import random
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from lorcana.decks import DECKS  # noqa: E402
from lorcana.engine import Game, GameOver  # noqa: E402
from lorcana.ismcts import ISMCTSPolicy, _is_cards_net  # noqa: E402

A = None   # worker settings (passed through the Pool initializer, so Windows spawn works)


def _init(args):
    global A
    A = args


def agent_kw(best, args):
    kw = {"value": best["value"], "horizon": args.horizon, "vmix": args.vmix, "iters": args.iters}
    if best.get("prior"):
        kw["prior"] = best["prior"]
        kw["cpuct"] = args.cpuct
    return kw


def selfplay_kw(best, args):
    """agent_kw plus the self-play-only search options (deep-search share, root noise). Gates play agent_kw."""
    kw = agent_kw(best, args)
    if getattr(args, "full_iters", None):
        kw.update(full_iters=args.full_iters, full_frac=args.full_frac)
    if getattr(args, "dirichlet", 0) and best.get("prior"):
        kw.update(dirichlet=args.dirichlet, noise_frac=args.noise_frac)
    return kw


def value_target(r, qmix):
    """Training target for the mover's side of a logged decision: who won, mixed with the root search value."""
    y = float(r["y"])
    if qmix and "q" in r:
        return (1.0 - qmix) * y + qmix * float(r["q"])
    return y


def policy_rows(rows):
    """Decisions that train the policy net: 2+ moves, some visits, and (with playout cap randomization) deep ones."""
    return [r for r in rows if len(r["a"]) > 1 and sum(r["pi"]) > 0 and r.get("full", True)]


# ------------------------------------------------------------------ 1. self-play
def play_one(i):
    kw, seed0, temp, rec = A
    seed = seed0 * 1000003 + i
    rng = random.Random(seed)
    names = list(DECKS)
    da, db = rng.choice(names), rng.choice(names)
    pols = [ISMCTSPolicy(seed * 3 + 1, record=rec, temp_turns=temp, **kw),
            ISMCTSPolicy(seed * 3 + 2, record=rec, temp_turns=temp, **kw)]
    g = Game([DECKS[da], DECKS[db]], pols, seed=seed, first=i % 2)
    g.play_game()
    if g.winner is None:
        return []
    out = []
    for pol in pols:
        for r in pol.data:
            r["y"] = int(g.winner == r["p"])
            r["game"] = seed
            out.append(r)
    return out


def selfplay(path, n, kw, seed, temp, procs, rec=True):
    t = time.time()
    rows = 0
    with mp.Pool(procs, initializer=_init, initargs=((kw, seed, temp, rec),)) as pool, open(path, "w") as fh:
        for k, recs in enumerate(pool.imap_unordered(play_one, range(n), chunksize=1)):
            for r in recs:
                fh.write(json.dumps(r) + "\n")
            rows += len(recs)
            if (k + 1) % max(1, n // 10) == 0:
                fh.flush()
                print(f"  self-play {k + 1}/{n} games, {rows} decisions, {time.time() - t:.0f}s", flush=True)
    return rows


# ------------------------------------------------------------------ 2. training (numpy)
def load_rows(paths):
    rows = []
    for p in paths:
        if os.path.exists(p):
            with open(p) as fh:
                rows += [json.loads(l) for l in fh if l.strip()]
    return rows


def split_games(rows, seed):
    games = sorted({r["game"] for r in rows})
    random.Random(seed).shuffle(games)
    test = set(games[: max(1, len(games) // 10)])
    return [r for r in rows if r["game"] not in test], [r for r in rows if r["game"] in test]


def init_layers(sizes, rng):
    return [[rng.normal(0, 1 / math.sqrt(a), (a, b)), np.zeros(b)] for a, b in zip(sizes[:-1], sizes[1:])]


def forward(L, Z):
    hs = [Z]
    h = Z
    for W, b in L[:-1]:
        h = np.tanh(h @ W + b)
        hs.append(h)
    W, b = L[-1]
    return (h @ W + b)[:, 0], hs


def backward(L, hs, g, l2):
    """g: d loss / d output logit, shape (n, 1). Returns grads per layer."""
    grads = [None] * len(L)
    for k in range(len(L) - 1, -1, -1):
        W, b = L[k]
        grads[k] = (hs[k].T @ g + l2 * W, g.sum(0))
        if k:
            g = (g @ W.T) * (1 - hs[k] ** 2)
    return grads


class Adam:
    def __init__(self, L, lr):
        self.lr, self.t = lr, 0
        self.m = [[np.zeros_like(W), np.zeros_like(b)] for W, b in L]
        self.v = [[np.zeros_like(W), np.zeros_like(b)] for W, b in L]

    def step(self, L, grads):
        self.t += 1
        for k, G in enumerate(grads):
            for q in range(2):
                self.m[k][q] = 0.9 * self.m[k][q] + 0.1 * G[q]
                self.v[k][q] = 0.999 * self.v[k][q] + 0.001 * G[q] ** 2
                mh = self.m[k][q] / (1 - 0.9 ** self.t)
                vh = self.v[k][q] / (1 - 0.999 ** self.t)
                L[k][q] = L[k][q] - self.lr * mh / (np.sqrt(vh) + 1e-8)


def copy_layers(L):
    return [[W.copy(), b.copy()] for W, b in L]


def train_value(rows, base_path, out_path, args):
    """Value net on (features, did that player win), both sides of every logged decision. Warm start from base."""
    base = json.load(open(base_path))
    mean, std = np.array(base["mean"]), np.array(base["std"])
    L = [[np.array(W), np.array(b)] for W, b in base["layers"]]

    def xy(rs, qmix=0.0):
        X = [r["f"] for r in rs] + [r["fo"] for r in rs]
        t = [value_target(r, qmix) for r in rs]
        y = t + [1 - x for x in t]
        return (np.array(X, float) - mean) / std, np.array(y, float)

    tr, te = split_games(rows, args.seed)
    Z, y = xy(tr, getattr(args, "qmix", 0.0))
    Zt, yt = xy(te)   # held out: scored against who won

    def loss(L_):
        p = np.clip(1 / (1 + np.exp(-forward(L_, Zt)[0])), 1e-6, 1 - 1e-6)
        return float(-np.mean(yt * np.log(p) + (1 - yt) * np.log(1 - p))), float(np.mean((p > 0.5) == (yt > 0.5)))

    before = loss(L)
    best = (before[0], copy_layers(L))
    opt = Adam(L, args.vlr)
    rng = np.random.default_rng(args.seed)
    for ep in range(args.epochs):
        idx = rng.permutation(len(y))
        for s in range(0, len(y), 256):
            j = idx[s:s + 256]
            z, hs = forward(L, Z[j])
            p = 1 / (1 + np.exp(-z))
            opt.step(L, backward(L, hs, ((p - y[j]) / len(j))[:, None], args.l2))
        ll = loss(L)[0]
        print(f"    value epoch {ep + 1}: held-out log loss {ll:.4f}", flush=True)
        if ll < best[0]:
            best = (ll, copy_layers(L))
    after = loss(best[1])
    meta = {k: v for k, v in base.items() if k not in ("layers",)}
    meta.update({"layers": [[W.tolist(), b.tolist()] for W, b in best[1]], "selfplay_positions": len(Z),
                 "held_out_selfplay": {"before": before, "after": after}})
    json.dump(meta, open(out_path, "w"))
    return before, after


def load_human_value(dirs, hold=0.1):
    """Value rows (dense, sparse, result) from tools/human_data.py parts: (train, held out), the last `hold` of the
    parts held out (tools/train_nets.py's split, so the same games are held out there)."""
    import gzip
    import pickle
    tr, te = [], []
    for d in dirs:
        fs = sorted(os.path.join(d, n) for n in os.listdir(d) if n.endswith(".pkl.gz"))
        k = max(1, int(len(fs) * hold)) if len(fs) > 1 else 0
        for i, f in enumerate(fs):
            with gzip.open(f) as fh:
                rows = pickle.load(fh)["value"]
            (te if i >= len(fs) - k else tr).extend(rows)
    return tr, te


_HUMAN = None


def train_value_cards(rows, base_path, out_path, args):
    """Card-level value net (lorcana/nets.py): fine-tune the current best on self-play positions (both sides of
    every logged decision) plus the human games in --human. Held out: a tenth of the self-play games and the
    human held-out parts; the best epoch by held-out log loss is kept (the starting net counts as epoch 0)."""
    global _HUMAN
    from lorcana.nets import ValueNet
    net = ValueNet.from_json(json.load(open(base_path)))
    tr, te = split_games([r for r in rows if "vd" in r], args.seed)

    def side_rows(rs, qmix=0.0):
        t = [value_target(r, qmix) for r in rs]
        return [(r["vd"], r["vs"], y) for r, y in zip(rs, t)] + [(r["vdo"], r["vso"], 1.0 - y) for r, y in zip(rs, t)]

    trv, tev = side_rows(tr, getattr(args, "qmix", 0.0)), side_rows(te)   # held out: scored against who won
    if args.human and _HUMAN is None:
        _HUMAN = load_human_value(args.human)
        print(f"  human games: {len(_HUMAN[0])} training positions, {len(_HUMAN[1])} held out", flush=True)
    htr, hte = _HUMAN if args.human else ([], [])
    if args.human_max and len(htr) > args.human_max:
        htr = random.Random(args.seed).sample(htr, args.human_max)
    train = trv + htr
    random.Random(args.seed).shuffle(train)

    def cols(rs):
        return [d for d, _, _ in rs], [sp for _, sp, _ in rs], [y for _, _, y in rs]

    val = cols(tev + hte)
    sp_val, h_val = cols(tev), cols(hte) if hte else None

    def report(tag):
        a = (net.log_loss(*sp_val), net.accuracy(*sp_val))
        b = (net.log_loss(*h_val), net.accuracy(*h_val)) if h_val else (float("nan"), float("nan"))
        print(f"  value net {tag}: self-play held-out {a[0]:.4f} / {100*a[1]:.1f}%, human held-out "
              f"{b[0]:.4f} / {100*b[1]:.1f}%", flush=True)
        return a, b

    before = report("before")
    start = net.log_loss(*val)
    keep = {k: np.array(getattr(net, k), dtype=float, copy=True) for k in ("Wd", "Ws", "b1", "w2", "b2", "wlin")}
    net.fit(*cols(train), epochs=args.epochs, lr=args.vlr, val=val, keep_norm=True, seed=args.seed,
            log=lambda m: print("  " + m, flush=True))
    if net.log_loss(*val) > start:   # no epoch beat the starting net: keep it
        for k, x in keep.items():
            setattr(net, k, float(x) if k == "b2" else x)
    after = report("after")
    from lorcana import encode as E
    E.save_json(out_path, net.to_json())
    return (before[0][0], before[0][1]), (after[0][0], after[0][1])


def policy_arrays(rows, mean, std):
    X, T, G = [], [], []
    for k, r in enumerate(rows):
        s = list((np.array(r["f"], float) - mean) / std)
        for a, pi in zip(r["a"], r["pi"]):
            X.append(s + a)
            T.append(pi)
            G.append(k)
    return np.array(X, float), np.array(T, float), np.array(G, int)


def group_softmax(z, starts):
    """Softmax within each block of rows; starts: first row of every block (rows of a block are contiguous)."""
    gi = np.zeros(len(z), int)
    gi[starts[1:]] = 1
    gi = np.cumsum(gi)
    e = np.exp(z - np.maximum.reduceat(z, starts)[gi])
    return e / np.add.reduceat(e, starts)[gi]


def train_policy(rows, base_path, value_base, out_path, args):
    """Policy net: cross-entropy between softmax over each decision's legal moves and the root visit shares."""
    rows = policy_rows(rows)
    vb = json.load(open(value_base))
    if base_path:
        base = json.load(open(base_path))
        mean, std = np.array(base["mean"]), np.array(base["std"])
        L = [[np.array(W), np.array(b)] for W, b in base["layers"]]
    else:
        if len(vb["mean"]) == len(rows[0]["f"]):
            mean, std = np.array(vb["mean"]), np.array(vb["std"])
        else:   # the value net uses other inputs (a card-level net): standardise on this data
            F = np.array([r["f"] for r in rows], float)
            mean, std = F.mean(0), F.std(0) + 1e-6
        L = None
    tr, te = split_games(rows, args.seed)
    X, T, G = policy_arrays(tr, mean, std)
    Xt, Tt, Gt = policy_arrays(te, mean, std)
    if L is None:
        L = init_layers([X.shape[1], args.phidden, 1], np.random.default_rng(args.seed))
        L[-1][0] *= 0.1
    st_t = np.flatnonzero(np.r_[True, Gt[1:] != Gt[:-1]])

    def evaluate(L_):
        z = forward(L_, Xt)[0]
        p = group_softmax(z, st_t)
        ce = float(-np.sum(Tt * np.log(np.clip(p, 1e-9, 1))) / len(st_t))
        agree = 0
        for k in range(len(st_t)):
            a, b = st_t[k], st_t[k + 1] if k + 1 < len(st_t) else len(z)
            agree += int(np.argmax(z[a:b]) == np.argmax(Tt[a:b]))
        return ce, agree / max(1, len(st_t))

    before = evaluate(L)
    best = (before[0], copy_layers(L))
    opt = Adam(L, args.lr)
    rng = np.random.default_rng(args.seed + 1)
    ng = G.max() + 1 if len(G) else 0
    # minibatches of whole decisions
    order = np.arange(ng)
    starts_all = np.flatnonzero(np.r_[True, G[1:] != G[:-1]])
    ends_all = np.r_[starts_all[1:], len(G)]
    for ep in range(args.epochs):
        rng.shuffle(order)
        for s in range(0, ng, 128):
            dec = order[s:s + 128]
            j = np.concatenate([np.arange(starts_all[d], ends_all[d]) for d in dec])
            Gj = G[j]
            # relabel groups as contiguous blocks (rows of one decision stay together)
            st = np.flatnonzero(np.r_[True, Gj[1:] != Gj[:-1]])
            z, hs = forward(L, X[j])
            p = group_softmax(z, st)
            opt.step(L, backward(L, hs, ((p - T[j]) / len(dec))[:, None], args.l2))
        ce = evaluate(L)[0]
        if ce < best[0]:
            best = (ce, copy_layers(L))
    after = evaluate(best[1])
    json.dump({"mean": mean.tolist(), "std": std.tolist(), "layers": [[W.tolist(), b.tolist()] for W, b in best[1]],
               "decisions": int(ng), "held_out": {"before": before, "after": after}}, open(out_path, "w"))
    return before, after


# ------------------------------------------------------------------ 3. gate
def h2h(new_kw, old_kw, games, seed, out, sprt=None):
    """Paired games new vs old: (score, 95% half-width, SPRT verdict "H1" / "H0" / "none", or None without sprt)."""
    cmd = [sys.executable, os.path.join(ROOT, "h2h_all.py"), json.dumps({"ai": "ismcts", "kw": new_kw}),
           json.dumps(old_kw) if isinstance(old_kw, dict) and "ai" in old_kw else
           (old_kw if isinstance(old_kw, str) else json.dumps({"ai": "ismcts", "kw": old_kw})),
           "--games", str(games), "--seed", str(seed), "--out", out + ".jsonl"]
    if sprt:
        cmd += ["--sprt", sprt]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    open(out + ".txt", "w").write(r.stdout + r.stderr)
    m = re.search(r"scores ([\d.]+)% \+/- ([\d.na]+)", r.stdout)
    if not m:
        raise RuntimeError("h2h_all.py failed:\n" + r.stdout[-2000:] + r.stderr[-2000:])
    ci = float(m.group(2)) if m.group(2) != "nan" else float("nan")
    verdict = None
    if sprt:
        verdict = "H1" if "accept: NEW is better" in r.stdout else "H0" if "reject: no gain" in r.stdout else "none"
    return float(m.group(1)) / 100.0, ci / 100.0, verdict


def gate_keeps(score, verdict, accept):
    """SPRT verdict decides when there is one; undecided (or no SPRT): the score must reach --accept."""
    if verdict == "H1":
        return True
    if verdict == "H0":
        return False
    return score >= accept


# ------------------------------------------------------------------ loop
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="az", help="run folder (default az/)")
    ap.add_argument("--gens", type=int, default=10, help="generations to run (in total, counting earlier ones)")
    ap.add_argument("--games", type=int, default=400, help="self-play games per generation")
    ap.add_argument("--gate", type=int, default=400, help="paired gate games, candidate vs best (multiple of 4; run 1 used 240, "
                    "whose ±5 error bar let a no-better version through about 1 time in 4)")
    ap.add_argument("--accept", type=float, default=0.52, help="candidate must score at least this vs best")
    ap.add_argument("--window", type=int, default=3, help="train on the last N generations of self-play")
    ap.add_argument("--iters", type=int, default=250, help="ISMCTS iterations per decision")
    ap.add_argument("--horizon", type=int, default=4, help="playout turns at the leaf (0 = value net only)")
    ap.add_argument("--vmix", type=float, default=0.5, help="value net share of the leaf score")
    ap.add_argument("--cpuct", type=float, default=1.0)
    ap.add_argument("--temp", type=int, default=4, help="self-play: sample moves by visit share up to this turn")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-3, help="policy net learning rate")
    ap.add_argument("--vlr", type=float, default=2e-4,
                    help="value net learning rate (fine-tuning an already trained net: 1e-3 never beat the "
                         "starting net on held-out games in generations 3 and 5 of the first run)")
    ap.add_argument("--l2", type=float, default=1e-5)
    ap.add_argument("--phidden", type=int, default=64, help="policy net hidden units")
    ap.add_argument("--bench", type=int, default=0, help="after each accepted generation, play this many games vs Megatron")
    ap.add_argument("--start-value", help="value net to start from (default lorcana/value_net.json). A lorcana/nets.py "
                    "card-level net (e.g. trained on human games) switches the loop to card-level value training")
    ap.add_argument("--start-prior", help="policy net to start from (lorcana/policynet.py format; default none)")
    ap.add_argument("--human", nargs="*", default=[], help="tools/human_data.py folders: human positions added to "
                    "every card-level value net training (and its held-out check)")
    ap.add_argument("--human-max", type=int, default=0, help="at most this many human training positions per generation")
    ap.add_argument("--qmix", type=float, default=0.0, help="value target: share of the root search value mixed "
                    "with who won (0 = game result only, as runs 1-2; KataGo-style 0.5 suggested)")
    ap.add_argument("--full-iters", type=int, default=0, help="playout cap randomization: deep search budget for "
                    "a random --full-frac of self-play decisions; only those train the policy net (0 = off)")
    ap.add_argument("--full-frac", type=float, default=0.25)
    ap.add_argument("--dirichlet", type=float, default=0.0, help="root Dirichlet noise alpha in self-play (0 = off; "
                    "needs a policy prior)")
    ap.add_argument("--noise-frac", type=float, default=0.25, help="share of the root prior replaced by the noise")
    ap.add_argument("--gate-sprt", help="P0,P1 (points over 50%%): gate with h2h_all.py's sequential test, --gate "
                    "games at most; kept if it accepts, the --accept rule decides if it ends undecided")
    ap.add_argument("--bench-vs", default="megatron", help="opponent for --bench: megatron or optimus (or a config)")
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    out = os.path.abspath(os.path.join(ROOT, args.out) if not os.path.isabs(args.out) else args.out)
    os.makedirs(out, exist_ok=True)
    sp = os.path.join(out, "state.json")
    if os.path.exists(sp):
        state = json.load(open(sp))
        print(f"resuming {out} at generation {state['gen']}", flush=True)
    else:
        state = {"gen": 0, "best": {"value": os.path.abspath(args.start_value) if args.start_value else
                                    os.path.join(ROOT, "lorcana", "value_net.json"),
                                    "prior": os.path.abspath(args.start_prior) if args.start_prior else None, "gen": 0},
                 "history": []}
        open(os.path.join(out, "LOG.md"), "w").write(
            "| gen | decisions | value log loss (before -> after) | policy CE / top-1 (before -> after) | "
            "gate vs best | kept | bench |\n|---|---|---|---|---|---|---|\n")
    while state["gen"] < args.gens:
        gen = state["gen"] + 1
        gd = os.path.join(out, f"gen_{gen}")
        os.makedirs(gd, exist_ok=True)
        best = state["best"]
        bkw = agent_kw(best, args)
        t0 = time.time()
        print(f"=== generation {gen}: best = gen {best['gen']} ===", flush=True)
        cards = _is_cards_net(best["value"])
        n = selfplay(os.path.join(gd, "selfplay.jsonl"), args.games, selfplay_kw(best, args), args.seed * 100 + gen,
                     args.temp, args.procs, rec="cards" if cards else True)
        paths = [os.path.join(out, f"gen_{k}", "selfplay.jsonl") for k in range(max(1, gen - args.window + 1), gen + 1)]
        rows = load_rows(paths)
        print(f"  training on {len(rows)} decisions from {len(paths)} generation(s)", flush=True)
        if cards:
            vb, va = train_value_cards(rows, best["value"], os.path.join(gd, "value.json"), args)
        else:
            vb, va = train_value(rows, best["value"], os.path.join(gd, "value.json"), args)
        print(f"  value net held-out log loss {vb[0]:.4f} -> {va[0]:.4f} (acc {100*vb[1]:.1f}% -> {100*va[1]:.1f}%)", flush=True)
        pb, pa = train_policy(rows, best.get("prior"), best["value"], os.path.join(gd, "policy.json"), args)
        print(f"  policy net held-out CE {pb[0]:.3f} -> {pa[0]:.3f}, top-1 agreement {100*pb[1]:.1f}% -> {100*pa[1]:.1f}%", flush=True)
        cand = {"value": os.path.join(gd, "value.json"), "prior": os.path.join(gd, "policy.json"), "gen": gen}
        ckw = agent_kw(cand, args)
        sc, ci, verdict = h2h(ckw, bkw, args.gate, 900000 + 1000 * args.seed + gen, os.path.join(gd, "gate"),
                              sprt=args.gate_sprt)
        kept = gate_keeps(sc, verdict, args.accept)
        print(f"  gate: candidate scores {100*sc:.1f}% +/- {100*ci:.1f} vs gen {best['gen']}"
              f"{f' (SPRT {verdict})' if verdict else ''} -> {'KEPT as new best' if kept else 'rejected'}", flush=True)
        bench = ""
        if kept:
            state["best"] = cand
            if args.bench:
                bs, bci, _ = h2h(ckw, args.bench_vs, args.bench, 950000 + gen,
                                 os.path.join(gd, "bench-" + re.sub(r"\W+", "_", args.bench_vs)[:20]))
                bench = f"{100*bs:.1f}% ± {100*bci:.1f} vs {args.bench_vs}"
                print(f"  bench: {bench}", flush=True)
        state["gen"] = gen
        state["history"].append({"gen": gen, "decisions": n, "value": [vb, va], "policy": [pb, pa],
                                 "gate": [sc, ci], "sprt": verdict, "kept": kept, "bench": bench, "minutes": round((time.time() - t0) / 60, 1)})
        json.dump(state, open(sp, "w"), indent=1)
        with open(os.path.join(out, "LOG.md"), "a") as fh:
            fh.write(f"| {gen} | {n} | {vb[0]:.3f} -> {va[0]:.3f} | {pb[0]:.2f}/{100*pb[1]:.0f}% -> {pa[0]:.2f}/{100*pa[1]:.0f}% | "
                     f"{100*sc:.1f}% ± {100*ci:.1f} | {'yes' if kept else 'no'} | {bench} |\n")
        print(f"  generation {gen} done in {(time.time() - t0) / 60:.1f} min", flush=True)
    print(f"best: generation {state['best']['gen']} ({state['best']})")


if __name__ == "__main__":
    main()
