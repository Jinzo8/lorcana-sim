"""AI players.

GreedyPolicy: for every decision in the main phase it tries each legal action on a
copy of the game, scores the result with a heuristic evaluation, and takes the best
action until ending the turn scores highest. Choices inside effects use simple rules.
"""
import random

from .engine import WIN_LORE, GameOver


# --------------------------------------------------------------- evaluation
# Evaluation weights. Defaults tuned by self-play; a policy can carry its own set (see GreedyPolicy.w).
DEFAULT_W = {"lore_h": 1.0, "race": 4.0, "opp_mult": 1.0, "threat_ahead": 0.65, "threat_behind": 0.45,
             "hand": 0.55, "shield": 0.0, "ink": 0.7}
W = dict(DEFAULT_W)


# Circle of Life (Emerald/Amber) combo pieces
MMS, WITHER, CIRCLE, PHILLIP, CHART_TOPPER = "10-97", "13-101", "9-26", "9-73", "9-77"
COMBO_SETUP = {MMS, WITHER, CIRCLE}
COMBO_PAYOFF = {WITHER, CIRCLE, PHILLIP, MMS}


def _act_card(g, a):
    if a[0] in ("play", "sing", "shift"):
        return g.c(a[1]).def_id
    return None


def is_combo_setup(g, a):
    """Actions whose payoff usually comes from the next action this turn:
    Malicious, Mean, and Scary (damage everything) -> To Wither a Flower / Prince Phillip,
    To Wither a Flower -> Prince Phillip, Circle of Life -> reanimated Phillip,
    Max Goof Chart Topper quest -> replayed song from discard."""
    if _act_card(g, a) in COMBO_SETUP:
        return True
    return a[0] == "quest" and g.c(a[1]).def_id == CHART_TOPPER


def char_value(g, u, h=0.0):
    c = g.c(u)
    d = c.d
    remaining = max(0, g.willpower(u) - c.damage)
    return (1.6 + W["lore_h"] * h) * g.lore_value(u) + 0.35 * d.strength + 0.3 * remaining + 0.25 * d.cost


def char_value_static(d):
    """Value of a card definition independent of board state (for hand decisions)."""
    if d.type == "character":
        return 1.6 * d.lore + 0.35 * d.strength + 0.35 * d.willpower + 0.2 * d.cost
    return 1.0 + 0.3 * d.cost


def card_value_in_hand(g, u):
    d = g.c(u).d
    return 0.6 + 0.1 * d.cost


def threatened(g, u):
    """Can an opposing character kill this exerted character on their next turn?"""
    from .abilities import challenge_damage
    c = g.c(u)
    if not c.exerted:
        return False
    o = g.opp(c.owner)
    remaining = g.willpower(u) - c.damage
    # resist granted only during owner's turn (e.g. Lead Detective) does not apply on opponent's turn
    base_resist = c.d.resist + (2 if c.def_id == "11-191" and not g.players[c.owner].hand else 0)
    if c.def_id == "11-195":   # Lilo Bundled Up ignores the first damage on opponent's turn
        return False
    for a in g.chars(o):
        ac = g.c(a)
        if ac.d.cant_challenge:
            continue
        if g.has_evasive(u) and not (g.has_evasive(a) or ac.d.alert):
            continue
        if challenge_damage(g, a) + ac.d.challenger - base_resist >= remaining:
            return True
    return False


def board_lore(g, p):
    return sum(g.lore_value(u) for u in g.chars(p))


def turns_to_win(g, p):
    """Rough lore-race clock: turns until p reaches 20 questing with the current board."""
    need = max(0, WIN_LORE - g.players[p].lore)
    if need == 0:
        return 0
    rate = board_lore(g, p) + 0.6  # +0.6/turn for future plays
    return need / rate


