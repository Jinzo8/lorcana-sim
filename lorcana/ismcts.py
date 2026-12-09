"""ISMCTSPolicy ("Megatron-T"): Megatron with a real search tree over its own turn.

Megatron (mcts.py) is flat: it tries each legal move once at the root and plays the rest of its own turn
at random, so it can't see that "play A, then B, then quest" beats any first move followed by random play.
This player is single-observer Information Set MCTS (Cowling, Powley & Whitehouse 2012), the AlphaGo-style
search adapted to hidden cards:

- Each iteration re-deals what the player can't see (mcts.rehide: the opponent's hand, both deck orders),
  then walks a tree of the player's own actions for this turn. Each node keeps visits and total score per
  child; an action is only compared with the other actions available in this re-deal (the "availability
  count" of ISMCTS replaces the parent's visit count in UCB1).
- One new node is added per iteration. From there the rest of the turn is played by Megatron's playout
  policy, then the position is judged: `horizon` more turns of playouts (0 = straight away, at the start
  of the opponent's turn) and Megatron's score, blended with the value network (vmix).
  Screens vs Megatron (288 paired games each, every deck pairing; results/ismcts/FINDINGS.md):
  horizon 4: 51.0% +/- 4.6 (default), horizon 1: 44.4% +/- 4.5, value net alone (horizon 0, vmix 1): 31.9% +/- 5.7.
- The tree stops at the end of the player's own turn: opponent moves depend on their hidden hand, so they
  stay inside the playouts / the value net.
- The root move with the most visits is played. Choices inside that move's effects are answered from the
  iterations that started with it, as in Megatron.

Like Megatron it imports only the rules engine and mcts.py (no ai.py). Mulligans, sanity filters at the
root, role/deny and the hand/ink score terms are Megatron's (this class extends MCTSPolicy).

value / prior also take lorcana/nets.py card-level nets (e.g. lorcana/value_net_cards.json, or nets trained on
human games by tools/human_data.py + tools/train_nets.py); the file's "kind" field tells the formats apart.

Options beyond Megatron's: iters (iterations per decision, 250), c (UCB1, 0.7), horizon (turns of playout
after this turn, 4), vmix (value net share at the leaf, 0.5), max_depth (actions deep the tree may grow, 12).
"""
import math
import random

from .engine import GameOver
from .mcts import HAND, INK, MCTSPolicy, PlayoutPolicy, playout, rehide, score


class Node:
    __slots__ = ("n", "w", "avail", "kids", "prior")

    def __init__(self):
        self.prior = None  # action -> policy net probability (PUCT), filled on first visit
        self.n = 0        # visits
        self.w = 0.0      # total score
        self.avail = 0    # iterations in which this action was legal at its parent
        self.kids = {}    # action -> Node


def _net_kind(path):
    """The "kind" field of a net file (lorcana/nets.py: "value"/"policy"..., lorcana/humannet.py: "human2"), or None."""
    import json
    if not isinstance(path, str):
        return None
    try:
        with open(path) as f:
            return json.load(f).get("kind")
    except (OSError, ValueError, AttributeError):
        return None


def _is_cards_net(path):
    """True for lorcana/nets.py nets (card-level, JSON with "kind"), False for valuenet.py / policynet.py ones."""
    import json
    if not isinstance(path, str):
        return False
    try:
        with open(path) as f:
            return "kind" in json.load(f)
    except (OSError, ValueError):
        return False


class _CardsValue:
    """lorcana/nets.py ValueNet as a value function: p's chance to win from g."""

    def __init__(self, path):
        from . import nets
        self.net = nets.load(path)

    def __call__(self, g, p):
        if g.ended:
            return 0.5 if g.winner is None else (1.0 if g.winner == p else 0.0)
        z = self.net.logit(g, p)
        return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


