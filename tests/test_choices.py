"""Optional card choices go through the player's AI (Game.decide with apply), and one-step move scoring
doesn't see the real next draws."""
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game
from tests.test_core_cards import make_game, find


def _lore(h, p, yes):
    if yes:
        h.players[p].lore += 5


def test_decide_takes_the_clearly_better_answer():
    g = make_game()
    assert g.decide(0, "test", False, apply=lambda h, yes: _lore(h, 0, yes)) is True


def test_decide_keeps_the_default_on_a_near_tie():
    g = make_game()
    assert g.decide(0, "test", False, apply=lambda h, yes: None) is False
    assert g.decide(0, "test", True, apply=lambda h, yes: None) is True


def test_fixed_choices_keeps_the_card_rule():
    g = make_game()
    g.policies[0] = GreedyPolicy(1, feat=["fixed_choices"])
    assert g.decide(0, "test", False, apply=lambda h, yes: _lore(h, 0, yes)) is False


def test_decide_without_apply_is_the_default():
    g = make_game()
    assert g.decide(0, "test", False) is False


def test_decide_leaves_the_real_game_alone():
    g = make_game(p0_hand=["9-198"] * 3)
    deck = list(g.players[0].deck)
    g.decide(0, "test", False, apply=lambda h, yes: h.draw(0, 3) if yes else None)
    assert g.players[0].deck == deck and len(g.players[0].hand) == 3


def test_hercules_can_discard_a_bigger_hand():
    """HEROIC SACRIFICE is a "may": with 2 cards in hand the old rule never discarded; now the AI is asked."""
    g = make_game(p0_hand=["12-123", "9-198", "9-198"])
    asked = []
    real = g.decide
    g.decide = lambda p, kind, default, **info: asked.append((kind, default)) or real(p, kind, default, **info)
    g.players[0].discard.append(g.players[0].deck.pop())
    g.cards[g.players[0].discard[-1]].zone = "discard"
    herc = find(g, 0, "12-123", "hand")
    g.do(("play", herc))
    assert ("heroic_sacrifice", False) in asked


def test_belle_stockpile_is_a_choice():
    g = make_game(p1_play=["11-158", "9-21"])
    asked = []
    real = g.decide
    g.decide = lambda p, kind, default, **info: asked.append(kind) or real(p, kind, default, **info)
    g.banish(find(g, 1, "9-21"))
    assert "winter_stockpile" in asked


def test_hades_answer_comes_from_the_opponent():
    g = make_game(p0_hand=["10-56"], p1_play=["9-21"])
    asked = []
    real = g.decide
    g.decide = lambda p, kind, default, **info: asked.append((p, kind)) or real(p, kind, default, **info)
    hades = find(g, 0, "10-56", "hand")
    g.do(("play", hades))
    assert (1, "hades_tuck") in asked


def _real_game():
    g = Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], [LookaheadPolicy(1), LookaheadPolicy(2)], seed=3, first=0)
    g.setup()
    return g


def test_scoring_copy_redeals_own_deck():
    g = _real_game()
    pol = g.policies[0]
    pol._hide_seed = 0.25
    h = pol._scoring_clone(g, 0)
    assert sorted(h.players[0].deck) == sorted(g.players[0].deck)
    assert h.players[0].deck != g.players[0].deck
    assert h.players[0].hand == g.players[0].hand
    # same decision, same re-deal for every candidate
    assert pol._scoring_clone(g, 0).players[0].deck == h.players[0].deck


def test_scoring_copy_peeks_only_when_asked_or_inside_rollouts():
    g = _real_game()
    pol = LookaheadPolicy(1, feat=["peek_draws"])
    pol._hide_seed = 0.25
    assert pol._scoring_clone(g, 0).players[0].deck == g.players[0].deck
    pol = g.policies[0]
    pol.simulating = True
    assert pol._scoring_clone(g, 0).players[0].deck == g.players[0].deck
