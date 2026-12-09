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
  quest for, minus theirs). Both numbers come straight from the rules engine.
- Smarter budget use: the k-th playout of every move shares one seed (same re-dealt cards, same
  playout dice), so moves are compared on the same luck. Every 8 playouts, a move that is clearly worse
  than the leader, or no more than `eps` better at z standard errors, is dropped, and the search stops
  when one move is left. Choosing only which card to ink gets `ink_frac` of the budget. UCB1 spreads the playout budget over root actions,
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
weights (playout weights per action type), smart (challenge arithmetic in playouts, True; "dmg" uses the
damage the rules engine deals, so Dale - Ready for His Shot counts),
prune (drop settled moves early, True), prune_min (shared playouts before a move can be dropped, 12),
z (2.0), eps (0.03), ink_frac (0.4). prune=False, ink_frac=1.0 is the first version.
value (True): True or a weights path to blend the value network (lorcana/valuenet.py) into the score of
unfinished playouts, vmix (0.5) its share; None = the original lore formula only.

Tuning (60-game screens vs Optimus, every deck pairing): full random playouts 8%; horizon 4 22%;
+ quest-heavy playouts and board lore 32%; 250 playouts instead of 100 37%.
"""
import math
import random

from .abilities import challenge_damage
from .engine import GameOver

PLAYOUT_W = {"ink": 30.0, "play": 8.0, "shift": 8.0, "sing": 6.0, "quest": 15.0, "challenge": 3.0,
             "move": 1.5, "boost": 2.0, "end": 0.5}
OTHER_W = 2.0   # activated abilities and anything else

# Rules-level defaults for choices inside effects (no card text: only which side an effect is aimed at, from
# the engine's choice kinds). "may" effects are taken; effects that help go to your own characters, effects
# that hurt go to opposing ones. Search can still overrule a default, but only on clear evidence.
FRIENDLY = {"support", "heal", "buff", "pump_alien"}
HOSTILE = {"damage", "debuff", "debuff_strength", "banish", "bounce"}
NO_DEFAULT = {"may_pay", "may_discard_for", "bodyguard_exert", "enter_exerted"}   # real trade-offs: search decides
SANE_P = 0.75     # playouts follow the default this often (they still explore the rest)
SANE_MIN = 6      # playouts an option needs before search can overrule the default
SANE_MARGIN = 0.03
SHRINK = 2.0      # pseudo-playouts at 50% added to each option's record when search picks with no default


DISCARD_KINDS = {"discard_own"}   # "choose and discard a card" from your own hand (Tod, Strike a Good Match, Lyle, ...)


def always_yes(kind, info):
    """'You may' effects with no downside, taken without search: putting a banished card into your inkwell
    (Ichabod Crane - Scared Out of His Mind's CHILLING TALE; g01 round 2, Megatron declined it)."""
    if kind != "may_effect" or not info:
        return False
    eff = info.get("effects") or ()
    return bool(eff) and all(e and e[0] == "ink_self" for e in eff)


def default_options(g, p, kind, opts, discard=False, info=None):
    """The options a rules-only player would pick by default (a list; empty = no preference).
    discard ("cheap" | "notmax" | False): a default for choosing a card to discard from your own hand. In the
    2026-12-08 100-game sim Megatron discarded 7+ cost cards 24 of 88 times (Optimus 2 of 70), but both
    defaults tested worse than leaving it to search (46.0% / 46.5%, 200 paired games), so it is off."""
    if not opts:
        return []
    if discard and kind in DISCARD_KINDS:
        try:
            cs = [x for x in opts if x is not None]
            if discard == "cheap":
                low = min(g.cr(x).d.cost for x in cs)
                return [x for x in cs if g.cr(x).d.cost == low]
            # "notmax": anything but the most expensive card(s)
            top = max(g.cr(x).d.cost for x in cs)
            return [x for x in cs if g.cr(x).d.cost < top]
        except Exception:
            return []
    if all(x is None or x is True or x is False for x in opts):
        return [True] if True in opts and kind not in NO_DEFAULT else []
    if kind == "shuffle_away":
        # Chernabog - Unnatural Force: the opponent then plays a character from their discard for free, so only
        # shuffle away something that costs more than the best character they can get back (2026-12-09 sim:
        # Megatron shuffled a 1-cost Mickey and handed back a Lilo - Bundled Up banished that turn)
        try:
            cs = [x for x in opts if x is not None]
            if not cs:
                return []
            val = lambda x: g.cr(x).d.cost + len(g.cr(x).under)
            top = max(val(x) for x in cs)
            back = max((g.cr(u).d.cost for u in g.players[g.cr(cs[0]).owner].discard
                        if g.cr(u).d.type == "character"), default=-1)
            if top > back:
                return [x for x in cs if val(x) == top]
            return [None] if None in opts else []
        except Exception:
            return []
    if kind == "cauldron":
        # Taran - Magically Armed: from the opponent's discard, their costliest characters first
        try:
            theirs = [x for x in opts if x is not None and g.cr(x).owner != p]
            chars = [x for x in theirs if g.cr(x).d.type == "character"] or theirs
            if not chars:
                return [None] if None in opts else []
            top = max(g.cr(x).d.cost for x in chars)
            return [x for x in chars if g.cr(x).d.cost == top]
        except Exception:
            return []
    if kind in FRIENDLY or kind in HOSTILE:
        side = p if kind in FRIENDLY else 1 - p
        try:
            pref = [x for x in opts if x is not None and g.cr(x).owner == side]
        except Exception:
            return []
        if pref and kind == "heal":
            # heal a damaged character (g02 T13: Pluto healed itself at 0 damage, the hurt Woody died)
            try:
                hurt = [x for x in pref if g.cr(x).damage > 0]
            except Exception:
                hurt = []
            if hurt:
                top = max(g.cr(x).damage for x in hurt)
                return [x for x in hurt if g.cr(x).damage == top]
            return [None] if None in opts else pref
        if pref and kind == "damage" and (info or {}).get("amount"):
            # damage that banishes beats damage that doesn't; among kills, the costliest
            try:
                from .abilities import willpower, resist
                n = info["amount"]
                kills = [x for x in pref if g.cr(x).d.type == "character"
                         and g.cr(x).damage + max(0, n - resist(g, x)) >= willpower(g, x)]
                if kills:
                    top = max(g.cr(x).d.cost for x in kills)
                    return [x for x in kills if g.cr(x).d.cost == top]
            except Exception:
                pass
        if pref:
            return pref
        if None in opts:
            return [None]
    return []


def _key(x):
    try:
        hash(x)
        return x
    except TypeError:
        return repr(x)


def rehide(g, p, rng, peek=False, prior=None, read=True):
    """Re-deal the information player p cannot see: the opponent's hand (cards p has seen go back to the
    same hand) and both decks' order. Unless peek, the opponent's unseen cards are first rewritten as a draw
    from the decklist p infers from what it has seen (lorcana/opponent.py, the rules engine's public zones
    only), so Megatron no longer knows the opponent's real 60 cards."""
    o = 1 - p
    op = g.players[o]
    if not peek:
        from .decks import DECKS
        from .opponent import infer_hidden
        infer_hidden(g, p, rng, DECKS, prior)
    known = [u for u in op.hand if u in op.known_hand]
    pool = [u for u in op.hand if u not in op.known_hand] + op.deck
    k = len(op.hand) - len(known)
    if read:
        # Bayesian hand read from public signals (unspent ink, skipped ink, mulligan count): opponent.py, rules-only
        from .opponent import weighted_hand
        hand, deck = weighted_hand(g, o, pool, k, rng)
        op.hand, op.deck = known + hand, deck
    else:
        rng.shuffle(pool)
        op.hand, op.deck = known + pool[:k], pool[k:]
    for u in op.hand:
        g.c(u).zone = "hand"
    for u in op.deck:
        g.c(u).zone = "deck"
    rng.shuffle(g.players[p].deck)


class PlayoutPolicy:
    """Fast random policy used inside playouts. Optionally records the choices made while recording is on."""

    def __init__(self, rng, weights=None, smart=True, seat_w=None, sane=True, ink_cap=None, quest_lore=False, kill_boost=1.0,
                 discard=False):
        self.rng = rng
        self.sane = sane
        self.discard = discard
        self.kill_boost = kill_boost    # extra weight on challenges that banish the defender and survive
        self.ink_cap = ink_cap          # inkwell size after which playouts ink only now and then
        self.quest_lore = quest_lore    # quest weight scales with the lore the quest gains (0-lore quests rare)
        self.smart = smart
        self.w = weights or PLAYOUT_W
        self.seat_w = seat_w or {}   # {player: weights} overrides for one seat (e.g. the searcher's deny style)
        self.record = None        # list of (kind, ordinal, option key) while a root action resolves
        self._ord = {}

    def mulligan(self, g, p, hand):
        return []

    def choose_action(self, g, p, actions):
        w = self.seat_w.get(p, self.w)
        if not g.players[p].inked:
            inks = [a for a in actions if a[0] == "ink"]
            pr = 0.85 if self.ink_cap is None or len(g.players[p].inkwell) < self.ink_cap else 0.25
            if inks and self.rng.random() < pr:
                return self.rng.choice(inks)
        ws = [w.get(a[0], OTHER_W) for a in actions]
        if self.quest_lore:
            for i, a in enumerate(actions):
                if a[0] == "quest":
                    try:
                        ws[i] *= max(0.05, float(g.lore_value(a[1])))
                    except Exception:
                        pass
        if self.smart:
            cache = {}
            for i, a in enumerate(actions):
                if a[0] == "challenge":
                    f = challenge_factor(g, a[1], a[2], cache, self.smart == "dmg")
                    ws[i] *= f * self.kill_boost if f >= 5.0 else f
        return self.rng.choices(actions, ws)[0]

    def choose(self, g, p, kind, options, info):
        if True in options and always_yes(kind, info):
            return True
        opts = list(options)
        if info.get("may") and None not in opts:
            opts.append(None)
        if not opts:
            return None
        pref = default_options(g, p, kind, opts, self.discard, info) if self.sane else []
        x = self.rng.choice(pref if pref and self.rng.random() < SANE_P else opts)
        if self.record is not None:
            n = self._ord.get(kind, 0)
            self._ord[kind] = n + 1
            self.record.append((kind, n, _key(x)))
        return x


def _stats(g, u, attacking, cache, dmg=False):
    """(damage it deals, resist, willpower left) of u, memoised for one decision (the game doesn't change).
    dmg=True: the damage the rules engine deals in a challenge (abilities.challenge_damage, e.g. Dale - Ready
    for His Shot makes characters deal their willpower); False: plain strength (first version)."""
    key = (u, attacking)
    st = cache.get(key) if cache is not None else None
    if st is None:
        if dmg:
            hit = challenge_damage(g, u, challenging=True) if attacking else challenge_damage(g, u)
        else:
            hit = g.strength(u, challenging=True) if attacking else g.strength(u)
        st = (hit, g.resist(u),
              g.willpower(u) - g.cr(u).damage)
        if cache is not None:
            cache[key] = st
    return st


def challenge_factor(g, att, dfn, cache=None, dmg=False):
    """Rules arithmetic only: does the attacker banish the defender, and does it survive?
    cache: a dict shared by the challenges of one decision, so each character's numbers are read once."""
    try:
        a_str, a_res, a_left = _stats(g, att, True, cache, dmg)
        d_str, d_res, d_left = _stats(g, dfn, False, cache, dmg)
        hit = max(0, a_str - d_res)
        back = max(0, d_str - a_res)
        kills = hit >= d_left
        dies = back >= a_left
    except Exception:
        return 1.0
    if kills and not dies:
        return 5.0
    if kills:
        return 1.5
    return 0.15 if dies else 0.4


HAND = {"w": 0.0, "cap": 3}   # set per search by MCTSPolicy (cards in hand, capped, count toward the score)
# tempo early, cards late (MTG strategy, lorcana/strategy.py): ink counts up to `cap`, and cards in hand count
# `early` times as much while the inkwell is below `cap`; w=0 = off. Set per search by MCTSPolicy.
INK = {"w": 0.0, "cap": 5, "early": 1.0}
# soft combo value (lorcana/combo_value.py) in lore units: chance to assemble a combo x the board it answers
COMBO = {"w": 0.0}


def _lore_val(h, u):
    try:
        return 1.0 + h.lore_value(u)
    except Exception:
        return 1.0


def playout(h, p, pol, horizon=None, board=0.0, deny=1.0, value=None):
    """Play h to the end (or `horizon` more turns) with pol for both players. Returns p's result in [0, 1].
    value: (net, mix) to blend the value network's win chance into the score of an unfinished game."""
    h.policies = [pol, pol]
    start = h.turn
    try:
        while not h.ended:
            if horizon is not None and h.turn - start >= horizon:
                break
            h.take_turn()
    except GameOver:
        pass
    return score(h, p, board, deny, value)


def score(h, p, board=0.0, deny=1.0, value=None):
    """deny: weight of the opponent's lore (and board lore) against p's own; above 1 = keep their lore low.
    value: (net, mix): mix of the value network's win chance (lorcana/valuenet.py) blended with the lore formula
    (AlphaGo mixed its value network and its playout results half and half)."""
    if h.ended:
        return 0.5 if h.winner is None else (1.0 if h.winner == p else 0.0)
    lead = h.players[p].lore - deny * h.players[1 - p].lore
    if board:
        lead += board * (board_lore(h, p) - deny * board_lore(h, 1 - p))
    if HAND["w"]:
        c = HAND["cap"]
        if INK["w"]:
            ic, e = INK["cap"], INK["early"]
            hm = [HAND["w"] * (e if len(h.players[q].inkwell) < ic else 1.0) for q in (p, 1 - p)]
            lead += hm[0] * min(len(h.players[p].hand), c) - hm[1] * min(len(h.players[1 - p].hand), c)
        else:
            lead += HAND["w"] * (min(len(h.players[p].hand), c) - min(len(h.players[1 - p].hand), c))
    if INK["w"]:
        ic = INK["cap"]
        lead += INK["w"] * (min(len(h.players[p].inkwell), ic) - min(len(h.players[1 - p].inkwell), ic))
    if COMBO["w"]:
        from .combo_value import potential
        lead += COMBO["w"] * potential(h, p, _lore_val)
    s = 0.5 + 0.5 * math.tanh(lead / 6.0)
    if value is not None:
        net, mix = value
        s = (1.0 - mix) * s + mix * net(h, p)
    return s


def board_lore(h, q):
    """Lore q's characters in play can quest for next turn (from the rules' lore values)."""
    n = 0
    for u in h.chars(q):
        try:
            n += h.lore_value(u)
        except Exception:
            pass
    return n


DEV_KINDS = ("play", "shift", "sing", "ink", "move", "boost")


def exposed_quest(g, p, a):
    """Would questing with a[1] let an opposing character banish it next turn and survive (a free kill), with
    the lore not bringing p within one turn of 20? Rules arithmetic only (strength, willpower, damage, Resist,
    Evasive), no card text."""
    u = a[1]
    try:
        o = g.opp(p)
        if g.players[p].lore + g.lore_value(u) + board_lore(g, p) >= 20:
            return False
        rem = g.willpower(u) - g.cr(u).damage
        my_str = g.strength(u)
        ev = g.has_evasive(u)
        for t in g.chars(o):
            if ev and not (g.has_evasive(t) or g.has_alert(t)):
                continue
            if challenge_damage(g, t, challenging=True) - g.resist(u) >= rem and my_str < g.willpower(t) - g.cr(t).damage:
                return True
    except Exception:
        return False
    return False


_HUMAN_NETS = {}


class MCTSPolicy:
    name = "mcts"

    def __init__(self, seed=None, w=None, iters=250, c=0.7, horizon=4, mull_iters=24, weights=None,
                 smart=True, board=1.0, prune=True, prune_min=12, z=2.0, eps=0.03, ink_frac=0.4, mull="duels-hand",
                 deny=1.0, my_weights=None, root_bonus=None, choices="sane", ink_cap=6, quest_lore=True, hand_w=0.7,
                 hand_cap=3, zero_quest=False, skip_waste=True, role=True, role_k=0.6, stage=True, ink_w=0.5,
                 hand_early=0.6, outs=True, mtg=None, kill_boost=3.0, value=True, vmix=0.5, peek=False, read=True, hard=True, end_guard=True, play_guard=True,
                 dev_stop=False, quest_risk=0.0, futile=False, end_guard_ink=4,
                 root="ucb", prior=None, gumbel_m=16, prior_file=None, combo_w=1.0, order=True,
                 human_prior=4.0, human_policy="data/human_policy3_nogain.json", human_cap=2.0, mull_temp=1.0, play_first=True,
                 quest_home=4.0, quest_home_cap=2.0, human_ink=True, free_quest=True, **_ignored):
        # play like people (2026-12-09, lorcana/humanlike.py, tools/human_gap.py): human_ink inks first each turn
        # until the inkwell reaches the deck's curve top (ink_target), and end_guard forces the ink up to it;
        # free_quest quests a ready character no opposing character could punish rather than end the turn
        self.human_ink, self.free_quest = human_ink, free_quest
        # 2026-12-08 logic review fixes (results/mvo-logic/REPORT.md), each measured before becoming a default:
        #   end_guard   never end the turn while a card can still be inked and the inkwell is below end_guard_ink (4)
        #   dev_stop    root plays/inks/shifts/songs are also scored as "do it, then end the turn" (the better of the
        #               two counts), so "develop, then hold back" is a line the search can see
        #   quest_risk  subtracted from a root quest whose character an opposing character can banish for free next
        #               turn (rules arithmetic only), unless the lore puts us within one turn of 20
        #   futile      also drop challenges where the attacker dies, the defender survives, and our other ready
        #               characters can't finish the defender this turn
        #   play_guard  never end the turn while a character or item card can still be played (characters enter
        #               ready, so they can't be challenged on the opponent's next turn). On by default since
        #               2026-12-09: Megatron passed with a castable card 55 times in 40 Amethyst/Steel vs
        #               Amethyst/Ruby games (Hayden: "that should almost never happen")
        self.play_guard = play_guard
        self.order = order   # sanity.challenge_first: challenge before a sweeper it sets up (2026-12-09); order=False = old
        # end_guard_ink (2026-12-09 audit): end_guard only forces inking below this many cards in the inkwell
        # (was ink_cap, 6). From there skipping the ink is a move the search can pick, as players do to keep cards
        self.end_guard_ink = end_guard_ink
        self.end_guard, self.dev_stop, self.quest_risk, self.futile = end_guard, dev_stop, quest_risk, futile
        self.hard = hard   # hard rules: lethal and lethal defense override the search (lorcana/hardrules.py, 2026-12-08)
        self.kill_boost = kill_boost   # playouts take clean kills this many times more often (punish exposure; 3.0 vs 1.0: 53.8% +/- 5.1, 240)
        # MTG-strategy ideas (doc "MTG strategy ideas for the Lorcana AIs"), on by default; mtg=False turns all three off:
        #   role   Who's the beatdown: deny = 1 + role_k * (matchup inevitability edge, lorcana/strategy.py), so
        #          with inevitability it weighs the opponent's lore more (control), as the beatdown less (race).
        #          Uses the opponent's seen cards matched to the known meta lists, as a real player would.
        #   stage  tempo early, cards late: ink up to 5 counts (ink_w each) and cards in hand count hand_early
        #          as much while ink is below 5
        #   outs   when every move loses in nearly every playout, pick the one whose playouts survive longest
        # all on by default (Hayden 2026-12-08, before measurement); mtg=False = Megatron without them
        if mtg is not None:
            role = stage = outs = mtg
        self.role, self.role_k, self.stage, self.ink_w, self.hand_early, self.outs = role, role_k, stage, ink_w, hand_early, outs
        self.deck_prior = None
        self.read = read   # Bayesian hand read when re-dealing the opponent's hand (lorcana/opponent.py hand_weight)
        self.peek = peek   # True = the old Megatron, which re-dealt hidden cards from the opponent's real decklist
        # root: "ucb" (UCB1 with pruning, the default) or "halving" (sequential halving, as in Gumbel AlphaZero:
        # rounds of equal playouts on shared seeds, the worse half dropped each round). prior: optional
        # function (g, p, actions) -> logits; with it, "halving" first keeps gumbel_m moves sampled by
        # prior + Gumbel noise (phase 3 plugs the policy net in here; without it every move is kept)
        self.root, self.prior, self.gumbel_m = root, prior, gumbel_m
        if prior_file:
            # opt-in only: a policy net trained on Optimus's games (lorcana/nets.py) makes Megatron less independent
            from .nets import load as load_net
            import os as _os
            path = prior_file if _os.path.exists(prior_file) else _os.path.join(_os.path.dirname(__file__), prior_file)
            net = load_net(path)
            self.prior = lambda g, p, acts: list(net.scores(g, p, acts, [0.0] * len(acts)))
        # play like real players (2026-12-09, off by default): each root move's playout results get
        # human_prior * eps * (log P_human(move) - log P_human(players' favourite)), at most human_cap * eps below
        # it, so moves the search finds within eps of each other go the way players usually go (as Optimus's
        # human_prior). The rules-only net (no greedy gain) is used: Megatron has no one-step evaluation.
        # Ink moves are not scored by the net and get no nudge.
        self.human_prior, self.human_policy, self.human_cap = human_prior, human_policy, human_cap
        self.mull_temp = mull_temp
        # play_first (2026-12-09, opt-in): when the search picks a challenge and a card play scores within eps of it
        # and the two orders leave the same position, play the card first, as people do (sanity.play_before_challenge)
        self.play_first = play_first
        # quest_home (2026-12-09, opt-in): quest moves get quest_home x eps x (log P(people quest with it) - log
        # P(people's usual choice)), at most quest_home_cap x eps (lorcana/quest_home.py), so near-ties keep a
        # character home when people would
        self.quest_home, self.quest_home_cap = quest_home, quest_home_cap
        self._hand0 = (None, -1, 0)   # (player, turn, cards in hand at our first decision of the turn)
        self.skip_waste = skip_waste   # drop challenges that lose the attacker for nothing (lorcana/sanity.py)
        # card economy and lore-aware fixes (2026-12-08, default; old Megatron = ink_cap=None, quest_lore=False,
        # hand_w=0, zero_quest=True; new vs old 54.5% +/- 3.6 over 400 paired games): ink_cap (playouts ink rarely past this inkwell size),
        # quest_lore (playout quest weight x lore gained), hand_w/hand_cap (cards in hand count in the score),
        # zero_quest=False drops quest actions worth 0 lore at the root (e.g. into Don Karnage)
        self.ink_cap, self.quest_lore, self.hand_w, self.hand_cap, self.zero_quest = ink_cap, quest_lore, hand_w, hand_cap, zero_quest
        self.combo_w = combo_w   # soft combo value in the playout score (lorcana/combo_value.py), lore units
        # "deny lore" style: deny > 1 weighs the opponent's lore more than its own; my_weights changes only
        # its own seat's playout weights (e.g. challenge more, quest less); root_bonus adds a fixed bonus to
        # the search value of a root action type (e.g. {"challenge": 0.03}) so close calls go that way
        self.deny = deny
        # value network (lorcana/valuenet.py): value=True (default, lorcana/value_net.json) or a weights path;
        # vmix is its share of the score at the end of a playout. value=None/False = the lore formula only (the
        # original Megatron), also used when numpy isn't installed
        self.value = None
        if value:
            try:
                from . import valuenet, cardnet
                if value is not True and cardnet.is_cardnet(value):   # the shared card-level net (lorcana/cardnet.py)
                    self.value = (cardnet.get(value), vmix)
                else:
                    self.value = (valuenet.get(None if value is True else value), vmix)
            except ImportError:
                self.value = None
        # "raw": the first version (coin-flip effect choices, see default_options)
        self.sane = choices in ("sane", "nodiscard", "cheap", "notmax")
        # opt-in discard defaults (off): "cheap" discards the cheapest card, "notmax" anything but the most
        # expensive. Both lost to plain search, 46.0% and 46.5% over 200 paired games (results/sim100-fixes/):
        # Circle of Life wants Prince Phillip in the discard, and cheap cantrips feed Olaf.
        self.discard = {"cheap": "cheap", "notmax": "notmax"}.get(choices, False)
        self.my_w = dict(PLAYOUT_W, **my_weights) if my_weights else None
        self.root_bonus = root_bonus or {}
        self.mull = mull   # "duels-hand" (default) | "duels" (real players' keeps, per card) | "playouts" | "duels+playouts" (adds that hand as a candidate)
        self.prune, self.prune_min, self.z, self.eps, self.ink_frac = prune, prune_min, z, eps, ink_frac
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
        if self._hand0[:2] != (p, g.turn):
            self._hand0 = (p, g.turn, len(g.players[p].hand))
        a = self._choose_root(g, p, actions)
        if a[0] == "end" and self.free_quest and len(actions) > 1:
            from .humanlike import instead_of_end
            q = instead_of_end(g, p, actions)
            if q is not None:
                self.pending, self._ord = None, {}
                return q
        if self.order and len(actions) > 1:
            # an action that banishes more after a challenge (To Wither a Flower): make the challenge first,
            # the action stays available (lorcana/sanity.challenge_first)
            from .sanity import challenge_first
            c = challenge_first(g, p, a, actions)
            if c is not None:
                self.pending, self._ord = None, {}
                return c
        return a

    def _choose_root(self, g, p, actions):
        self.pending, self._ord = None, {}
        if len(actions) > 1 and (not self.zero_quest or self.skip_waste):
            from .sanity import prune, zero_quest, wasted_challenge
            actions = [a for a in actions if not (not self.zero_quest and zero_quest(g, a))
                       and not (self.skip_waste and wasted_challenge(g, p, a))] or actions
        if len(actions) > 1:
            # play a castable card before a challenge that makes you discard (Peter Pan's CLEVER TRICK)
            from .sanity import discard_first, back_and_forth
            actions = [a for a in actions if not discard_first(g, p, a, actions)
                       and not back_and_forth(g, a)] or actions
        if len(actions) > 1 and self.futile:
            from .sanity import futile_challenge
            actions = [a for a in actions if not futile_challenge(g, p, a)] or actions
        if len(actions) > 1 and self.human_ink:
            from .humanlike import ink_first
            actions = ink_first(g, p, actions)
        if len(actions) > 1 and self.end_guard and any(a[0] == "ink" for a in actions):
            cap = self.end_guard_ink
            if self.human_ink:
                from .humanlike import ink_target
                cap = max(cap, ink_target(g, p))
            if len(g.players[p].inkwell) < min(self.ink_cap or 99, cap):
                actions = [a for a in actions if a[0] != "end"]
        if len(actions) > 1 and self.play_guard and any(
                a[0] in ("play", "shift") and g.cr(a[1]).d.type in ("character", "item") for a in actions):
            actions = [a for a in actions if a[0] != "end"]
        if len(actions) == 1:
            return actions[0]
        if self.hard:
            # hard rules (lorcana/hardrules.py): take on-board lethal; stop the opponent's lethal with challenges
            from .hardrules import hard_rule
            a = hard_rule(g, p, actions)
            if a is not None:
                return a
        HAND["w"], HAND["cap"] = self.hand_w, self.hand_cap
        COMBO["w"] = self.combo_w
        INK["w"], INK["early"] = (self.ink_w, self.hand_early) if self.stage else (0.0, 1.0)
        deny = self.deny
        if self.role:
            from .strategy import role_edge
            deny = max(0.6, min(1.6, self.deny * (1.0 + self.role_k * role_edge(g, p, self.deck_prior))))
        self._deny = deny
        surv = [0.0] * len(actions)
        self.stats["decisions"] += 1
        n_a = len(actions)
        tot = [0.0] * n_a
        cnt = [0] * n_a
        choice_stats = [dict() for _ in range(n_a)]
        budget = self.iters
        if self.ink_frac < 1.0 and all(a[0] in ("ink", "end") for a in actions):
            budget = int(budget * self.ink_frac)   # only choosing which card to ink (or none)
        budget = max(budget, 2 * n_a)
        active = list(range(n_a))
        res = [[] for _ in range(n_a)]
        # common random numbers: the k-th playout of every move uses the same seed (same re-dealt hidden
        # cards, same playout dice), so moves are compared on the same luck and differences show sooner
        seeds = []
        used = 0
        qrisk = {}
        hb = self._human_bias(g, p, actions)
        if self.quest_home:
            from .quest_home import quest_p_sim, nudge
            for i, a in enumerate(actions):
                if a[0] == "quest":
                    try:
                        hb[i] += nudge(quest_p_sim(g, p, a[1]), self.quest_home, self.eps, self.quest_home_cap)
                    except Exception:
                        pass
        if self.root == "halving":
            return self._halving(g, p, actions, budget, tot, cnt, choice_stats, seeds, hb)
        while used < budget:
            if used < n_a:
                i = used
            else:
                logn = math.log(used)
                i = max(active, key=lambda j: tot[j] / cnt[j] + self.c * math.sqrt(logn / cnt[j]))
            k = cnt[i]
            while len(seeds) <= k:
                seeds.append(self.rng.random())
            r, rec = self._simulate(g, p, actions[i], seeds[k])
            surv[i] += self._len
            if self.dev_stop and actions[i][0] in DEV_KINDS:
                r2, rec2 = self._simulate(g, p, actions[i], seeds[k], stop=True)
                if self.dev_stop == "only" or r2 > r:
                    r, rec = r2, rec2
            if self.quest_risk and actions[i][0] == "quest" and qrisk.setdefault(i, exposed_quest(g, p, actions[i])):
                r -= self.quest_risk
            r += self.root_bonus.get(actions[i][0], 0.0) + hb[i]
            used += 1
            tot[i] += r
            cnt[i] += 1
            res[i].append(r)
            cs = choice_stats[i]
            for kind, n, x in rec:
                s = cs.setdefault((kind, n), {}).setdefault(x, [0.0, 0])
                s[0] += r
                s[1] += 1
            # pruning (every 8 playouts): drop a move once, on their shared seeds, it is at most `eps`
            # better than the leader at z standard errors (clearly worse, or as good as makes no
            # difference, as with questing two identical characters in either order); stop when one move is left, or when no other move could
            # catch the leader's playout count with the budget that remains
            if self.prune and used >= n_a and used % 8 == 0:
                lead = max(active, key=lambda j: tot[j] / cnt[j])
                keep = [lead]
                for j in active:
                    if j == lead:
                        continue
                    m = min(cnt[j], cnt[lead])
                    d = [res[lead][t] - res[j][t] for t in range(m)]
                    md = sum(d) / m
                    var = max(sum(x * x for x in d) / m - md * md, 1e-4)
                    if m < self.prune_min or md - self.z * math.sqrt(var / m) <= -self.eps:
                        keep.append(j)
                active = keep
                if len(active) == 1:
                    break
                top = sorted((cnt[j] for j in active), reverse=True)
                if top[0] - top[1] > budget - used:
                    break
        self.stats["playouts"] += used
        best = max(active, key=lambda j: (cnt[j], tot[j]))
        if self.play_first and actions[best][0] == "challenge":
            from .sanity import play_before_challenge
            mean = lambda j: tot[j] / cnt[j] if cnt[j] else -1e9
            m0 = mean(best)
            idx = {a: j for j, a in enumerate(actions)}
            b = play_before_challenge(g, p, actions[best], actions, lambda a: mean(idx[a]) >= m0 - self.eps)
            if b is not None:
                best = idx[b]
        if self.outs and max(tot[j] / cnt[j] for j in range(n_a)) < 0.03:
            # play to your outs: every move loses almost always; the one whose playouts last longest gives
            # the most draws to find a way back
            # within half a turn of the longest survival, prefer doing something over ending the turn (a
            # lost position scores every move ~0, so "end" used to win on noise, e.g. Demona left in hand)
            sv = [surv[j] / cnt[j] for j in range(n_a)]
            near = [j for j in range(n_a) if sv[j] >= max(sv) - 0.5]
            best = max(near, key=lambda j: (actions[j][0] != "end", sv[j], tot[j] / cnt[j]))
        self.pending = choice_stats[best]
        return actions[best]

    def _human_bias(self, g, p, actions):
        """Per root move: the human-play nudge added to every playout result (0 for all when off)."""
        n = len(actions)
        if not self.human_prior or n < 2:
            return [0.0] * n
        idx = [i for i, a in enumerate(actions) if a[0] != "ink"]
        inks = [i for i, a in enumerate(actions) if a[0] == "ink"]
        if len(idx) < 2 and not inks:
            return [0.0] * n
        net = self._human_net() if len(idx) >= 2 else None
        if net is None and not inks:
            return [0.0] * n
        out = [0.0] * n
        cap = -self.human_cap * self.eps
        ink_end = None
        if inks:
            # ink or not this turn, the way people decide it (lorcana/ink_when.py): ink moves get the nudge of
            # log P(ink), ending the turn without inking that of log P(no ink). Without this, ink moves had no nudge
            # while every other move had a negative one, so the prior pushed Megatron to ink more than people
            from .ink_when import p_ink
            hand0 = self._hand0[2] if self._hand0[:2] == (p, g.turn) else len(g.players[p].hand)
            pi = min(0.99, max(0.01, p_ink(len(g.players[p].inkwell), hand0)))
            top_i = math.log(max(pi, 1 - pi))
            for i in inks:
                out[i] = max(self.human_prior * self.eps * (math.log(pi) - top_i), cap)
            ink_end = max(self.human_prior * self.eps * (math.log(1 - pi) - top_i), cap)
        if net is None:
            for i in idx:
                if actions[i][0] == "end" and ink_end is not None:
                    out[i] = ink_end
            return out
        # the net's move features are relative to every legal non-ink move (as in training): score them all
        acts = [actions[i] for i in idx]
        full = [a for a in g.legal_actions() if a[0] != "ink"] if g.active == p else []
        if not full or any(a not in full for a in acts):
            full = acts
        z = net.scores(g, p, full, None)
        z = [float(z[full.index(a)]) for a in acts]
        m = max(z)
        lse = m + math.log(sum(math.exp(x - m) for x in z))
        lp = [x - lse for x in z]
        top = max(lp)
        for i, x in zip(idx, lp):
            out[i] = max(self.human_prior * self.eps * (float(x) - top), cap)
            if actions[i][0] == "end" and ink_end is not None:
                out[i] = ink_end   # ending now = not inking this turn
        return out

    def _human_net(self):
        """The rules-only human move net (lorcana/humannet.py, no greedy-gain inputs: Megatron shares no
        evaluation code with Optimus), loaded once per file. None if the file is missing."""
        import os as _os
        path = self.human_policy
        for cand in (path, _os.path.join(_os.path.dirname(__file__), path),
                     _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), path)):
            if _os.path.exists(cand):
                if cand not in _HUMAN_NETS:
                    from .humannet import load_human
                    _HUMAN_NETS[cand] = load_human(cand)
                return _HUMAN_NETS[cand]
        return None

    def _halving(self, g, p, actions, budget, tot, cnt, choice_stats, seeds, hb=None):
        """Sequential halving over root moves with common random numbers (Karnin et al. 2013; the root of
        Gumbel AlphaZero, Danihelka et al. 2022). Every surviving move gets the same playouts each round, on the
        same seeds; the better half by mean survives; the best of the last round is played."""
        n_a = len(actions)
        alive = list(range(n_a))
        if self.prior is not None and n_a > self.gumbel_m:
            logits = self.prior(g, p, actions)
            noisy = [lg - math.log(-math.log(self.rng.random() or 1e-12)) for lg in logits]
            alive = sorted(alive, key=lambda i: -noisy[i])[:self.gumbel_m]
        rounds = max(1, math.ceil(math.log2(len(alive))))
        used = 0
        while True:
            per = max(1, budget // (len(alive) * rounds))
            for i in alive:
                for _ in range(per):
                    k = cnt[i]
                    while len(seeds) <= k:
                        seeds.append(self.rng.random())
                    r, rec = self._simulate(g, p, actions[i], seeds[k])
                    r += self.root_bonus.get(actions[i][0], 0.0) + (hb[i] if hb else 0.0)
                    used += 1
                    tot[i] += r
                    cnt[i] += 1
                    cs = choice_stats[i]
                    for kind, n, x in rec:
                        st = cs.setdefault((kind, n), {}).setdefault(x, [0.0, 0])
                        st[0] += r
                        st[1] += 1
            alive.sort(key=lambda i: -tot[i] / cnt[i])
            if len(alive) <= 2 or used >= budget:
                break
            alive = alive[:max(2, (len(alive) + 1) // 2)]
        self.stats["playouts"] += used
        best = alive[0]
        self.pending = choice_stats[best]
        return actions[best]

    def _simulate(self, g, p, a, seed=None, stop=False):
        rng = random.Random(self.rng.random() if seed is None else seed)
        h = g.clone()
        rehide(h, p, rng, self.peek, self.deck_prior, self.read)
        pol = PlayoutPolicy(rng, self.pw, self.smart, {p: self.my_w} if self.my_w else None, self.sane, self.ink_cap, self.quest_lore, self.kill_boost, self.discard)
        h.policies = [pol, pol]
        rec = []
        self._len = 0
        t0 = h.turn
        deny = getattr(self, "_deny", self.deny)
        try:
            if a[0] == "end":
                h.end_turn()
            else:
                pol.record = rec
                h.do(a)
                pol.record = None
                # finish this turn (or stop here: dev_stop), then the rest of the game
                while not stop:
                    nxt = pol.choose_action(h, p, h.legal_actions())
                    if nxt[0] == "end":
                        break
                    h.do(nxt)
                h.end_turn()
        except GameOver:
            self._len = h.turn - t0
            return score(h, p, self.board, deny), rec
        finally:
            pol.record = None
        r = playout(h, p, pol, self.horizon, self.board, deny, self.value)
        self._len = h.turn - t0 if h.ended else self.horizon + 2
        return r, rec

    # --------------------------------------------------------------- choices inside effects
    def choose(self, g, p, kind, options, info):
        if True in options and always_yes(kind, info):
            return True
        opts = list(options)
        may = info.get("may")
        if may and None not in opts:
            opts.append(None)
        if not opts:
            return None
        n = self._ord.get(kind, 0)
        self._ord[kind] = n + 1
        st = self.pending.get((kind, n)) if self.pending else None
        pref = default_options(g, p, kind, opts, self.discard, info) if self.sane else []
        if st:
            seen = [(st[_key(x)][0] / st[_key(x)][1], st[_key(x)][1], x) for x in opts if _key(x) in st]
            if seen and pref:
                best = max(seen, key=lambda t: (t[0], t[1]))
                ps = [t for t in seen if any(_key(t[2]) == _key(y) for y in pref)]
                bp = max(ps, key=lambda t: (t[0], t[1])) if ps else None
                if best[1] >= SANE_MIN and (bp is None or (bp[1] >= SANE_MIN and best[0] - bp[0] >= SANE_MARGIN)):
                    return best[2]
                return bp[2] if bp else self.rng.choice(pref)
            if seen:
                # no default to fall back on (e.g. Chernabog's "you may shuffle away", which lets the opponent
                # play a character from their discard for free): rank by the win rate shrunk toward even, so an
                # option seen in 1 playout can't beat one seen in 5 on luck alone
                return max(seen, key=lambda t: ((t[0] * t[1] + SHRINK / 2) / (t[1] + SHRINK), t[1]))[2]
        if pref:
            return self.rng.choice(pref)
        # Not covered by search (a choice on the opponent's turn, or an option no playout tried):
        # take the "yes" on yes/no questions, otherwise a random option. Kept rules-only on purpose.
        if True in opts:
            return True
        return self.rng.choice([x for x in opts if x is not None] or opts)

    # --------------------------------------------------------------- mulligan
    def mulligan(self, g, p, hand):
        duels = None
        if self.mull == "human":
            # like duels.ink players, card by card (lorcana/duels_mulligan.human_bottom); opt-in
            from . import duels_mulligan as DM
            ids = [g.cr(u).def_id for u in hand]
            back = DM.human_bottom(ids, [g.cr(u).def_id for u in g.players[p].deck] + ids, g.first == p, self.rng,
                                   getattr(self, "mull_temp", 1.0))
            return [hand[i] for i in back]
        if self.mull == "duels-hand":
            # whole-hand duels.ink scoring (duels_mulligan.choose_bottom_hand) without ai.py's learned model:
            # duels.ink card values, judged against the cards that would replace them
            from . import duels_mulligan as DM
            me = g.players[p]
            deck = DM.deck_key([g.cr(u).def_id for u in me.deck + hand])
            idx = DM.choose_bottom_hand([g.cr(u).def_id for u in hand], [g.cr(u).def_id for u in me.deck],
                                        g.first == p, deck, lam=1.0, rng=self.rng) if deck else None
            if idx is None:   # no full duels.ink data for this deck: the public archetype panel's card values
                pv = DM.panel_values([g.cr(u).def_id for u in me.deck + hand])
                if pv is not None:
                    idx = DM.choose_bottom_hand([g.cr(u).def_id for u in hand], [g.cr(u).def_id for u in me.deck],
                                                g.first == p, None, lam=1.0, rng=self.rng, values=pv)
            if idx is not None:
                return [hand[i] for i in idx]
        if self.mull in ("duels", "duels+playouts"):
            # duels.ink opening-hand data: outside knowledge from real games, not from ai.py
            from . import duels_mulligan as DM
            me = g.players[p]
            deck = DM.deck_key([g.cr(u).def_id for u in me.deck + hand])
            idx = DM.choose_bottom([g.cr(u).def_id for u in hand], deck, g.first == p) if deck else None
            if idx is None:   # no full data for this deck: the public archetype panel (data/duels_panel.json)
                idx = DM.panel_bottom([g.cr(u).def_id for u in hand], [g.cr(u).def_id for u in me.deck + hand])
            if idx is not None:
                duels = [hand[i] for i in idx]
                if self.mull == "duels":
                    return duels
        costs = sorted({g.cr(u).d.cost for u in hand}, reverse=True)
        cands = [[]]
        if duels and duels not in cands:
            cands.append(duels)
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
                rehide(h, p, rng, self.peek, self.deck_prior, self.read)
                v += playout(h, p, PlayoutPolicy(rng, self.pw, self.smart, {p: self.my_w} if self.my_w else None, self.sane, self.ink_cap, self.quest_lore, self.kill_boost, self.discard),
                             self.horizon, self.board, self.deny, self.value)
            self.stats["playouts"] += len(seeds)
            if v > best_v:
                best, best_v = back, v
        return best
