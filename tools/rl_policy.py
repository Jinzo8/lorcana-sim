"""AlphaGo step 2: improve the human move model by self-play reinforcement learning (policy gradient, no search).

AlphaGo's order was: (1) copy human moves (SL policy), (2) improve that policy by playing it against earlier
versions of itself and rewarding the moves of won games (RL policy), (3) train a value net on the RL policy's
games, (4) use both in the search. Step 1 here is lorcana/data/human_policy4.json (the net behind CODY, MOOO and
MATT). This tool is step 2.

Each iteration:
  1. play --games games, the learner (the current net, sampling its moves at --temp) against an opponent drawn from
     the pool: earlier snapshots of the learner (AlphaGo's fix for over-fitting to one opponent) and the four human
     bots CODY, MOOO, MATT and ZACH (fixed anchors, so it can't drift into beating only itself). Every deck pairing
     in --decks, both seats, random play order;
  2. REINFORCE on the learner's own decisions: raise the log-probability of each move in proportion to
     (result - baseline), result +1 win / -1 loss / 0 draw, baseline = the learner's mean result against that
     opponent in this iteration (all snapshots pooled as one) (cuts variance; ZACH losses don't push every move down);
  3. every --snap-every iterations, the net joins the pool; every --eval-every, it plays MOOO in h2h_all.py's
     paired format at temp 0, and the result goes to LOG.md. Row 0 of LOG.md is the starting net's own score, the
     mark to beat (MOOO has had extra rules on top of the same net since 2026-12-09, so it is not 50%).

Inking and mulligans stay the human-like rules every bot uses (GreedyPolicy with the human ink model, MOOO's
mulligan), so only the move choice learns. Hidden information is handled the way people handle it: the net only
sees its own hand and the board. Shuffles are new every game, so luck averages out over many cheap games
(about 0.3 core-seconds per game without ZACH).

    python tools/rl_policy.py --out rl1 --iters 200                 # run folder rl1/ (resumes if stopped)
    python tools/rl_policy.py --out rl-smoke --iters 2 --games 16 --eval-games 16 --eval-every 2   # smoke test
    python h2h_all.py '{"ai":"human","kw":{"net_file":"rl1/snap_0050.json"}}' mooo --sprt 0,5 --games 2000

The snapshots are ordinary human-net files, so any snapshot can be used as a bot or as an ISMCTS prior.
"""
import argparse
import json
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

from lorcana.ai import GreedyPolicy, HumanPolicy, evaluate  # noqa: E402
from lorcana.bots import bot_config  # noqa: E402
from lorcana.decks import DECKS, EXTRA_DECKS  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana.humannet import HumanNet, raw_rows, rating_ctx  # noqa: E402

ALL_DECKS = {**DECKS, **EXTRA_DECKS}
START = os.path.join(ROOT, "lorcana", "data", "human_policy4.json")
# the learner mulligans like MOOO (people's keep rates, temp 0), so it differs from MOOO only in its moves
LEARNER_MULL = {"mull_style": "steady", "mull_human": 0.0}


class RLPolicy(HumanPolicy):
    """HumanPolicy on an in-memory net that samples at temp and (record=True) logs each choice as
    (dense, rows, chosen index) in self.traj, the same rows HumanNet.fit trains on."""

    def __init__(self, seed, net, temp=1.0, record=False):
        super().__init__(seed)
        self.net, self.temp, self.record = net, temp, record
        self.traj, self.logp, self.vfeat = [], [], []
        self._pending = None

    def choose_action(self, g, p, actions):
        self._pending = None
        a = super().choose_action(g, p, actions)
        # GreedyPolicy.choose_action can replace the pick (support plans, challenge-first ordering): only moves the
        # net actually chose are on-policy, so the rest are not learned from
        if self._pending is not None and self._pending[1] == a:
            self.traj.append(self._pending[0])
            self.logp.append(self._pending[2])
            self.vfeat.append(self._pending[3])
        self._pending = None
        return a

    def _choose_action(self, g, p, actions):
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            return self.choose_ink(g, p, inks, actions)
        if len(actions) == 1:
            return actions[0]
        net = self.net
        # features are relative to every legal non-ink move, as in training (lorcana/ai.py human_logp)
        full = [a for a in g.legal_actions() if a[0] != "ink"] if g.active == p else []
        if not full or any(a not in full for a in actions):
            full = list(actions)
        gs = None
        if not net.no_gain:
            base = evaluate(g, p)
            gs = [0.0 if a[0] == "end" else GreedyPolicy.score_action(self, g, p, a) - base for a in full]
        dense, rows = raw_rows(g, p, full, gs)
        if net.rating_input:
            dense = dense + rating_ctx(net.rating)
        rows = [rows[full.index(a)] for a in actions]
        X, seg, kk, cc, tt, Phi = net.batch([(dense, rows, 0)])
        z, _ = net._forward(X, seg, kk, cc, tt, Phi)
        if self.temp > 0:
            z = z / self.temp
            pr = np.exp(z - z.max())
            pr /= pr.sum()
            j = int(min(len(pr) - 1, np.searchsorted(np.cumsum(pr), self.rng.random())))
        else:
            j = int(np.argmax(z))
        if self.record:
            lz = z - z.max()
            self._pending = ((dense, rows, j), actions[j], float(lz[j] - np.log(np.exp(lz).sum())), vfeat(g, p))
        return actions[j]


