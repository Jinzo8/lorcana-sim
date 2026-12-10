"""Roadmap step 4: triggered abilities wait in an explicit bag (CR 6.2.3, 1.8) and the player orders them."""
from lorcana import generic
from lorcana.ai import GreedyPolicy
from lorcana.textparse import Ability
from tests.test_core_cards import make_game


def _ab(name, fn, cond=None):
    return Ability(name=name, trigger=("quest",), effects=[("py", fn)], text=name, cond=cond)


class Orderer(GreedyPolicy):
    """Resolves waiting triggers in the order given by `prefer` (ability names), recording every order choice."""
    def __init__(self, prefer):
        super().__init__(1)
        self.prefer, self.asked = prefer, []

    def choose(self, g, p, kind, options, info):
        if kind == "order":
            self.asked.append([e.ability.name for e in options])
            for nm in self.prefer:
                for e in options:
                    if e.ability.name == nm:
                        return e
        return super().choose(g, p, kind, options, info)


def test_active_player_orders_their_triggers_then_the_other_player():
    g = make_game(p0_play=["9-13", "9-13"], p1_play=["9-13"])
    a, b = g.players[0].play
    c = g.players[1].play[0]
    log = []
    pol = Orderer(["B", "A"])
    g.policies[0] = pol
    with generic.bag_scope(g):
        generic.trigger(g, c, _ab("C", lambda g, s, p, x: log.append("C")))   # the opponent's, raised first
        generic.trigger(g, a, _ab("A", lambda g, s, p, x: log.append("A")))
        generic.trigger(g, b, _ab("B", lambda g, s, p, x: log.append("B")))
        assert log == []        # nothing resolves while the event is still happening
    assert log == ["B", "A", "C"]
    assert pol.asked == [["A", "B"]]


def test_triggers_raised_while_the_bag_resolves_join_it():
    g = make_game(p0_play=["9-13", "9-13"])
    a, b = g.players[0].play
    log = []

    def first(g, s, p, x):
        log.append("A")
        generic.trigger(g, b, _ab("N", lambda g, s, p, x: log.append("N")))   # raised mid-resolution

    pol = Orderer(["A", "N", "B"])
    g.policies[0] = pol
    with generic.bag_scope(g):
        generic.trigger(g, a, _ab("A", first))
        generic.trigger(g, b, _ab("B", lambda g, s, p, x: log.append("B")))
    # the new trigger waited for A to finish, then the player chose it ahead of B
    assert log == ["A", "N", "B"]
    assert pol.asked[-1] == ["B", "N"]


def test_if_condition_is_checked_at_resolution():
    g = make_game(p0_play=["9-13", "9-13"])
    a, b = g.players[0].play
    log = []
    flag = {"on": False}
    cond = ("fn", lambda g, s, ctx: flag["on"])
    g.policies[0] = Orderer(["A", "B"])
    with generic.bag_scope(g):
        generic.trigger(g, a, _ab("A", lambda g, s, p, x: flag.update(on=True)))
        generic.trigger(g, b, _ab("B", lambda g, s, p, x: log.append("B"), cond=cond))
    assert log == ["B"]     # false when B triggered, true when it resolved


def test_state_check_after_each_resolution():
    g = make_game(p0_play=["9-13"], p1_play=["9-13"])
    a = g.players[0].play[0]
    t = g.players[1].play[0]
    seen = []

    def hit(g, s, p, x):
        g.c(t).damage = g.willpower(t)     # lethal damage, no state check of its own

    g.policies[0] = Orderer(["A", "B"])
    with generic.bag_scope(g):
        generic.trigger(g, a, _ab("A", hit))
        generic.trigger(g, a, _ab("B", lambda g, s, p, x: seen.append(g.cr(t).zone)))
    assert seen == ["discard"]


def test_default_order_is_the_old_code_order():
    g = make_game(p0_play=["9-13", "9-13"])
    a, b = g.players[0].play
    log = []
    with generic.bag_scope(g):
        generic.trigger(g, a, _ab("A", lambda g, s, p, x: log.append("A")))
        generic.trigger(g, b, _ab("B", lambda g, s, p, x: log.append("B")))
    assert log == ["A", "B"]


def test_no_bag_outside_an_event():
    g = make_game(p0_play=["9-13"])
    log = []
    generic.trigger(g, g.players[0].play[0], _ab("A", lambda g, s, p, x: log.append("A")))
    assert log == ["A"] and g.bag is None
