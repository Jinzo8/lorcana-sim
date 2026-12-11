"""Python side of the bot parity check (rust/src/bin/bottrace.rs): bot-vs-bot games (CODY, MATT, MOOO from
lorcana/bots.py) that write every decision as a trace line.

numpy's BLAS and SIMD kernels (matrix products, np.exp, pairwise sums) can round the last bit differently from a
plain loop, and differently on different machines. For an exact comparison this script swaps the four places the
bots use numpy (HumanNet.scores, ValueNet.logit, ai.human_logp, HumanPolicy._pick) for the same arithmetic as plain
Python loops over math.tanh / math.exp / math.log, in the order the Rust port uses. The logic is unchanged.
--numpy keeps numpy, to measure how often the real thing differs.

Usage (repo root): python rust/parity/py_bots.py <bot-a> <bot-b> <deck-a> <deck-b> <first-seed> <n-games> [--numpy]

Compare with `bottrace cody-v4 matt-v4 ...`: in Rust the plain names play on the v5 human move model since
2026-12-10, and the Python bots are the v4 ones. Here "cody-v4" and "cody" are the same bot.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from py_trace import dump, fmt_action, join, resolve_deck  # noqa: E402
from lorcana import ai, humannet, nets  # noqa: E402
from lorcana import encode as E  # noqa: E402
from lorcana.bots import bot_config  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana.fundamentals import logits as fund_logits  # noqa: E402


def _lists(obj, keys):
    c = getattr(obj, "_pl", None)
    if c is None:
        c = obj._pl = {k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in keys.items()}
    return c


def human_scores(self, g, p, actions, gains=None):
    dense, rows = humannet.raw_rows(g, p, actions, None if self.no_gain else gains)
    L = _lists(self, {"mean": self.mean, "std": self.std, "pmean": self.pmean, "pstd": self.pstd, **self.P})
    x = [(v - m) / s for v, m, s in zip(dense, L["mean"], L["std"])]
    xb = [1.0] + x
    out = []
    for k, c, t, phi in rows:
        cc, tt = self.idx(c), self.idx(t)
        ph = [(v - m) / s for v, m, s in zip(phi, L["pmean"], L["pstd"])]
        s = 0.0
        for w, xv in zip(L["Wk"][k], xb):
            s += w * xv
        pw = 0.0
        for w, v in zip(L["Wp"], ph):
            pw += w * v
        lin = s + L["Wc"][k][cc] + L["Wt"][tt] + pw
        if not self.hidden:
            out.append(lin)
            continue
        onehot = [0.0] * len(humannet.KINDS)
        onehot[k] = 1.0
        z = ph + x + onehot
        av = 0.0
        H = L["H"]
        for j in range(self.hidden):
            acc = 0.0
            for i, zi in enumerate(z):
                acc += zi * H[i][j]
            av += math.tanh(acc + L["b"][j]) * L["v"][j]
        out.append(lin + av)
    return out


def value_logit(self, g, p):
    L = _lists(self, {"mean": self.mean, "std": self.std, "Wd": self.Wd, "Ws": self.Ws, "b1": self.b1,
                      "w2": self.w2, "wlin": self.wlin})
    x = [(v - m) / s for v, m, s in zip(E.dense(g, p), L["mean"], L["std"])]
    idx = self.sparse(g, p)
    hn = len(L["b1"])
    h = []
    for j in range(hn):
        acc = 0.0
        for i, xi in enumerate(x):
            acc += xi * L["Wd"][i][j]
        h.append(L["b1"][j] + acc)
    if idx:
        s = list(L["Ws"][idx[0]])
        for k in idx[1:]:
            for j in range(hn):
                s[j] += L["Ws"][k][j]
        h = [a + b for a, b in zip(h, s)]
    t = 0.0
    for j in range(hn):
        t += math.tanh(h[j]) * L["w2"][j]
    l = 0.0
    for i, xi in enumerate(x):
        l += xi * L["wlin"][i]
    return t + self.b2 + l


def human_logp(pol, path, g, p, acts, gains=None):
    net = ai._load_human_net(path)
    base = None

    def gain_of(a):
        nonlocal base
        if a[0] == "end":
            return 0.0
        if base is None:
            base = ai.evaluate(g, p)
        return ai.GreedyPolicy.score_action(pol, g, p, a) - base
    full = [a for a in g.legal_actions() if a[0] != "ink"] if g.active == p else []
    if not full or any(a not in full for a in acts):
        full = list(acts)
    pos = [full.index(a) for a in acts]
    if net.no_gain:
        gs = None
    else:
        given = dict(zip(pos, gains)) if gains is not None else {}
        gs = [given[j] if j in given else gain_of(a) for j, a in enumerate(full)]
    z = net.scores(g, p, full, gs)
    z = [z[j] for j in pos]
    m = max(z)
    z = [v - m for v in z]
    s = 0.0
    for v in z:
        s += math.exp(v)
    ls = math.log(s)
    return [v - ls for v in z]


def argmax(v):
    best = 0
    for i in range(1, len(v)):
        if v[i] > v[best]:
            best = i
    return best


def pick(self, g, p, actions):
    """HumanPolicy._pick with plain-float arithmetic (same steps)."""
    if self.guard:
        a = self._guard_move(g, p, actions)
        if a is not None:
            self._tally(g, p, actions, a)
            return a
    gains = None
    if self.gain:
        base = ai.evaluate(g, p)
        gains = [0.0 if a[0] == "end" else self.score_action(g, p, a) - base for a in actions]
    lp = ai.human_logp(self, self.net_file, g, p, actions, gains)
    top = actions[argmax(lp)]
    self.agree[1] += 1
    if self.bias:
        lp = [x + self.bias.get(a[0], 0.0) for x, a in zip(lp, actions)]
    if self.gain:
        lp = [x + self.gain * gv for x, gv in zip(lp, gains)]
    if self.trade:
        lp = [x + self._trade_logit(g, a) for x, a in zip(lp, actions)]
    if self.fund:
        lp = [x + f for x, f in zip(lp, fund_logits(g, p, actions, self.fund, self.fund_parts))]
    if self.temp > 0:
        lmax = max(lp)
        z = [x / self.temp if not (self.floor > 0 and not (x >= lmax + math.log(self.floor))) else -math.inf
             for x in lp]
        zmax = max(z)
        pr = [math.exp(v - zmax) for v in z]
        s = 0.0
        for q in pr:
            s += q
        pr = [q / s for q in pr]
        r, acc = self.rng.random(), 0.0
        for j, q in enumerate(pr):
            acc += q
            if r <= acc:
                self.agree[0] += actions[j] == top
                return actions[j]
    a = actions[argmax(lp)]
    self.agree[0] += a == top
    return a


def _tally(self, g, p, actions, a):
    lp = ai.human_logp(self, self.net_file, g, p, actions)
    self.agree[1] += 1
    self.agree[0] += actions[argmax(lp)] == a


def patch():
    humannet.HumanNet.scores = human_scores
    nets.ValueNet.logit = value_logit
    ai.human_logp = human_logp
    ai.HumanPolicy._pick = pick
    ai.HumanPolicy._tally = _tally


def _opt(o):
    # a waiting trigger of the bag (an "order" choice) prints as its id, which Rust passes as the option
    return str(getattr(o, "id", o)) if type(o).__name__ == "BagEntry" else str(o)


class Logged:
    """Logs what the bot decides; everything else goes to the bot."""

    def __init__(self, pol, trace):
        self.pol, self.trace = pol, trace

    @property
    def typed_decisions(self):
        # the bot answers hoisted choices itself (Game.ask checks the policy it holds, which is this wrapper)
        return getattr(self.pol, "typed_decisions", False)

    def mulligan(self, g, p, hand):
        back = self.pol.mulligan(g, p, hand)
        self.trace.append(f"mulligan P{p} {join(back)}")
        return back

    def choose_action(self, g, p, actions):
        a = self.pol.choose_action(g, p, actions)
        self.trace.append(dump(g))
        self.trace.append(f"  acts [{'; '.join(fmt_action(x) for x in actions)}] -> {fmt_action(a)}")
        return a

    def choose(self, g, p, kind, options, info):
        x = self.pol.choose(g, p, kind, options, info)
        self.trace.append(f"  ask P{p} {kind} [{','.join(_opt(o) for o in options)}] -> {_opt(x)}")
        return x


def make(name, seed):
    name = name[:-3] if name.endswith("-v4") else name
    extra = {}
    if name.endswith("-deven"):
        # "<bot>-deven": the bot with DEVEN's card-text features (bots.BOTS["deven"]: its w and feat), as in Rust
        from lorcana.bots import BOTS
        name = name[:-len("-deven")]
        extra = {"w": dict(BOTS["deven"]["w"]), "feat": list(BOTS["deven"]["kw"]["feat"])}
    cfg = bot_config(name)
    pol = ai.HumanPolicy(seed, **cfg["kw"], **extra)
    pol.mull_style = cfg["mull_style"]
    pol.mull_human = cfg["mull_human"]
    return pol


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--numpy" not in sys.argv:
        patch()
    ba, bb, da, db, s0, n = args[0], args[1], args[2], args[3], int(args[4]), int(args[5])
    out = []
    for s in range(s0, s0 + n):
        tr = []
        g = Game([resolve_deck(da), resolve_deck(db)],
                 [Logged(make(ba, s * 1000 + 1), tr), Logged(make(bb, s * 1000 + 2), tr)], seed=s, first=s % 2)
        w = g.play_game()
        out.append(f"GAME {s}")
        out += tr
        out.append(dump(g))
        out.append(f"RESULT {w} T{g.turn}")
        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()
        out = []


if __name__ == "__main__":
    main()