def vfeat(g, p):
    """The critic's view of the position before a decision: lorcana/nets.ValueNet's inputs (dense features, and the
    card ids in own hand, own play, opponent play, opponent discard; the opponent's hand stays hidden)."""
    from lorcana import encode as E
    me, op = g.players[p], g.players[1 - p]
    return list(E.dense(g, p)), [[g.cr(u).def_id for u in zone] for zone in (me.hand, me.play, op.play, op.discard)]


def critic_rows(critic, feats):
    """ValueNet.predict inputs for a list of vfeat() results."""
    nc, vm = critic.nc, critic.vmap
    return ([d for d, _ in feats],
            [[z * nc + vm.get(c, 0) for z, ids in enumerate(zones) for c in ids] for _, zones in feats])


def critic_values(critic, games):
    """Per game, the critic's value of each recorded decision on the reward scale (2 P(win) - 1)."""
    out = []
    for r in games:
        if not r["vfeat"]:
            out.append([])
            continue
        z = critic.predict(*critic_rows(critic, r["vfeat"]))
        out.append(list(2.0 / (1.0 + np.exp(-z)) - 1.0))
    return out


def critic_update(critic, games, lr, epochs):
    """Fine-tune the critic on this iteration's positions, target = the learner won (1), lost (0), drew (0.5).
    Returns the held-out-style check on the same games before the update: (log loss, winner called)."""
    feats, y = [], []
    for r in games:
        feats += r["vfeat"]
        y += [(r["z"] + 1.0) / 2.0] * len(r["vfeat"])
    if not feats:
        return None
    D, S = critic_rows(critic, feats)
    before = (critic.log_loss(D, S, y), critic.accuracy(D, S, y))
    critic.fit(D, S, y, epochs=epochs, lr=lr, keep_norm=True, log=lambda *_: None)
    return before


# ---------------------------------------------------------------- workers
_W = {}


def _winit(learner_json, temp):
    _W["learner"] = HumanNet.from_json(learner_json)
    _W["temp"] = temp
    _W["snaps"] = {}


def _opponent(spec, seed):
    """spec: a bot name (cody / mooo / matt / zach) or a snapshot file."""
    cfg = bot_config(spec)
    if cfg is not None:
        import h2h_all as H
        return H.make(cfg, seed)
    net = _W["snaps"].get(spec)
    if net is None:
        with open(spec) as f:
            net = _W["snaps"][spec] = HumanNet.from_json(json.load(f))
    pol = RLPolicy(seed, net, temp=_W["temp"])
    pol.mull_style, pol.mull_human = LEARNER_MULL["mull_style"], LEARNER_MULL["mull_human"]
    return pol


def _play(job):
    seed, spec, da, db, seat, first = job
    me = RLPolicy(seed * 2 + 1, _W["learner"], temp=_W["temp"], record=True)
    me.mull_style, me.mull_human = LEARNER_MULL["mull_style"], LEARNER_MULL["mull_human"]
    opp = _opponent(spec, seed * 2 + 2)
    pols = [me, opp] if seat == 0 else [opp, me]
    g = Game([ALL_DECKS[da], ALL_DECKS[db]], pols, seed=seed, first=first)
    w = g.play_game()
    z = 0.0 if w is None else (1.0 if w == seat else -1.0)
    margin = (g.players[seat].lore - g.players[1 - seat].lore) / 20.0
    return {"spec": spec, "z": z, "margin": margin, "turns": g.turn, "traj": me.traj, "logp": me.logp,
            "vfeat": me.vfeat}