def evaluate(g, p):
    if W.get("learned"):   # learned win-probability model (lorcana/learned.py), enabled with w={"learned": 1}
        from .learned import evaluate_learned
        return evaluate_learned(g, p)
    if g.ended:
        if g.winner == p:
            return 1e6
        if g.winner is None:
            return 0
        return -1e6
    o = g.opp(p)
    me, op = g.players[p], g.players[o]

    def lore_score(l):
        return l * 3.0 + (l ** 2) * 0.08

    s = lore_score(me.lore) - lore_score(op.lore)
    # lore-race clock (guides: count turns to 20 for both players)
    t_me, t_op = turns_to_win(g, p), turns_to_win(g, o)
    s += W["race"] * max(-4.0, min(4.0, t_op - t_me))
    ahead = t_me < t_op - 1
    h = max(0.0, min(4.0, min(t_me, t_op) - 1.0))
    for u in g.chars(p):
        v = char_value(g, u, h)
        if threatened(g, u):
            v *= W["threat_ahead"] if ahead else W["threat_behind"]
        s += v
    for u in g.chars(o):
        v = char_value(g, u, h)
        c = g.c(u)
        if c.def_id == "11-195" and "extra_layers" not in c.used:   # Lilo Bundled Up shield still up
            v += W["shield"]
        s -= W["opp_mult"] * v
    s += W["hand"] * len(me.hand) - W["hand"] * len(op.hand)
    s += 0.4 * me.ink_drops - 0.4 * op.ink_drops
    s += W["ink"] * min(len(me.inkwell), 7) + 0.15 * max(0, len(me.inkwell) - 7)
    s -= W["ink"] * min(len(op.inkwell), 7) + 0.15 * max(0, len(op.inkwell) - 7)
    return s


# --------------------------------------------------------------- policies
def _opp_speed(g, p):
    """Read the opponent's deck (its cards are known from the decklist/meta): fast, normal or slow."""
    o = g.opp(p)
    pl = g.players[o]
    cards = pl.hand + pl.deck + pl.play + pl.inkwell + pl.discard
    avg = sum(g.c(u).d.cost for u in cards) / max(1, len(cards))
    return "fast" if avg < 2.7 else "slow" if avg >= 3.8 else "normal"


