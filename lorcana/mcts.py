"""MCTSPolicy ("Megatron"): an independent rival AI, built only on the rules engine.
The existing LookaheadPolicy in ai.py is "Optimus".

Why it exists: the main AI (ai.py, LookaheadPolicy) has only ever been measured against itself, so flaws
it shares with itself stay hidden. This player shares none of its logic. It does not import ai.py: no
evaluation function, no weights, no card lists, no deck-specific rules, no effect-choice heuristics.

How it plays (determinized flat Monte Carlo search with UCB1 at the root):
- At every decision it has the engine's legal actions. For each playout it copies the game, re-deals
  what it can't see (the opponent's hand from their hand + deck, and its own deck order), takes one
  root action, then lets a light random playout policy play on for `horizon` more turns (both
  players). The playout scores 1 for a win, 0 for a loss, 0.5 for a draw; if the game hasn't ended,
  0.5 + 0.5 * tanh(lead / 6), where lead = lore lead + board * (lore your characters in play can
  quest for, minus theirs). Both numbers come straight from the rules engine. UCB1 spreads the playout budget over root actions,
  and the action with the most playouts is played.
- Choices inside effects (targets, "may" effects, discards, modes): the playouts of each root action
  make these choices at random and remember which option led to which result, so when the chosen
  action really resolves, every choice it asks is answered with the option that did best in search.
- Mulligan: a few candidate hands (keep all, or bottom every card costing at least k) are each played
  out to the end of the game from the same shuffles, and the best-scoring one is kept.

The playout policy only knows the rules: ink a card if it hasn't, then pick a random legal action, with
weights by action type (questing and playing cards are likelier than ending the turn), and challenges
weighted by plain strength/willpower arithmetic (one that banishes the defender and survives is likelier).
It never looks at card text or card names.

Options (all optional): iters (playouts per decision, default 250), c (UCB1 exploration, 0.7),
horizon (turns a playout runs past the current one, default 4; None = play to the end of the game),
board (weight of board lore in the score, 1.0), mull_iters (playouts per mulligan candidate, 24),
weights (playout weights per action type), smart (challenge arithmetic in playouts, True).

Tuning (60-game screens vs Optimus, every deck pairing): full random playouts 8%; horizon 4 22%;
+ quest-heavy playouts and board lore 32%; 250 playouts instead of 100 37%.
"""
import math
import random

from .engine import GameOver

PLAYOUT_W = {"ink": 30.0, "play": 8.0, "shift": 8.0, "sing": 6.0, "quest": 15.0, "challenge": 3.0,
             "move": 1.5, "boost": 2.0, "end": 0.5}
OTHER_W = 2.0   # activated abilities and anything else


def _key(x):
    try:
        hash(x)
        return x
    except TypeError:
        return repr(x)


def rehide(g, p, rng):
    """Re-deal the information player p cannot see: the opponent's hand (cards p has seen go back to the
    same hand) and both decks' order."""
    o = 1 - p
    op = g.players[o]
    known = [u for u in op.hand if u in op.known_hand]
    pool = [u for u in op.hand if u not in op.known_hand] + op.deck
    rng.shuffle(pool)
    k = len(op.hand) - len(known)
    op.hand, op.deck = known + pool[:k], pool[k:]
    for u in op.hand:
        g.c(u).zone = "hand"
    for u in op.deck:
        g.c(u).zone = "deck"
    rng.shuffle(g.players[p].deck)


class PlayoutPolicy:
    """Fast random policy used inside playouts. Optionally records the choices made while recording is on."""

    def __init__(self, rng, weights=None, smart=True):
        self.rng = rng
        self.smart = smart
        self.w = weights or PLAYOUT_W
        self.record = None        # list of (kind, ordinal, option key) while a root action resolves
        self._ord = {}

    def mulligan(self, g, p, hand):
        return []

    def choose_action(self, g, p, actions):
        w = self.w
        if not g.players[p].inked:
            inks = [a for a in actions if a[0] == "ink"]
            if inks and self.rng.random() < 0.85:
                return self.rng.choice(inks)
        ws = [w.get(a[0], OTHER_W) for a in actions]
        if self.smart:
            for i, a in enumerate(actions):
                if a[0] == "challenge":
                    ws[i] *= challenge_factor(g, a[1], a[2])
        return self.rng.choices(actions, ws)[0]

    def choose(self, g, p, kind, options, info):
        opts = list(options)
        if info.get("may") and None not in opts:
            opts.append(None)
        if not opts:
            return None
        x = self.rng.choice(opts)
        if self.record is not None:
            n = self._ord.get(kind, 0)
            self._ord[kind] = n + 1
            self.record.append((kind, n, _key(x)))
        return x


def challenge_factor(g, att, dfn):
    """Rules arithmetic only: does the attacker banish the defender, and does it survive?"""
    try:
        hit = max(0, g.strength(att, challenging=True) - g.resist(dfn))
        back = max(0, g.strength(dfn) - g.resist(att))
        kills = hit >= g.willpower(dfn) - g.cr(dfn).damage
        dies = back >= g.willpower(att) - g.cr(att).damage
    except Exception:
        return 1.0
    if kills and not dies:
        return 5.0
    if kills:
        return 1.5
    return 0.15 if dies else 0.4