# ---------------------------------------------------------------- learner
def _group(spec):
    """Baseline group of an opponent: each bot on its own, every snapshot together. A baseline per snapshot was
    the mean of only the few games against that snapshot (128 pool games over up to 20 snapshots), which shrank
    each advantage by (n - 1) / n and zeroed the games of any snapshot met only once."""
    return spec if bot_config(spec) is not None else "pool"


def pg_update(net, games, adam, lr, l2, anchor, batch=512, epochs=1, clip=0.2, margin=0.0, temp=1.0, values=None):
    """REINFORCE over this iteration's decisions (sampled at temp). Reward = result (+1/-1/0) + margin x final lore difference / 20;
    advantage = reward - the mean reward against that opponent this iteration (all snapshots count as one opponent). epochs > 1: PPO-style, several passes
    over the same games with each move's probability ratio to the sampling policy clipped to 1 +/- clip (so the
    reused data can't push the net far from the policy that played it). values (one list per game, from a critic, on the
    reward scale): actor-critic, each decision's advantage is reward - its own value instead of the per-opponent mean.
    Returns (decisions, mean |advantage|)."""
    rew = [r["z"] + margin * r.get("margin", 0.0) for r in games]
    by = {}
    for r, x in zip(games, rew):
        by.setdefault(_group(r["spec"]), []).append(x)
    base = {k: sum(v) / len(v) for k, v in by.items()}
    items, adv, old = [], [], []
    for gi, (r, x) in enumerate(zip(games, rew)):
        if values is not None:
            items += r["traj"]
            adv += [x - v for v in values[gi]]
            old += r.get("logp") or [0.0] * len(r["traj"])
            continue
        a = x - base[_group(r["spec"])]
        if a == 0.0:
            continue
        items += r["traj"]
        adv += [a] * len(r["traj"])
        old += r.get("logp") or [0.0] * len(r["traj"])
    if not items:
        return 0, 0.0
    n = len(items)
    adv, old = np.asarray(adv), np.asarray(old)
    P = net.P
    for ep in range(epochs):
        order = np.random.default_rng(adam["t"]).permutation(n)
        for st in range(0, n, batch):
            idx = order[st:st + batch]
            its = [items[i] for i in idx]
            w = adv[idx] / len(idx)
            if epochs > 1:
                zs = net._logits_all(its)
                zs = [z / temp for z in zs]
                lp = np.asarray([z[t] - z.max() - np.log(np.exp(z - z.max()).sum()) for z, (_, _, t) in zip(zs, its)])
                ratio = np.exp(lp - old[idx])
                # PPO: gradient of min(ratio A, clip(ratio) A); zero where the clipped term is the smaller one
                live = np.where(adv[idx] > 0, ratio < 1 + clip, ratio > 1 - clip)
                w = w * ratio * live
            gr = net._grads(its, w, l2, anchor, temp=temp)
            adam["t"] += 1
            t = adam["t"]
            for k in P:
                adam["m"][k] = 0.9 * adam["m"][k] + 0.1 * gr[k]
                adam["s"][k] = 0.999 * adam["s"][k] + 0.001 * gr[k] ** 2
                P[k] -= lr * (adam["m"][k] / (1 - 0.9 ** t)) / (np.sqrt(adam["s"][k] / (1 - 0.999 ** t)) + 1e-8)
    return n, float(np.abs(adv).mean())


def save_net(net, path):
    with open(path, "w") as f:
        json.dump(net.to_json(), f)


def evaluate_vs(snap, opp, games, seed):
    """h2h_all.py, paired, its 8 main decks: the snapshot at temp 0 with MOOO's mulligan vs opp.
    Returns (score %, +/-, first report line)."""
    cfg = {"ai": "human", "kw": {"net_file": os.path.abspath(snap), "temp": 0.0}, **LEARNER_MULL}
    cmd = [sys.executable, os.path.join(ROOT, "h2h_all.py"), json.dumps(cfg), opp, "--games", str(games),
           "--seed", str(seed)]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True).stdout
    m = re.search(r"scores ([\d.]+)% \+/- ([\d.na]+)", out)
    line = out.strip().splitlines()[0] if out.strip() else "(no output)"
    if not m:
        return None, None, line
    return float(m.group(1)), m.group(2), line