class GreedyPolicy:
    name = "greedy"

    # Optional AI upgrades (see README "AI features"); empty = original AI.
    ALL_FEATURES = ("song_ink", "circle_discard", "combo", "combo_ink")
    ROUND2_FEATURES = ALL_FEATURES + ("ink_more", "mull_fix")

    def __init__(self, seed=None, w=None, feat=()):
        self.feat = (set(self.ALL_FEATURES) if feat == "all" else
                     set(self.ROUND2_FEATURES) if feat == "round2" else set(feat))
        self.rng = random.Random(seed)
        self.simulating = False
        self.w = dict(DEFAULT_W, **(w or {}))

    def _with_w(self, fn, *args):
        old = dict(W)
        W.clear(); W.update(self.w)
        try:
            return fn(*args)
        finally:
            W.clear(); W.update(old)

    # ---- mulligan (guides: can I ink every turn? do I have a play by turn 3?)
    def mulligan(self, g, p, hand):
        on_play = (g.first == p)
        D = lambda u: g.c(u).d
        back = set()
        # more than 2 uninkables: bottom the most expensive extras
        unink = sorted([u for u in hand if not D(u).inkable], key=lambda u: D(u).cost)
        for u in unink[2:]:
            back.add(u)
        # expensive cards: keep at most one 5+ (the cheapest); on the play none if no early plays
        exp = sorted([u for u in hand if D(u).cost >= 5 and u not in back], key=lambda u: D(u).cost)
        for u in exp[1:]:
            back.add(u)
        # duplicate copies of 4+ cost cards are excess
        seen = set()
        for u in sorted(hand, key=lambda u: D(u).cost):
            if u in back:
                continue
            if D(u).id in seen and D(u).cost >= 4 and not D(u).shift:
                back.add(u)
            seen.add(D(u).id)
        if "mull_matchup" in self.feat:
            speed = _opp_speed(g, p)
            if speed == "fast":
                # vs a fast deck: keep cheap sturdy characters, ship every 5+ card
                for u in hand:
                    if D(u).cost >= 5:
                        back.add(u)
            elif speed == "slow":
                # vs a slow deck: a second expensive card is fine to keep
                exp2 = sorted([u for u in hand if D(u).cost >= 5 and D(u).inkable], key=lambda u: D(u).cost)
                for u in exp2[1:2]:
                    back.discard(u)
        kept = [u for u in hand if u not in back]
        inkables = [u for u in kept if D(u).inkable]
        early = [u for u in kept if D(u).cost <= 3 and (D(u).type == "character" or "mull_fix" in self.feat)]
        if len(inkables) < 3:
            for u in kept:
                if not D(u).inkable and D(u).cost >= 2:
                    back.add(u)
        if not early or (on_play and len(early) < 2 and not any(D(u).cost <= 2 for u in early)):
            big = [u for u in kept if D(u).cost >= 4]
            if "mull_fix" in self.feat and big:
                big.remove(min(big, key=lambda u: D(u).cost))   # keep the cheapest 4+ card
            for u in big:
                back.add(u)
        if "mull_matchup" in self.feat and _opp_speed(g, p) == "fast":
            kept = [u for u in hand if u not in back]
            if not any(D(u).type == "character" and D(u).cost <= 3 and D(u).willpower >= 3 for u in kept):
                for u in kept:
                    if D(u).cost >= 4:
                        back.add(u)   # no early blocker: dig for one
        return list(back)

    # ---- main phase
    def choose_action(self, g, p, actions):
        return self._with_w(self._choose_action, g, p, actions)

    def _choose_action(self, g, p, actions):
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            return self.choose_ink(g, p, inks, actions)
        best, best_score = ("end",), evaluate(g, p)
        for a in actions:
            if a[0] == "end":
                continue
            sc = self.score_action(g, p, a)
            if sc > best_score + 1e-6:
                best, best_score = a, sc
        return best

    def score_action(self, g, p, a):
        sc = self._score_single(g, p, a)
        if "combo" in self.feat and is_combo_setup(g, a):
            sc = max(sc, self._score_combo(g, p, a))
        return sc

    def _score_combo(self, g, p, a):
        """Best score of `a` followed by one combo payoff action this turn."""
        h = g.clone()
        h.policies = [self if i == p else _QuickPolicy() for i in range(2)]
        prev = self.simulating
        self.simulating = True
        try:
            try:
                h.do(a)
            except GameOver:
                return evaluate(h, p)
            best = -1e18
            for b in h.legal_actions():
                if _act_card(h, b) not in COMBO_PAYOFF:
                    continue
                k = h.clone()
                k.policies = h.policies
                try:
                    k.do(b)
                except GameOver:
                    pass
                best = max(best, evaluate(k, p))
            return best
        finally:
            self.simulating = prev

    def _score_single(self, g, p, a):
        h = g.clone()
        h.policies = [self if i == p else _QuickPolicy() for i in range(2)]
        prev = self.simulating
        self.simulating = True
        try:
            h.do(a)
        except GameOver:
            pass
        finally:
            self.simulating = prev
        return evaluate(h, p)

    def choose_ink(self, g, p, inks, actions):
        hand = g.players[p].hand
        ink_now = len(g.players[p].inkwell)
        D = lambda u: g.c(u).d
        # stop inking late when the hand has nothing that needs more ink
        max_cost = max((D(u).cost for u in hand), default=0)
        stop = ink_now >= 7 or (ink_now >= 5 and max_cost <= ink_now and len(hand) <= 3)
        if "ink_more" in self.feat and max_cost > ink_now and len(hand) >= 2:
            stop = False   # keep inking toward an expensive card in hand (Phillip 9, Circle of Life 8)
        if stop:
            rest = [a for a in actions if a[0] != "ink"]
            if rest:
                return self.choose_action(g, p, rest)
        # plan a curve for the next turns: for ink levels ink_now+1 .. ink_now+4, the best card
        # that costs exactly that (or shift into what we have) is "needed"
        needed = set()
        for t in range(1, 5):
            level = ink_now + t
            cands = [u for u in hand if u not in needed and (D(u).cost == level or
                     (D(u).shift and D(u).shift == level))]
            if cands:
                needed.add(max(cands, key=lambda u: char_value_static(D(u))))

        def keep_value(u):
            d = D(u)
            v = char_value_static(d)
            if d.song and "song_ink" in self.feat:
                v = 2.4 + 0.3 * d.cost   # songs are usually played for free by a singer
            if u in needed:
                v += 4
            if d.evasive or d.bodyguard:
                v += 1.0
            ids = {D(h).id for h in hand if h != u}
            if "combo_ink" not in self.feat:
                return v
            if d.id in (PHILLIP, CIRCLE):
                v += 4.0
            if d.id == MMS:
                v += 3.0 if (ids & {WITHER, PHILLIP, CIRCLE}) else 2.0
            if d.id == WITHER and (ids & {MMS}):
                v += 1.5
            dup = sum(1 for h in hand if D(h).id == d.id)
            v -= 0.8 * (dup - 1)
            if d.cost > ink_now + 4:
                v -= 1.5
            return v

        return min(inks, key=lambda a: keep_value(a[1]))

    # ---- choices inside effects
    def choose(self, g, p, kind, options, info):
        return self._with_w(self._choose, g, p, kind, options, info)

    def _choose(self, g, p, kind, options, info):
        o = g.opp(p)
        may = info.get("may", True)
        if kind in ("may_draw", "may_ink_top"):
            return True
        if kind == "bodyguard_exert":
            return False
        if kind == "may_take_revealed":
            return True
        if kind == "enter_exerted":
            # enter exerted only if nothing on their side can kill it
            u = info.get("uid")
            g.c(u).exerted = True
            safe = not threatened(g, u)
            g.c(u).exerted = False
            return safe
        if kind == "debuff_strength":
            return max(options, key=lambda u: (not g.c(u).exerted, g.strength(u)))
        if kind == "banish":
            theirs = [u for u in options if g.c(u).owner == o]
            if theirs:
                return max(theirs, key=lambda u: char_value(g, u))
            return None if may else min(options, key=lambda u: char_value(g, u))
        if kind == "damage":
            amt = info.get("amount", 0)
            theirs = [u for u in options if g.c(u).owner == o]
            if theirs:
                kills = [u for u in theirs if amt - g.resist(u) >= g.willpower(u) - g.c(u).damage]
                pool = kills or theirs
                return max(pool, key=lambda u: char_value(g, u))
            return max(options, key=lambda u: g.willpower(u) - g.c(u).damage)
        if kind == "heal":
            mine = [u for u in options if g.c(u).owner == p]
            if mine:
                return max(mine, key=lambda u: g.c(u).damage)
            return min(options, key=lambda u: g.c(u).damage)
        if kind == "discard_from_opponent":
            return max(options, key=lambda u: g.c(u).d.cost)
        if kind == "discard_own":
            # with Circle of Life in hand, a big character in the discard is a free reanimation target
            hand = g.players[p].hand
            if "circle_discard" in self.feat and any(g.c(u).def_id == "9-26" for u in hand):
                big = [u for u in options if g.c(u).d.type == "character" and g.c(u).d.cost >= 7]
                if big:
                    return max(big, key=lambda u: g.c(u).d.cost)
            return min(options, key=lambda u: (g.c(u).d.cost if g.c(u).d.inkable else g.c(u).d.cost - 2))
        if kind == "keep_card":
            return max(options, key=lambda u: g.c(u).d.cost)
        if kind in ("return_to_hand", "look_take"):
            ink = len(g.players[p].inkwell)

            def val(u):
                d = g.c(u).d
                return d.cost + d.lore * 2 - (3 if d.cost > ink + 2 else 0)
            return max(options, key=val)
        if kind == "support":
            amount = info.get("amount", 0)
            best = None
            for u in options:
                c = g.c(u)
                if c.exerted or not g.is_dry(u) or c.d.cant_challenge:
                    continue
                for t in g.challenge_targets(u):
                    need = g.willpower(t) - g.c(t).damage + g.resist(t)
                    have = g.strength(u, challenging=True)
                    if have < need <= have + amount:
                        return u
            return best
        if kind == "discard_song_draw2":
            return min(options, key=lambda u: g.c(u).d.cost)
        if kind == "return_song":
            opp_chars = g.chars(o)
            def song_val(u):
                d = g.c(u).d
                if d.id == "10-97":   # Malicious, Mean, and Scary
                    return 1 + 2 * sum(1 for x in opp_chars if g.willpower(x) - g.c(x).damage <= 1) + 0.5 * len(opp_chars)
                return 1 + 0.1 * d.cost
            return max(options, key=song_val)
        if kind == "play_from_discard":
            return max(options, key=lambda u: char_value_static(g.c(u).d))
        if kind == "bounce":
            theirs = [u for u in options if g.c(u).owner == o]
            if not theirs:
                return None
            best = max(theirs, key=lambda u: char_value(g, u) + 0.3 * g.c(u).d.cost + 0.5 * len(g.c(u).under))
            return best if (char_value(g, best) + 0.3 * g.c(best).d.cost) >= 3.0 else None
        if kind == "shuffle_away":
            # they get to play their best character from discard for free afterwards
            back = [u for u in g.players[o].discard if g.c(u).d.type == "character"]
            back_v = max((char_value_static(g.c(u).d) for u in back), default=0.0)
            best = max(options, key=lambda u: char_value(g, u) + 0.3 * g.c(u).d.cost + 0.5 * len(g.c(u).under))
            v = char_value(g, best) + 0.3 * g.c(best).d.cost + 0.5 * len(g.c(best).under)
            return best if v > back_v + 1.0 else None
        if kind == "song_from_discard":
            return self._best_replayed_song(g, p, options)
        if kind == "pump_alien":
            ready = [u for u in options if not g.c(u).exerted]
            return ready[0] if ready else None
        return options[0] if options else None


