"""Per-card scenario tests (roadmap step 6), XMage-style: set up the zones, script the choices, act, assert.

    from lorcana.scenario import Scenario
    s = Scenario(p0_play=["9-13"], p0_hand=["9-0"], p1_play=["9-13"], ink=(7, 7))
    s.answer("name_card", "Mickey Mouse - True Friend")     # scripted answers, by kind, effect or legacy kind
    s.play("9-0")                                           # or s.quest / s.challenge / s.activate / s.do(action)
    assert s.lore(0) == 3 and s.zone("9-0") == "play"

Scripted answers are matched in order against each Decision the engine asks of the scripted player (`who`): by
typed kind ("name_card", "target", "order" ...), legacy kind ("damage", "hades_tuck" ...) or effect ("tuck",
"exert_inkwell" ...). An answer is a card id (the first matching option of that card), a card name, an index into
the options, True/False, None (decline), or a function of the Decision. Choices with no scripted answer go to the
greedy bot. `s.asked` lists every Decision asked, so a test can check that a choice exists at all.
"""
from .ai import GreedyPolicy
from .cards import canon
from .engine import CardInst, Game, GameOver

FILLER = "9-198"        # Smash: an action with no effect on its own, used to fill decks


class _Scripted(GreedyPolicy):
    def __init__(self, seed, script, asked):
        super().__init__(seed)
        self.script, self.asked = script, asked

    def choose(self, g, p, kind, options, info):
        d = info.get("decision")
        self.asked.append(d)
        for i, (who, key, ans) in enumerate(self.script):
            if who not in (None, p) or d is None:
                continue
            if key in (d.kind, d.legacy_kind, d.effect) or (isinstance(d.effect, tuple) and d.effect and
                                                             key == d.effect[0]):
                del self.script[i]
                return _resolve(g, d, ans)
        return super().choose(g, p, kind, options, info)


def _resolve(g, d, ans):
    opts = d.options
    if callable(ans):
        return ans(d)
    if ans is None or isinstance(ans, bool):
        return ans
    if isinstance(ans, int) and ans < len(opts) and not any(o == ans for o in opts):
        return opts[ans]
    if ans in opts:
        return ans
    if isinstance(ans, str):
        for o in opts:
            if isinstance(o, int) and not isinstance(o, bool) and o in g.cards:
                c = g.cr(o)
                is_id = "-" in ans and ans.split("-")[0].isdigit()
                if (is_id and c.def_id == canon(ans)) or (not is_id and c.d.full_name == ans):
                    return o
        if ans in [o for o in opts if isinstance(o, str)]:
            return ans
    raise AssertionError(f"scripted answer {ans!r} is not among the options of {d.legacy_kind}: {opts}")


class Scenario:
    def __init__(self, p0_play=(), p1_play=(), p0_hand=(), p1_hand=(), p0_discard=(), p1_discard=(), ink=(7, 7),
                 deck=(), turn=3, active=0, seed=1, dry=True):
        self.script, self.asked = [], []
        filler = [FILLER] * 60
        pols = [_Scripted(seed, self.script, self.asked), _Scripted(seed + 1, self.script, self.asked)]
        g = Game([filler, filler], pols, seed=seed, first=0)
        g.turn, g.active = turn, active
        uid = max(g.cards) + 1
        for p, plays, hand, disc in ((0, p0_play, p0_hand, p0_discard), (1, p1_play, p1_hand, p1_discard)):
            pl = g.players[p]
            pl.turns_taken = turn // 2
            for _ in range(ink[p]):
                u = pl.deck.pop()
                g.cards[u].zone = "inkwell"
                pl.inkwell.append(u)
            for did, zone in [(x, "play") for x in plays] + [(x, "hand") for x in hand] + \
                             [(x, "discard") for x in disc]:
                g.cards[uid] = CardInst(uid, did, p, zone=zone, entered_turn=0 if dry else turn)
                g._owned.add(uid)
                getattr(pl, zone).append(uid)
                uid += 1
        for did in reversed(list(deck)):      # deck=[...] puts these on top of P0's deck, first one on top
            g.cards[uid] = CardInst(uid, did, 0, zone="deck", entered_turn=0)
            g._owned.add(uid)
            g.players[0].deck.insert(0, uid)
            uid += 1
        g.refresh_auras()
        self.g = g

    # ------------------------------------------------------------------ script
    def answer(self, key, ans, who=None):
        """Answer the next decision matching key (typed kind, legacy kind or effect) with ans."""
        self.script.append((who, key, ans))
        return self

    # ------------------------------------------------------------------ lookups
    def card(self, did, p=None, zone=None):
        did = canon(did)
        for q in ((p,) if p is not None else (0, 1)):
            pl = self.g.players[q]
            for z in ((zone,) if zone else ("play", "hand", "discard", "inkwell", "deck")):
                for u in getattr(pl, z):
                    if self.g.cr(u).def_id == did:
                        return u
        raise KeyError(did)

    def zone(self, did, p=None):
        return self.g.cr(self.card(did, p)).zone

    def lore(self, p):
        return self.g.players[p].lore

    def hand(self, p):
        return len(self.g.players[p].hand)

    def damage(self, did, p=None):
        return self.g.cr(self.card(did, p, "play")).damage

    def asked_kinds(self):
        return [d.legacy_kind for d in self.asked if d is not None]

    # ------------------------------------------------------------------ actions
    def do(self, action):
        try:
            self.g.do(action)
            self.g.state_check()
        except GameOver:
            pass
        return self

    def legal(self):
        return self.g.legal_actions()

    def _find(self, kind, *uids):
        for a in self.g.legal_actions():
            if a[0] == kind and all(len(a) > i + 1 and a[i + 1] == u for i, u in enumerate(uids)):
                return a
        raise AssertionError(f"no legal {kind} {uids}: {[a for a in self.g.legal_actions() if a[0] == kind]}")

    def play(self, did, p=0):
        return self.do(self._find("play", self.card(did, p, "hand")))

    def quest(self, did, p=0):
        return self.do(self._find("quest", self.card(did, p, "play")))

    def challenge(self, att, dfn):
        return self.do(self._find("challenge", self.card(att, 0, "play"), self.card(dfn, 1, "play")))

    def activate(self, did, p=0):
        u = self.card(did, p, "play")
        for a in self.g.legal_actions():
            if a[0] in ("ability", "activate", "gen_ability") and u in a[1:]:
                return self.do(a)
        raise AssertionError(f"no activated ability for {did}: {self.g.legal_actions()}")

    def trigger(self, did, event, p=0, **ctx):
        """Fire one parsed trigger of a card in play directly (generic.fire), e.g. "quest"."""
        from . import generic
        generic.fire(self.g, self.card(did, p, "play"), event, ctx or None)
        self.g.state_check()
        return self


