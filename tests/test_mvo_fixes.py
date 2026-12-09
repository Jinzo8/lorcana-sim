"""Fixes from the 2026-12-09 Megatron vs Optimus review (32 logged games, Amber/Steel vs Circle of Life,
Detectives vs Emerald/Amethyst RED).

    python -m pytest tests/test_mvo_fixes.py
"""
from lorcana.ai import GreedyPolicy
from lorcana.mcts import default_options
from lorcana.sanity import challenge_first
from tests.test_core_cards import make_game, find
from tests.test_new_decks import _to_discard


class Pick:
    """Records every choice; answers with the first option it finds in `want` (by card id), else options[0]."""
    def __init__(self, want=()):
        self.want, self.asked = list(want), []

    def choose(self, g, p, kind, options, info):
        self.asked.append(kind)
        for w in self.want:
            for u in options:
                if u is not None and g.c(u).def_id == w:
                    return u
        return options[0] if options else None

    def choose_action(self, g, p, actions):
        return ("end",)


def test_challenge_before_to_wither_a_flower():
    # as-col game 1 T8: Wither first, then Meilin challenged the undamaged Dale (Meilin died, Dale lived)
    g = make_game(p0_play=["13-16"], p0_hand=["13-101"], p1_play=["12-22"])
    dale = find(g, 1, "12-22")
    g.cards[dale].exerted = True
    wither = ("play", find(g, 0, "13-101", "hand"))
    acts = g.legal_actions()
    assert wither in acts
    c = challenge_first(g, 0, wither, acts)
    assert c is not None and c[0] == "challenge" and c[2] == dale
    g.do(c); g.state_check()
    g.do(wither); g.state_check()
    assert g.cards[dale].zone != "play"


def test_no_reorder_without_a_gain():
    # Dale already damaged: Wither alone banishes it, the challenge first only loses Meilin
    g = make_game(p0_play=["13-16"], p0_hand=["13-101"], p1_play=["12-22"])
    dale = find(g, 1, "12-22")
    g.cards[dale].exerted = True
    g.cards[dale].damage = 2
    wither = ("play", find(g, 0, "13-101", "hand"))
    assert challenge_first(g, 0, wither, g.legal_actions()) is None


def test_support_for_removal_is_followed_through():
    # det-red game 15 T8: Support went on an opposing character for Judy Always Vigilant, then the AI played
    # other cards. The committed line must banish it.
    from advisor.state import build_game
    from lorcana.test_support import _state
    pol = GreedyPolicy(3)
    g, _, _ = build_game(_state(["14-206", "10-7", "10-217", "14-9"]), [pol, GreedyPolicy(2)])
    nick = next(u for u in g.chars(0) if g.c(u).def_id == "14-RPH-5")
    g.do(("quest", nick))
    plan = pol._support_plan
    assert plan and plan["line"]
    target = plan["target"]
    for _ in range(6):
        if g.cards[target].zone != "play":
            break
        a = pol.choose_action(g, 0, g.legal_actions())
        assert a[0] != "end"
        g.do(a)
    assert g.cards[target].zone != "play"


def test_retro_device_choice_is_the_players():
    # Hades (5) and Aladdin (2) in play, Milo (7) and Tod (3) in hand: the player picks Aladdin -> Tod
    g = make_game(p0_play=["11-100", "10-56", "13-85"], p0_hand=["12-82", "13-81"])
    pol = Pick(want=["13-85", "13-81"])
    g.policies[0] = pol
    dev = find(g, 0, "11-100")
    g.do(next(a for a in g.legal_actions() if a[0] == "gen_ability" and a[1] == dev))
    assert "dino_banish" in pol.asked and "dino_play" in pol.asked
    assert g.cards[find(g, 0, "13-81")].zone == "play"          # Tod played
    assert g.cards[find(g, 0, "10-56")].zone == "play"          # Hades kept
    assert not any(g.c(u).def_id == "12-82" for u in g.players[0].play)   # Milo not played


def test_retro_device_optimus_still_takes_the_biggest_upgrade():
    g = make_game(p0_play=["11-100", "10-56", "13-85"], p0_hand=["12-82", "13-81"])
    dev = find(g, 0, "11-100")
    g.do(next(a for a in g.legal_actions() if a[0] == "gen_ability" and a[1] == dev))
    assert g.cards[find(g, 0, "12-82")].zone == "play"          # Hades -> Milo


def test_megatron_shuffle_away_default():
    # as-col game 11 T11: shuffling a 1-cost Mickey let them replay Lilo - Bundled Up (2) for free
    g = make_game(p0_play=["11-77"], p1_play=["14-23", "11-44"])
    _to_discard(g, 1, "11-195", 1)
    mickey, taran = find(g, 1, "14-23"), find(g, 1, "11-44")
    assert default_options(g, 0, "shuffle_away", [mickey, None]) == [None]
    assert default_options(g, 0, "shuffle_away", [mickey, taran, None]) == [taran]


def test_taran_chosen_player_up_to_two():
    g = make_game(p0_hand=["11-44"])
    _to_discard(g, 0, "13-81", 1)
    _to_discard(g, 1, "12-82", 1)
    _to_discard(g, 1, "13-85", 1)
    _to_discard(g, 1, "13-101", 1)
    g.do(("play", find(g, 0, "11-44", "hand")))
    left = sorted(g.c(u).def_id for u in g.players[1].discard)
    assert left == ["13-101"]                       # Milo and Aladdin to the bottom, the action stays
    assert [g.c(u).def_id for u in g.players[0].discard] == ["13-81"]
    # a player who wants only one card, from their own discard
    g = make_game(p0_hand=["11-44"])
    _to_discard(g, 0, "13-81", 2)
    _to_discard(g, 1, "12-82", 1)
    seen = []

    class OwnOne(Pick):
        def choose(self, g, p, kind, options, info):
            if kind != "cauldron":
                return super().choose(g, p, kind, options, info)
            seen.append(sorted({g.c(u).owner for u in options if u is not None}))
            return None if len(seen) > 1 else next(u for u in options if u is not None and g.c(u).owner == 0)
    g.policies[0] = OwnOne()
    g.do(("play", find(g, 0, "11-44", "hand")))
    assert seen == [[0, 1], [0]]                    # second pick only from the same player's discard
    assert len(g.players[0].discard) == 1 and len(g.players[1].discard) == 1
