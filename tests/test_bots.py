"""lorcana/bots.py: the named human-like bots (CODY, MOOO, MATT, ZACH) and tools/bot_league.py."""
import os
import sys

import h2h_all as H
from lorcana.ai import HumanPolicy, LookaheadPolicy
from lorcana.bots import BOTS, bot_config

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import bot_league  # noqa: E402


def test_bots_resolve_by_name_in_any_case():
    assert set(BOTS) == {"cody", "mooo", "matt", "zach", "starscreen", "kriston", "kriston-lite", "kriston-v1", "kriston-lite-v1"}
    assert H.config("CODY") == bot_config("cody")
    assert isinstance(H.make(H.config("Mooo"), 1), HumanPolicy)
    assert isinstance(H.make(H.config("zach"), 1), LookaheadPolicy)
    assert H.ai_name("matt") == "MATT"
    assert bot_config("nobody") is None


def test_starscreen_is_zach_plus_principles():
    # STARSCREEN is the ZACH of 2026-12-09 (2 candidates, no fund term), the same search as KRISTON v1; ZACH has
    # moved on since (3 candidates, 2 extra turns, fund 1)
    z, s, k = bot_config("zach"), bot_config("starscreen"), bot_config("kriston-v1")
    assert s["kw"] == {kk: v for kk, v in k["kw"].items() if kk != "principles"} and "w" not in z
    pol = H.make(s, 1)
    assert isinstance(pol, LookaheadPolicy) and pol.w["p_threat"] > 0 and pol.w["p_flip"] > 0
    assert not H.make(z, 1).w.get("p_threat")


def test_bot_config_is_a_copy():
    c = bot_config("matt")
    c["kw"]["bias"]["quest"] = 99
    assert BOTS["matt"]["kw"]["bias"]["quest"] != 99


def test_bias_shifts_the_choice():
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    p = HumanPolicy(1, bias={"quest": 50.0})
    picks = []
    orig = p._choose_action

    def spy(g, seat, actions):
        a = orig(g, seat, actions)
        if any(x[0] == "quest" for x in actions) and not any(x[0] == "ink" for x in actions):
            picks.append(a[0])
        return a
    p._choose_action = spy
    Game([DECKS["porfiry"], DECKS["porfiry"]], [p, HumanPolicy(2)], seed=1, first=0).play_game()
    assert picks and all(k == "quest" for k in picks)


def test_league_plays_and_reports():
    js = bot_league.jobs(["cody", "mooo"], 4, 1, ["porfiry"])
    games = [bot_league.play(j) for j in js]
    assert len(games) == 4 and all(sorted(r["bots"]) == ["cody", "mooo"] for r in games)
    out = bot_league.report(games, ["cody", "mooo"])
    assert "Realism vs real players" in out and "CODY" in out and "MOOO" in out


def test_tournament_crowns_a_bot():
    import bot_tournament as T
    pool = ["porfiry", "amber-steel-worlds", "detectives-worlds", "emerald-ruby-worlds"]
    seeds, decks, rounds, champ, runner, log = T.run(["cody", "mooo", "matt", "zach"], pool, 1, 3)
    assert champ in seeds and runner in seeds and champ != runner
    assert len(rounds) in (6, 7) and all(m["score"][0] != m["score"][1] for m in log)


def test_guard_takes_the_winning_quest():
    """The human model alone sometimes ends the turn on 19 lore with a winning quest up (seed-60000 audit)."""
    from tests.test_hardrules import lethal_board
    for name in ("cody", "mooo", "matt"):
        g = lethal_board()
        pol = H.make(H.config(name), 1)
        assert pol.choose_action(g, 0, g.legal_actions())[0] == "quest", name


def test_trade_reads_challenge_outcomes():
    """+trade for a challenge that banishes and survives, -2 * trade for one that dies and banishes nothing."""
    from tests.test_core_cards import make_game, find
    GASTON, HIGGINS = "13-15", "10-5"
    g = make_game(p0_play=[GASTON, HIGGINS], p1_play=[HIGGINS, GASTON])
    pol = HumanPolicy(1, trade=2.0)
    big, small = find(g, 0, GASTON), find(g, 0, HIGGINS)
    their_big, their_small = find(g, 1, GASTON), find(g, 1, HIGGINS)
    clean = pol._trade_logit(g, ("challenge", big, their_small))
    bad = pol._trade_logit(g, ("challenge", small, their_big))
    assert clean == 2.0 and bad == -4.0
    assert pol._trade_logit(g, ("quest", big)) == 0.0


def test_agreement_is_tracked():
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    p = H.make(H.config("mooo"), 1)
    Game([DECKS["porfiry"], DECKS["amber-steel-worlds"]], [p, HumanPolicy(2)], seed=3, first=0).play_game()
    assert p.agree[1] > 10 and 0.4 < p.agree[0] / p.agree[1] < 1.0