def run_evals(snap, A, it):
    """Every --eval-vs opponent, as one LOG cell."""
    parts = []
    for opp in A.eval_vs.split(","):
        sc, ci, line = evaluate_vs(snap, opp, A.eval_games, 777000 + it)
        print("  " + line, flush=True)
        parts.append(f"vs {opp.upper()} {sc:.1f}% ± {ci}" if sc is not None else f"vs {opp}: failed")
    return "; ".join(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="rl1", help="run folder (resumes from its state.json)")
    ap.add_argument("--start", default=START, help="starting net (the SL policy)")
    ap.add_argument("--iters", type=int, default=200)
    ap.add_argument("--games", type=int, default=256, help="games per iteration")
    ap.add_argument("--temp", type=float, default=1.0, help="move sampling temperature in self-play")
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--epochs", type=int, default=1, help="passes over each iteration's games (> 1: PPO clipping)")
    ap.add_argument("--clip", type=float, default=0.2, help="PPO ratio clip with --epochs > 1")
    ap.add_argument("--margin", type=float, default=0.0,
                    help="reward += margin x (my lore - opponent lore) / 20 at the end of the game")
    ap.add_argument("--critic", help="value net file (lorcana/nets.ValueNet, e.g. results/baseline/value.json): "
                    "actor-critic, each decision's advantage = result - the critic's value of that position; the critic "
                    "is fine-tuned on every iteration's games and saved as critic.json")
    ap.add_argument("--critic-lr", type=float, default=1e-3)
    ap.add_argument("--critic-epochs", type=int, default=1)
    ap.add_argument("--l2", type=float, default=0.0, help="pull toward the starting net's weights (0 = off)")
    ap.add_argument("--bots", default="cody,mooo,matt,zach", help="fixed opponents (the human bots)")
    ap.add_argument("--bot-frac", type=float, default=0.5, help="share of games against the bots, rest vs snapshots")
    ap.add_argument("--zach-frac", type=float, default=0.25,
                    help="ZACH's share of the bot games relative to the others (he searches, so he is ~10x slower)")
    ap.add_argument("--snap-every", type=int, default=5, help="iterations between pool snapshots")
    ap.add_argument("--pool-max", type=int, default=20, help="snapshots kept in the opponent pool (newest)")
    ap.add_argument("--eval-every", type=int, default=10)
    ap.add_argument("--eval-games", type=int, default=400, help="paired games vs MOOO per evaluation")
    ap.add_argument("--eval-vs", default="mooo", help="comma-separated opponents for each evaluation")
    ap.add_argument("--decks", help="comma-separated deck pool (default: all 12)")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--seed", type=int, default=1)
    A = ap.parse_args()

    out = os.path.abspath(A.out)
    os.makedirs(out, exist_ok=True)
    state_f = os.path.join(out, "state.json")
    log_f = os.path.join(out, "LOG.md")
    with open(A.start) as f:
        start_json = json.load(f)
    if os.path.exists(state_f):
        with open(state_f) as f:
            st = json.load(f)
        with open(os.path.join(out, "cur.json")) as f:
            net = HumanNet.from_json(json.load(f))
        z = np.load(os.path.join(out, "adam.npz"))
        adam = {"t": st["adam_t"], "m": {k: z["m_" + k] for k in net.P}, "s": {k: z["s_" + k] for k in net.P}}
        print(f"resuming {out} at iteration {st['iter']}", flush=True)
    else:
        net = HumanNet.from_json(start_json)
        st = {"iter": 0, "adam_t": 0, "pool": [], "args": vars(A)}
        adam = {"t": 0, "m": {k: np.zeros_like(v) for k, v in net.P.items()},
                "s": {k: np.zeros_like(v) for k, v in net.P.items()}}
        snap0 = os.path.join(out, "snap_0000.json")
        save_net(net, snap0)
        st["pool"] = [snap0]
        with open(log_f, "w") as f:
            f.write(f"# RL self-play run `{A.out}`\n\nStart: `{os.path.relpath(A.start, ROOT)}`. Args: `{json.dumps(vars(A))}`\n\n"
                    "| Iter | Games | Win vs pool | Win vs bots | Decisions | Min | Eval |\n|---|---|---|---|---|---|---|\n")
            # iteration 0: the starting net itself, so later evals have a mark to beat (the human bots have their
            # own extras since 2026-12-09, so the plain start net no longer scores 50% against MOOO)
            if A.eval_games > 0:
                f.write(f"| 0 | - | - | - | - | - | {run_evals(snap0, A, 0)} |\n")
    anchor = HumanNet.from_json(start_json).P if A.l2 > 0 else None
    critic = None
    if A.critic:
        from lorcana.nets import ValueNet
        cf = os.path.join(out, "critic.json")
        with open(cf if os.path.exists(cf) else A.critic) as f:
            critic = ValueNet.from_json(json.load(f))
    names = A.decks.split(",") if A.decks else list(ALL_DECKS)
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i:]]
    bots = [b for b in A.bots.split(",") if b]
    bot_w = [A.zach_frac if b == "zach" else 1.0 for b in bots]

    while st["iter"] < A.iters:
        it = st["iter"] + 1
        t0 = time.time()
        rng = random.Random(A.seed * 100003 + it)
        jobs = []
        for k in range(A.games):
            if bots and (rng.random() < A.bot_frac or not st["pool"]):
                spec = rng.choices(bots, bot_w)[0]
            else:
                spec = rng.choice(st["pool"])
            da, db = rng.choice(pairs)
            jobs.append((A.seed * 10_000_000 + it * 10_000 + k, spec, da, db, rng.randrange(2), rng.randrange(2)))
        with mp.Pool(A.workers, initializer=_winit, initargs=(net.to_json(), A.temp)) as pool:
            games = pool.map(_play, jobs, chunksize=1)
        values = critic_values(critic, games) if critic is not None else None
        n, madv = pg_update(net, games, adam, A.lr, A.l2, anchor, epochs=A.epochs, clip=A.clip, margin=A.margin,
                            temp=A.temp, values=values)
        cnote = ""
        if critic is not None:
            chk = critic_update(critic, games, A.critic_lr, A.critic_epochs)
            if chk:
                cnote = f" critic before update: log loss {chk[0]:.3f}, winner {100 * chk[1]:.1f}%"
            with open(os.path.join(out, "critic.json"), "w") as f:
                json.dump(critic.to_json(), f)
        vb = [r["z"] for r in games if bot_config(r["spec"]) is not None]
        vp = [r["z"] for r in games if bot_config(r["spec"]) is None]
        pct = lambda v: f"{50 * (1 + sum(v) / len(v)):.1f}% ({len(v)})" if v else "-"
        st["iter"], st["adam_t"] = it, adam["t"]
        save_net(net, os.path.join(out, "cur.json"))
        np.savez(os.path.join(out, "adam.npz"), **{"m_" + k: v for k, v in adam["m"].items()},
                 **{"s_" + k: v for k, v in adam["s"].items()})
        snap = None
        if it % A.snap_every == 0 or it % A.eval_every == 0 or it == A.iters:
            snap = os.path.join(out, f"snap_{it:04d}.json")
            save_net(net, snap)
            if it % A.snap_every == 0:
                st["pool"] = (st["pool"] + [snap])[-A.pool_max:]
        # save the iteration before the (slow) evaluation: stopping during it used to resume this iteration again
        # on the already-updated net (a second update) instead of the next one
        with open(state_f, "w") as f:
            json.dump(st, f)
        ev = ""
        if snap and (it % A.eval_every == 0 or it == A.iters):
            ev = run_evals(snap, A, it)
        mins = (time.time() - t0) / 60
        with open(log_f, "a") as f:
            f.write(f"| {it} | {len(games)} | {pct(vp)} | {pct(vb)} | {n} | {mins:.1f} | {ev} |\n")
        print(f"iter {it}: vs pool {pct(vp)}, vs bots {pct(vb)}, {n} decisions, |adv| {madv:.2f}, "
              f"{mins:.1f} min {ev}{cnote}", flush=True)


if __name__ == "__main__":
    main()