def _sim_song(g, p, u):
    from .abilities import replay_song_from_discard
    h = g.clone()
    h.policies = [_QuickPolicy(), _QuickPolicy()]
    for pol in h.policies:
        pol.simulating = True
    try:
        replay_song_from_discard(h, p, u)
        h.state_check()
    except GameOver:
        pass
    return evaluate(h, p)


def _best_replayed_song(self, g, p, options):
    base = evaluate(g, p)
    best, best_v = None, base + 0.3
    seen = set()
    for u in options:
        if g.c(u).def_id in seen:
            continue
        seen.add(g.c(u).def_id)
        v = _sim_song(g, p, u)
        if v > best_v:
            best, best_v = u, v
    return best


GreedyPolicy._best_replayed_song = _best_replayed_song


class _QuickPolicy(GreedyPolicy):
    """Opponent stand-in during one-ply lookahead: never asked for actions."""
    def choose_action(self, g, p, actions):
        return ("end",)


class RandomPolicy(GreedyPolicy):
    name = "random"

    def choose_action(self, g, p, actions):
        return self.rng.choice(actions)


# --------------------------------------------------------------- lookahead search
def _hand_likelihood(g, o, hand):
    """How well a guessed hand fits what the opponent did: a character they could have afforded
    last turn but didn't play is less likely to be in their hand."""
    ink = g.players[o].unspent
    w = 1.0
    for u in hand:
        d = g.c(u).d
        if d.type == "character" and d.cost <= ink:
            w *= 0.35
    return w


