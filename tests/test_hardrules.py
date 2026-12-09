"""Hard rules (lorcana/hardrules.py): both AIs never miss on-board lethal and never miss a challenge line that
keeps the opponent below 20 lore (Hayden, 2026-12-08)."""
import pytest
from lorcana.ai import LookaheadPolicy
from lorcana.engine import GameOver
from lorcana.hardrules import lethal_defense, lethal_quest, opp_threat
from lorcana.mcts import MCTSPolicy
from tests.test_core_cards import make_game, find

FANG, GASTON, NICK, HIGGINS, STITCH, MICKEY, POOCH = "11-10", "13-15", "14-RPH-5", "10-5", "13-180", "12-26", "9-21"
AIS = {"optimus": lambda s: LookaheadPolicy(s), "megatron": lambda s: MCTSPolicy(s, iters=40)}
SEEDS = range(1, 6)


def play_turn(g, pol):
    g.policies = [pol, g.policies[1]]
    try:
        for _ in range(60):
            a = pol.choose_action(g, 0, g.legal_actions())
            if a[0] == "end":
                break
            g.do(a)
            g.state_check()
    except GameOver:
        pass


def lethal_board():
    """P0 at 17 with 3 lore of ready questers; a juicy free kill (exerted Higgins) is also on offer."""
    g = make_game(p0_play=[GASTON, FANG], p1_play=[HIGGINS])
    g.players[0].lore = 17
    g.cards[find(g, 1, HIGGINS)].exerted = True
    return g


def defense_board():
    """P1 at 17 with Mickey (2 lore, exerted) and Stitch (1): 20 next turn. Gaston kills Mickey for free."""
    g = make_game(p0_play=[GASTON, HIGGINS, POOCH], p1_play=[MICKEY, STITCH])
    g.players[0].lore, g.players[1].lore = 12, 17
    g.cards[find(g, 1, MICKEY)].exerted = True
    return g


def combined_board():
    """P1 at 18 with Fangmeyer (4/4, 2 lore, exerted): only Higgins (2) and Nick (3) together can banish it."""
    g = make_game(p0_play=[HIGGINS, NICK], p1_play=[FANG])
    g.players[0].lore, g.players[1].lore = 5, 18
    g.cards[find(g, 1, FANG)].exerted = True
    return g


def test_lethal_quest_found():
    g = lethal_board()
    a = lethal_quest(g, 0, g.legal_actions())
    assert a is not None and a[0] == "quest"


def test_no_lethal_no_override():
    g = lethal_board()
    g.players[0].lore = 16
    assert lethal_quest(g, 0, g.legal_actions()) is None


@pytest.mark.parametrize("ai", AIS)
def test_ai_takes_lethal(ai):
    for s in SEEDS:
        g = lethal_board()
        play_turn(g, AIS[ai](s))
        assert g.ended and g.winner == 0, s


@pytest.mark.parametrize("make", [defense_board, combined_board])
def test_defense_plan_found(make):
    g = make()
    assert opp_threat(g, 0) >= 20
    a = lethal_defense(g, 0, g.legal_actions())
    assert a is not None and a[0] == "challenge"


@pytest.mark.parametrize("ai", AIS)
@pytest.mark.parametrize("make", [defense_board, combined_board])
def test_ai_stops_opponent_lethal(ai, make):
    for s in SEEDS:
        g = make()
        play_turn(g, AIS[ai](s))
        assert opp_threat(g, 0) < 20, s


def test_no_defense_when_not_threatened():
    g = defense_board()
    g.players[1].lore = 10
    assert lethal_defense(g, 0, g.legal_actions()) is None


# Positions from the 2026-12-08 review games (results/mvo-logic/logs), where the AIs got it wrong before.
DCI, TDO, PRISCILLA, MILO, MAX, ANGEL = "14-PD1-13", "14-14", "14-148", "12-82", "9-77", "11-25"


def g002_t18():
    """Megatron quested with all 6 to 18 while Optimus (17) had Mickey + Stitch for exactly 20; lost."""
    g = make_game(p0_play=[HIGGINS, HIGGINS, DCI, GASTON, NICK, TDO], p1_play=[MICKEY, STITCH])
    g.players[0].lore, g.players[1].lore = 12, 17
    g.cards[find(g, 1, MICKEY)].exerted = True
    return g


def g036_t19():
    """Megatron at 15 with Angel (1), Milo (3), Max (2) ready: lethal, but Milo challenged Fangmeyer instead."""
    g = make_game(p0_play=[ANGEL, MILO, MAX], p1_play=[FANG, FANG, NICK])
    g.players[0].lore, g.players[1].lore = 15, 4
    g.cards[find(g, 1, FANG)].exerted = True
    g.cards[find(g, 1, FANG)].damage = 3
    return g


@pytest.mark.parametrize("ai", AIS)
def test_review_position_g002(ai):
    for s in SEEDS:
        g = g002_t18()
        play_turn(g, AIS[ai](s))
        assert opp_threat(g, 0) < 20, s


@pytest.mark.parametrize("ai", AIS)
def test_review_position_g036(ai):
    for s in SEEDS:
        g = g036_t19()
        play_turn(g, AIS[ai](s))
        assert g.ended and g.winner == 0, s


def test_lethal_defense_counts_end_of_turn_lore():
    """Elinor - Renowned Diplomat gains 1 lore at the end of a turn with 3+ exerted characters: 16 + 3 quests + 1 = 20.
    The plain sum (19) said no defense was needed (seen in a logged game, 2026-12-09)."""
    from lorcana.hardrules import sim_threat
    g = make_game(p0_play=[FANG], p1_play=["12-86", HIGGINS, POOCH], ink=(5, 0))
    g.players[0].lore, g.players[1].lore = 5, 16
    for u in g.chars(1):
        g.cards[u].exerted = True
    assert opp_threat(g, 0) == 19 and sim_threat(g, 0) == 20
    a = lethal_defense(g, 0, g.legal_actions())
    assert a is not None and a[0] == "challenge"


@pytest.mark.parametrize("make", [defense_board, combined_board])
def test_defense_only_starts_with_an_allowed_move(make):
    # the caller prunes moves that do nothing (sanity.wasted_challenge) before asking; the plan must not bring one
    # back (2026-12-09: a 0-strength Pluto challenged Lilo & Stitch, Resist 1, dealt 0 and died)
    g = make()
    legal = g.legal_actions()
    first = lethal_defense(g, 0, legal)
    assert first is not None
    rest = [a for a in legal if a != first]
    again = lethal_defense(g, 0, rest)
    assert again is None or again in rest
    assert lethal_defense(g, 0, [a for a in legal if a[0] != "challenge"]) is None or \
        lethal_defense(g, 0, [a for a in legal if a[0] != "challenge"])[0] != "challenge"