def playout(h, p, pol, horizon=None, board=0.0):
    """Play h to the end (or `horizon` more turns) with pol for both players. Returns p's result in [0, 1]."""
    h.policies = [pol, pol]
    start = h.turn
    try:
        while not h.ended:
            if horizon is not None and h.turn - start >= horizon:
                break
            h.take_turn()
    except GameOver:
        pass
    return score(h, p, board)


def score(h, p, board=0.0):
    if h.ended:
        return 0.5 if h.winner is None else (1.0 if h.winner == p else 0.0)
    lead = h.players[p].lore - h.players[1 - p].lore
    if board:
        lead += board * (board_lore(h, p) - board_lore(h, 1 - p))
    return 0.5 + 0.5 * math.tanh(lead / 6.0)


def board_lore(h, q):
    """Lore q's characters in play can quest for next turn (from the rules' lore values)."""
    n = 0
    for u in h.chars(q):
        try:
            n += h.lore_value(u)
        except Exception:
            pass
    return n


class MCTSPolicy:
    name = "mcts"

    def __init__(self, seed=None, w=None, iters=250, c=0.7, horizon=4, mull_iters=24, weights=None,
                 smart=True, board=1.0, **_ignored):
        self.smart, self.board = smart, board
        self.rng = random.Random(seed)
        self.iters, self.c, self.horizon = iters, c, horizon
        self.mull_iters = mull_iters
        self.pw = dict(PLAYOUT_W, **(weights or {}))
        self.pending = None   # choice stats for the action being resolved: (kind, ordinal) -> {option: [sum, n]}
        self._ord = {}
        self.stats = {"decisions": 0, "playouts": 0}

    # --------------------------------------------------------------- main phase
    def choose_action(self, g, p, actions):
        self.pending, self._ord = None, {}
        if len(actions) == 1:
            return actions[0]
        self.stats["decisions"] += 1
        n_a = len(actions)
        tot = [0.0] * n_a
        cnt = [0] * n_a
        choice_stats = [dict() for _ in range(n_a)]
        budget = max(self.iters, 2 * n_a)
        for it in range(budget):
            if it < n_a:
                i = it
            else:
                logn = math.log(it)
                i = max(range(n_a), key=lambda j: tot[j] / cnt[j] + self.c * math.sqrt(logn / cnt[j]))
            r, rec = self._simulate(g, p, actions[i])
            tot[i] += r
            cnt[i] += 1
            cs = choice_stats[i]
            for kind, n, x in rec:
                s = cs.setdefault((kind, n), {}).setdefault(x, [0.0, 0])
                s[0] += r
                s[1] += 1
        self.stats["playouts"] += budget
        best = max(range(n_a), key=lambda j: (cnt[j], tot[j]))
        self.pending = choice_stats[best]
        return actions[best]

    def _simulate(self, g, p, a):
        rng = random.Random(self.rng.random())
        h = g.clone()
        rehide(h, p, rng)
        pol = PlayoutPolicy(rng, self.pw, self.smart)
        h.policies = [pol, pol]
        rec = []
        try:
            if a[0] == "end":
                h.end_turn()
            else:
                pol.record = rec
                h.do(a)
                pol.record = None
                # finish this turn, then the rest of the game
                while True:
                    nxt = pol.choose_action(h, p, h.legal_actions())
                    if nxt[0] == "end":
                        break
                    h.do(nxt)
                h.end_turn()
        except GameOver:
            return score(h, p, self.board), rec
        finally:
            pol.record = None
        return playout(h, p, pol, self.horizon, self.board), rec

    # --------------------------------------------------------------- choices inside effects
    def choose(self, g, p, kind, options, info):
        opts = list(options)
        may = info.get("may")
        if may and None not in opts:
            opts.append(None)
        if not opts:
            return None
        n = self._ord.get(kind, 0)
        self._ord[kind] = n + 1
        st = self.pending.get((kind, n)) if self.pending else None
        if st:
            seen = [(st[_key(x)][0] / st[_key(x)][1], st[_key(x)][1], x) for x in opts if _key(x) in st]
            if seen:
                return max(seen, key=lambda t: (t[0], t[1]))[2]
        # Not covered by search (a choice on the opponent's turn, or an option no playout tried):
        # take the "yes" on yes/no questions, otherwise a random option. Kept rules-only on purpose.
        if True in opts:
            return True
        return self.rng.choice([x for x in opts if x is not None] or opts)

    # --------------------------------------------------------------- mulligan
    def mulligan(self, g, p, hand):
        costs = sorted({g.cr(u).d.cost for u in hand}, reverse=True)
        cands = [[]]
        for k in costs:
            back = [u for u in hand if g.cr(u).d.cost >= k]
            if len(back) <= 4 and back not in cands:
                cands.append(back)
        if len(cands) == 1:
            return []
        seeds = [self.rng.random() for _ in range(self.mull_iters)]
        best, best_v = [], -1.0
        for back in cands:
            v = 0.0
            for s in seeds:
                rng = random.Random(s)
                h = g.clone()
                pl = h.players[p]
                for u in back:
                    pl.hand.remove(u)
                    h.c(u).zone = "deck"
                    pl.deck.append(u)
                rng.shuffle(pl.deck)
                for _ in back:
                    u = pl.deck.pop(0)
                    pl.hand.append(u)
                    h.c(u).zone = "hand"
                rehide(h, p, rng)
                v += playout(h, p, PlayoutPolicy(rng, self.pw, self.smart), self.horizon, self.board)
            self.stats["playouts"] += len(seeds)
            if v > best_v:
                best, best_v = back, v
        return best
