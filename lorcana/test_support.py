"""Support can go on an opposing character to set up strength-based removal: python -m pytest lorcana/test_support.py"""
from advisor.state import build_game
from lorcana.ai import GreedyPolicy, LookaheadPolicy


def _state(hand, opp_play=("14-171", "14-178")):
    # from a real duels.ink game: our turn, Nick Wilde - Providing Backup and Judy Hopps - Helpful Officer
    # ready; the opponent has Flash (3 str) and Woolter & Jesse (4 str)
    return {"me": 0, "active": 0, "first": 1, "turn": 6, "phase": "main",
            "players": [{"lore": 0, "inked": False, "hand": list(hand), "deck_count": 40,
                         "inkwell_count": 2, "ink_ready": 2,
                         "play": [{"id": "14-9", "dry": True}, {"id": "14-RPH-5", "dry": True}]},
                        {"lore": 0, "inked": False, "hand_count": 3, "deck_count": 40, "inkwell_count": 3,
                         "ink_ready": 0, "play": [{"id": x, "dry": True} for x in opp_play]}]}


def _support_pick(hand, feat=()):
    pol = GreedyPolicy(1, feat=feat)
    g, _, _ = build_game(_state(hand), [pol, GreedyPolicy(2)])
    nick = next(u for u in g.chars(0) if g.c(u).def_id == "14-RPH-5")
    opts = [u for u in g.all_chars() if u != nick]
    pick = pol.choose(g, 0, "support", opts, {"amount": g.strength(nick), "may": True})
    return g, pick


def test_buffs_opponent_when_judy_can_banish_it():
    # ink a card, play Eilonwy (1), shift Judy Always Vigilant (2): 2 characters played -> GOT YOU NOW
    g, pick = _support_pick(["14-206", "10-7", "10-217", "14-9"])
    assert pick is not None and g.c(pick).owner == 1


def test_no_opponent_buff_without_removal():
    g, pick = _support_pick(["10-7", "10-217", "14-9"])
    assert pick is None or g.c(pick).owner == 0


def test_old_behaviour_flag():
    g, pick = _support_pick(["14-206", "10-7", "10-217", "14-9"], feat=("no_opp_support",))
    assert pick is None or g.c(pick).owner == 0


def test_line_banishes_with_support_on_opponent():
    # quest Nick (Support goes on an opposing character), play Eilonwy, shift Judy Always Vigilant
    pol = GreedyPolicy(3)
    g, _, _ = build_game(_state(["14-206", "10-7", "10-217", "14-9"]), [pol, GreedyPolicy(2)])
    hand = {g.c(u).def_id: u for u in g.players[0].hand}
    mine = {g.c(u).def_id: u for u in g.chars(0)}
    before = len(g.chars(1))
    g.do(("ink", hand["10-217"]))
    g.do(("quest", mine["14-RPH-5"]))
    assert any(g.strength(u) >= 5 for u in g.chars(1))
    g.do(("play", hand["10-7"]))
    g.do(("shift", hand["14-206"], mine["14-9"]))
    assert len(g.chars(1)) == before - 1
