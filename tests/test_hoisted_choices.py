"""Roadmap step 2: choices that hand-written cards used to make by a fixed rule are asked as typed Decisions, with
the old rule's answer as the default (bots that don't read typed decisions get the default without being asked)."""
from lorcana.ai import GreedyPolicy
from tests.test_core_cards import make_game


class Scripted(GreedyPolicy):
    """Answers hoisted choices with `answer(decision)` when it returns something, else like the greedy bot."""
    def __init__(self, answer):
        super().__init__(1)
        self.answer, self.seen = answer, []

    def choose(self, g, p, kind, options, info):
        d = info.get("decision")
        self.seen.append(d)
        if d is not None and d.has_default:
            x = self.answer(d)
            if x is not None:
                return x
        return super().choose(g, p, kind, options, info)


class Plain:
    """A policy that doesn't read typed decisions."""
    typed_decisions = False

    def __init__(self):
        self.asked = []

    def choose(self, g, p, kind, options, info):
        self.asked.append(kind)
        return None if info.get("may") else options[0]


def test_bruno_names_a_card_through_ask():
    from lorcana.custom_cards1 import _bruno
    g = make_game(p0_play=["9-0"])
    deck = g.players[0].deck
    from lorcana.cards import card
    c = g.c(deck[1])
    c.def_id, c.d = "9-13", card("9-13")      # two names in the deck: a real choice
    top = g.cr(deck[0]).d.full_name
    # name the top card: it goes to hand and we gain 3 lore
    pol = Scripted(lambda d: top if d.kind == "name_card" else None)
    g.policies[0] = pol
    lore0, hand0 = g.players[0].lore, len(g.players[0].hand)
    _bruno(g, g.players[0].play[0], 0, {})
    d = next(x for x in pol.seen if x.kind == "name_card")
    assert d.has_default and d.default in d.options and top in d.options
    assert g.players[0].lore == lore0 + 3 and len(g.players[0].hand) == hand0 + 1


def test_hades_deal_is_asked_of_the_opponent():
    from lorcana.custom import _hades_deal
    g = make_game(p0_play=["9-13"], p1_play=["9-13"])
    pol = Scripted(lambda d: True if d.legacy_kind == "hades_tuck" else None)
    g.policies[1] = pol
    t = g.players[1].play[0]
    _hades_deal(g, g.players[0].play[0], 0, {})
    assert any(d.legacy_kind == "hades_tuck" and d.chooser == 1 for d in pol.seen)
    assert g.cr(t).zone == "deck"


def test_policy_without_typed_decisions_gets_the_rule():
    from lorcana.custom import _hades_deal
    g = make_game(p0_play=["9-13"], p1_play=["9-13"])
    g.policies[1] = Plain()
    t = g.players[1].play[0]
    from lorcana.ai import char_value
    rule = char_value(g, t) > 2.4     # the fixed rule: tuck a character worth more than 2 cards
    _hades_deal(g, g.players[0].play[0], 0, {})
    assert "hades_tuck" not in g.policies[1].asked
    assert (g.cr(t).zone == "deck") == rule


def test_sulley_fearsome_glare_can_exert_the_inkwell():
    from lorcana.custom_cards5 import _fearsome_glare
    g = make_game(p0_play=["13-128"])
    s = g.players[0].play[0]
    g.policies[0] = Scripted(lambda d: True if d.effect == "exert_inkwell" else None)
    _fearsome_glare(g, s, 0, {})
    assert all(g.cr(u).exerted for u in g.players[0].inkwell)
    assert g.has_rush(s)


def test_sulley_greedy_declines_with_ink_to_spend():
    from lorcana.custom_cards5 import _fearsome_glare
    g = make_game(p0_play=["13-128"], p0_hand=["9-13"])
    _fearsome_glare(g, g.players[0].play[0], 0, {})
    assert not any(g.cr(u).exerted for u in g.players[0].inkwell)


def test_hercules_may_discard_a_bigger_hand():
    from lorcana.custom_cards4 import _heroic_sacrifice
    g = make_game(p0_play=["12-123"], p0_hand=["9-13", "9-13", "9-13"])
    pl = g.players[0]
    pl.discard.append(pl.deck.pop())
    g.cr(pl.discard[-1]).zone = "discard"
    g.policies[0] = Scripted(lambda d: True if d.effect == "discard_hand" else None)
    _heroic_sacrifice(g, pl.play[0], 0, {})
    assert len(pl.hand) == 1      # 3 discarded, 1 returned


def test_aladdin_bottoms_cards_one_by_one():
    from lorcana.custom import _sleight_of_hand
    g = make_game(p0_play=["9-13"], p0_hand=["9-13", "9-13"], ink=(7, 7))
    pl = g.players[0]
    first = pl.hand[0]
    picks = iter([first])
    g.policies[0] = Scripted(lambda d: next(picks, None) if d.legacy_kind == "bottom_from_hand" else None)
    _sleight_of_hand(g, pl.play[0], 0, {})
    # the scripted policy bottomed one card (then fell back to the rule, which bottoms nothing at 7 ink)
    assert first in pl.deck and len(pl.hand) == 1 + 2