# ------------------------------------------------------------------ generated template tests
VANILLA_TARGET = "9-13"     # Mickey Mouse - True Friend (no abilities): the target of generated tests
TEMPLATES = ("draw", "lore", "damage", "banish", "exert", "bounce")


def _simple(n):
    from . import ir
    if not isinstance(n, ir.Effect) or n.condition is not None:
        return None
    if n.kind == "may" and len(n.children) == 1:
        return _simple(n.children[0])
    if n.kind in ("draw", "lore") and n.who == "you" and isinstance(n.amount, int) and n.amount > 0:
        return (n.kind, n.amount, None)
    if n.kind in ("damage", "banish", "exert", "bounce") and n.target is not None and n.target.scope == "chosen" \
            and n.target.side in ("opp", "any") and n.target.types == ("character",) and n.target.up_to == 1:
        return (n.kind, n.amount if isinstance(n.amount, int) else None, n.target)
    return None


def template_cases():
    """[(def_id, event, [(template, amount, target)])] for Core cards whose only ability is a play or quest trigger
    (or an action) made of effects from TEMPLATES, with no condition, cost or opaque part: each gets a generated
    scenario test (tests/test_scenarios_generated.py)."""
    from . import coverage, ir
    out = []
    for d in coverage.core_defs():
        if d.handwritten or not d.abilities or d.type not in ("character", "action", "item"):
            continue
        c = ir.card_ir(d.id)
        if c.unsupported or len(c.abilities) != 1:
            continue
        a = c.abilities[0]
        if a.cost is not None or a.condition is not None or not a.effects:
            continue
        if a.kind == "action" and d.type == "action":
            ev = "play"
        elif a.kind == "triggered" and a.trigger and a.trigger.event in ("play", "quest", "play+quest"):
            ev = "quest" if a.trigger.event == "quest" else "play"
        else:
            continue
        ts = [_simple(e) for e in a.effects]
        hostile = [t for t in ts if t is not None and t[2] is not None]
        if all(ts) and len(hostile) <= 1:
            out.append((d.id, ev, ts))
    return out


def run_template(def_id, event, templates):
    """Play (or quest with) def_id on a board with one vanilla opposing character and check each effect happened.
    Returns None when the vanilla target isn't a legal target (a filter on the card's target excludes it)."""
    from . import generic
    s = Scenario(p0_hand=[def_id] if event == "play" else [], p0_play=[def_id] if event == "quest" else [],
                 p1_play=[VANILLA_TARGET], ink=(10, 7))
    for _ in templates:
        s.answer("may_effect", True)
    target = s.card(VANILLA_TARGET, 1, "play")
    for kind, amount, spec in templates:
        if spec is not None:
            raw = {"scope": "chosen", "side": spec.side, "types": spec.types, **spec.filters}
            src = s.card(def_id, 0)
            if target not in generic.candidates(s.g, 0, raw, src, {}):
                return None
            s.answer(kind if kind != "exert" else "debuff", VANILLA_TARGET, who=0)
    lore0, hand0 = s.lore(0), s.hand(0)
    if event == "play":
        s.play(def_id)
        hand0 -= 1
    else:
        s.quest(def_id)
        lore0 += s.g.lore_value(s.card(def_id, 0, "play"))
    t = s.g.cr(target)
    ok = True
    for kind, amount, _ in templates:
        if kind == "draw":
            ok &= s.hand(0) == hand0 + amount
        elif kind == "lore":
            ok &= s.lore(0) >= lore0 + amount
        elif kind == "damage":
            ok &= t.zone != "play" or t.damage == amount
        elif kind == "banish":
            ok &= t.zone == "discard"
        elif kind == "exert":
            ok &= t.zone != "play" or t.exerted
        elif kind == "bounce":
            ok &= t.zone == "hand"
    return ok