def determinize(g, p, rng, read_hand=False):
    """Hide information player p can't know: shuffle opponent's hand+deck together and our own deck.
    read_hand: keep cards we've seen go back to their hand, and prefer hands that explain the ink
    they left unspent last turn (rejection sampling)."""
    o = g.opp(p)
    op = g.players[o]
    n = len(op.hand)
    if read_hand:
        known = [u for u in op.hand if u in op.known]
        pool = [u for u in op.hand + op.deck if u not in op.known]
        k = n - len(known)
        best, best_w = None, -1.0
        for _ in range(20):
            rng.shuffle(pool)
            guess = pool[:k]
            w = _hand_likelihood(g, o, guess)
            if rng.random() < w:
                best = list(pool)
                break
            if w > best_w:
                best, best_w = list(pool), w
        op.hand, op.deck = known + best[:k], best[k:]
        rng.shuffle(op.deck)
    else:
        pool = op.hand + op.deck
        rng.shuffle(pool)
        op.hand, op.deck = pool[:n], pool[n:]
    for u in op.hand:
        g.c(u).zone = "hand"
    for u in op.deck:
        g.c(u).zone = "deck"
    rng.shuffle(g.players[p].deck)


class LookaheadPolicy(GreedyPolicy):
    """For the top-K greedy candidates, play out the rest of our turn and the opponent's whole
    next turn (both greedy, opponent's hidden cards sampled), average over a few samples, and
    pick the action whose resulting position is best for us after the opponent has replied."""
    name = "lookahead"

    def __init__(self, seed=None, top_k=4, samples=2, w=None, all_challenges=False, extra_turns=0, feat=()):
        super().__init__(seed, w, feat)
        self.extra_turns = extra_turns
        self.top_k = top_k
        self.samples = samples
        self.all_challenges = all_challenges

    def _choose_action(self, g, p, actions):
        if self.simulating:
            return GreedyPolicy._choose_action(self, g, p, actions)
        inks = [a for a in actions if a[0] == "ink"]
        if inks:
            return self.choose_ink(g, p, inks, actions)
        cands = [a for a in actions if a[0] != "end"]
        if not cands:
            return ("end",)
        scored = sorted(((self.score_action(g, p, a), i, a) for i, a in enumerate(cands)), reverse=True)
        top = [a for _, _, a in scored[:self.top_k]]
        if self.all_challenges:
            # challenges often pay off only later (popping a shield, removing a quester), which
            # the one-step ranking misses: always look ahead on them
            top += [a for _, _, a in scored[self.top_k:] if a[0] == "challenge"]
        if ("end",) in actions:
            top.append(("end",))
        if len(top) == 1:
            return top[0]
        best, best_v = None, -1e18
        for a in top:
            v = 0.0
            for s in range(self.samples):
                v += self.rollout(g, p, a)
            v /= self.samples
            if v > best_v:
                best, best_v = a, v
        return best

    def rollout(self, g, p, a):
        h = g.clone()
        determinize(h, p, self.rng, read_hand="read_hand" in self.feat)
        greedy = GreedyPolicy(self.rng.random(), self.w, tuple(self.feat))
        greedy.simulating = True
        h.policies = [greedy, greedy]
        prev = self.simulating
        self.simulating = True
        try:
            if a[0] != "end":
                h.do(a)
                while True:
                    acts = h.legal_actions()
                    nxt = greedy.choose_action(h, p, acts)
                    if nxt[0] == "end":
                        break
                    h.do(nxt)
            h.end_turn()
            h.take_turn()   # opponent's full turn
            for _ in range(self.extra_turns):
                h.take_turn()
        except GameOver:
            pass
        finally:
            self.simulating = prev
        return evaluate(h, p)