class _CardsPrior:
    """lorcana/nets.py PolicyNet (rules-only, no greedy gain) as move priors."""

    def __init__(self, path):
        from . import nets
        self.net = nets.load(path)

    def probs(self, g, p, actions):
        z = self.net.scores(g, p, actions, [0.0] * len(actions))
        m = max(z)
        e = [math.exp(x - m) for x in z]
        t = sum(e)
        return [x / t for x in e]


class _HumanPrior:
    """lorcana/humannet.py human move model (v2/v3, e.g. data/human_policy3_nogain.json) as PUCT move priors.

    The model scores main-phase moves other than inking (it was trained on those). While inking is legal, the ink
    choices share ink_share of the prior (default 0.5: people ink nearly every turn, usually first; giving inking
    only an average move's share left ISMCTS stuck on 1 ink in test games), split evenly. Use the rules-only ("nogain")
    files: the gain versions want Optimus's one-step greedy scores, which ISMCTS doesn't compute, so they get
    zeros here. temp > 1 flattens the model's distribution (the search relies on it less)."""

    def __init__(self, path, temp=1.0, ink_share=0.5, base=None):
        from .humannet import load_human
        self.net = load_human(path)
        self.temp, self.ink_share = temp, ink_share
        # base: a lorcana/policynet.py prior (e.g. results/az-run1/gen_4-policy.json) that decides how much of the
        # prior goes to inking and how it is split over the ink choices; the human model splits the rest
        self.base = None
        if base:
            from . import policynet
            self.base = policynet.get(base)

    def probs(self, g, p, actions):
        idx = [i for i, a in enumerate(actions) if a[0] != "ink"]
        ink = [i for i, a in enumerate(actions) if a[0] == "ink"]
        out = [0.0] * len(actions)
        bp = None
        if self.base is not None and ink and idx:
            bp = self.base.probs(g, p, actions)
            ink_mass = sum(bp[i] for i in ink)
        else:
            ink_mass = (self.ink_share if idx else 1.0) if ink else 0.0
        if idx:
            z = [float(x) / self.temp for x in self.net.scores(g, p, [actions[i] for i in idx], None)]
            m = max(z)
            e = [math.exp(x - m) for x in z]
            t = sum(e)
            for i, x in zip(idx, e):
                out[i] = (1.0 - ink_mass) * x / t
        for i in ink:
            out[i] = bp[i] if bp is not None else ink_mass / len(ink)
        return out


class ISMCTSPolicy(MCTSPolicy):
    name = "ismcts"

    def __init__(self, seed=None, w=None, iters=250, c=0.7, horizon=4, vmix=0.5, max_depth=12, prior=None,
                 cpuct=1.0, fpu=0.05, record=False, temp_turns=0, full_iters=None, full_frac=1.0, dirichlet=0.0,
                 noise_frac=0.25, prior_temp=1.0, prior_ink=0.5, prior_base=None, **kw):
        cards_value = _is_cards_net(kw.get("value"))
        if cards_value:
            vpath = kw.pop("value")
        super().__init__(seed, w=w, iters=iters, c=c, horizon=horizon, vmix=vmix, **kw)
        if cards_value:   # a card-level value net (lorcana/nets.py, e.g. trained on human games)
            self.value = (_CardsValue(vpath), vmix)
        self.max_depth = max_depth
        # policy net (lorcana/policynet.py): a weights path turns UCB1 into PUCT with the net's move priors
        self.pnet = None
        if prior and _net_kind(prior) == "human2":   # human move model (lorcana/humannet.py)
            self.pnet = _HumanPrior(prior, prior_temp, prior_ink, prior_base)
        elif prior and _is_cards_net(prior):
            self.pnet = _CardsPrior(prior)
        elif prior:
            from . import policynet
            self.pnet = policynet.get(prior)
        self.cpuct, self.fpu = cpuct, fpu
        # self-play (tools/alphazero.py): record=True keeps every searched decision in self.data
        # (position features, action features, root visit shares); temp_turns: up to this game turn the
        # move is drawn in proportion to visits instead of the most visited, for varied training games
        self.record, self.temp_turns, self.data = record, temp_turns, []
        # self-play only (tools/alphazero.py run 3 options; all off by default, and off = the same games as before):
        # full_iters / full_frac: playout cap randomization (KataGo). A random full_frac of decisions are searched
        # with full_iters iterations and marked "full" (only those become policy targets); the rest use iters.
        # dirichlet / noise_frac: AlphaZero root noise, prior = (1 - noise_frac) * prior + noise_frac * Dir(alpha),
        # so self-play tries moves the policy net rates low (needs a prior).
        self.full_iters, self.full_frac = full_iters, full_frac
        self.dirichlet, self.noise_frac = dirichlet, noise_frac
        self.stats["nodes"] = 0
        self.stats["depth"] = 0

    # --------------------------------------------------------------- main phase
    def choose_action(self, g, p, actions):
        self.pending, self._ord = None, {}
        if len(actions) > 1:
            actions = self._root_filter(g, p, actions)
        if len(actions) == 1:
            return actions[0]
        HAND["w"], HAND["cap"] = self.hand_w, self.hand_cap
        INK["w"], INK["early"] = (self.ink_w, self.hand_early) if self.stage else (0.0, 1.0)
        deny = self.deny
        if self.role:
            from .strategy import role_edge
            deny = max(0.6, min(1.6, self.deny * (1.0 + self.role_k * role_edge(g, p, self.deck_prior))))
        self._deny = deny
        self.stats["decisions"] += 1
        budget = self.iters
        full = True
        if self.full_iters:
            full = self.rng.random() < self.full_frac
            if full:
                budget = self.full_iters
        if self.ink_frac < 1.0 and all(a[0] in ("ink", "end") for a in actions):
            budget = int(budget * self.ink_frac)
        budget = max(budget, 2 * len(actions))
        root = Node()
        allowed = list(actions)
        if self.dirichlet and self.pnet is not None:
            self._noisy_root(g, p, root, allowed)
        choice_stats = {}
        for _ in range(budget):
            self._iterate(g, p, root, allowed, choice_stats)
        self.stats["playouts"] += budget
        best = max((a for a in actions if a in root.kids), key=lambda a: (root.kids[a].n, root.kids[a].w))
        if self.record:
            from .policynet import action_features
            from .valuenet import features
            vis = [root.kids[a].n if a in root.kids else 0 for a in actions]
            tot = float(sum(vis)) or 1.0
            row = {"p": p, "t": g.turn, "f": [round(x, 3) for x in features(g, p)],
                              "fo": [round(x, 3) for x in features(g, 1 - p)],
                              "a": [[round(x, 3) for x in action_features(g, p, a)] for a in actions],
                              "pi": [round(x / tot, 4) for x in vis],
                              "q": round(root.w / root.n, 4) if root.n else 0.5}   # root search value, p's view
            if self.full_iters:
                row["full"] = full
            if self.record == "cards":   # also the card-level encoding (lorcana/encode.py) of both sides
                from . import encode as E
                d, sp = E.encode(g, p)
                do, spo = E.encode(g, 1 - p)
                row.update(vd=[round(x, 4) for x in d], vs=list(sp), vdo=[round(x, 4) for x in do], vso=list(spo))
            self.data.append(row)
        if self.temp_turns and g.turn <= self.temp_turns:
            vis = [root.kids[a].n if a in root.kids else 0 for a in actions]
            best = self.rng.choices(actions, vis)[0]
        self.pending = choice_stats.get(best, {})
        return best

    def _noisy_root(self, g, p, root, acts):
        try:
            pri = self.pnet.probs(g, p, acts)
        except Exception:
            pri = [1.0 / len(acts)] * len(acts)
        noise = [self.rng.gammavariate(self.dirichlet, 1.0) for _ in acts]
        t = sum(noise) or 1.0
        e = self.noise_frac
        root.prior = {a: (1 - e) * x + e * y / t for a, x, y in zip(acts, pri, noise)}

    def _root_filter(self, g, p, actions):
        from .sanity import wasted_challenge, zero_quest
        return [a for a in actions if not (not self.zero_quest and zero_quest(g, a))
                and not (self.skip_waste and wasted_challenge(g, p, a))] or actions

    def _tree_actions(self, h):
        acts = h.legal_actions()
        if not self.zero_quest and len(acts) > 1:
            from .sanity import zero_quest
            acts = [a for a in acts if not zero_quest(h, a)] or acts
        return acts

    def _iterate(self, g, p, root, allowed, choice_stats):
        rng = random.Random(self.rng.random())
        h = g.clone()
        rehide(h, p, rng)
        pol = PlayoutPolicy(rng, self.pw, self.smart, {p: self.my_w} if self.my_w else None, self.sane,
                            self.ink_cap, self.quest_lore, self.kill_boost)
        h.policies = [pol, pol]
        node, path, depth = root, [root], 0
        first, rec = None, []
        ended_turn = False
        r = None
        try:
            # ---- selection / expansion: our own actions this turn
            while True:
                acts = allowed if node is root else self._tree_actions(h)
                if depth >= self.max_depth:
                    break
                for a in acts:
                    ch = node.kids.get(a)
                    if ch is not None:
                        ch.avail += 1
                untried = [a for a in acts if a not in node.kids]
                if self.pnet is not None:
                    if node.prior is None or any(a not in node.prior for a in acts):
                        try:
                            node.prior = dict(zip(acts, self.pnet.probs(h, p, acts)))
                        except Exception:
                            node.prior = {a: 1.0 / len(acts) for a in acts}
                    pri = node.prior
                    sq = math.sqrt(max(node.n, 1))
                    q0 = (node.w / node.n - self.fpu) if node.n else 0.5
                    def puct(a):
                        ch = node.kids.get(a)
                        if ch is None:
                            return q0 + self.cpuct * pri.get(a, 0.0) * sq
                        return ch.w / ch.n + self.cpuct * pri.get(a, 0.0) * sq / (1 + ch.n)
                    a = max(acts, key=puct)
                    ch = node.kids.get(a)
                    expanded = ch is None
                    if expanded:
                        ch = node.kids[a] = Node()
                        ch.avail = 1
                        self.stats["nodes"] += 1
                elif untried:
                    a = rng.choice(untried)
                    ch = node.kids[a] = Node()
                    ch.avail = 1
                    self.stats["nodes"] += 1
                    expanded = True
                else:
                    def ucb(a):
                        ch = node.kids[a]
                        return ch.w / ch.n + self.c * math.sqrt(math.log(max(ch.avail, 1)) / ch.n)
                    a = max(acts, key=ucb)
                    ch = node.kids[a]
                    expanded = False
                path.append(ch)
                depth += 1
                if first is None:
                    first = a
                    pol.record = rec
                if a[0] == "end":
                    pol.record = None
                    h.end_turn()
                    ended_turn = True
                    break
                h.do(a)
                pol.record = None
                node = ch
                if expanded:
                    break
            self.stats["depth"] = max(self.stats["depth"], depth)
            # ---- rest of our turn by the playout policy
            if not ended_turn:
                while True:
                    nxt = pol.choose_action(h, p, h.legal_actions())
                    if nxt[0] == "end":
                        break
                    h.do(nxt)
                h.end_turn()
        except GameOver:
            r = score(h, p, self.board, self._deny)
        finally:
            pol.record = None
        if r is None:
            if self.horizon:
                r = playout(h, p, pol, self.horizon, self.board, self._deny, self.value)
            else:
                r = score(h, p, self.board, self._deny, self.value)
        for nd in path:
            nd.n += 1
            nd.w += r
        if first is not None:
            cs = choice_stats.setdefault(first, {})
            for kind, n, x in rec:
                s = cs.setdefault((kind, n), {}).setdefault(x, [0.0, 0])
                s[0] += r
                s[1] += 1
