"""Search over effect decisions (roadmap step 8, GreedyPolicy feature "search_targets")."""
from lorcana import ai
from lorcana.scenario import Scenario

GOOFY = "2-180"     # Goofy - Knight for a Day: 10 willpower, vanilla
SMALL = "10-5"      # Higgins - Undercover Officer: 2 willpower, 1 lore, vanilla
CANNONS = "9-200"   # Fire the Cannons!: deal 2 damage to chosen character


def _fire(feat):
    s = Scenario(p0_hand=[CANNONS], p1_play=[GOOFY, SMALL], ink=(10, 7))
    s.g.policies[0].feat = feat
    s.play(CANNONS)
    return s


def test_search_finds_the_kill(monkeypatch):
    seen = []
    orig = ai.GreedyPolicy._search_decision

    def spy(self, *a, **k):
        r = orig(self, *a, **k)
        seen.append(r)
        return r
    monkeypatch.setattr(ai.GreedyPolicy, "_search_decision", spy)
    s = _fire(("search_targets",))
    assert seen and seen[0] is not ai._NO_SEARCH
    assert s.zone(SMALL, 1) == "discard"
    assert s.damage(GOOFY, 1) == 0


def test_search_leaves_game_untouched_when_off():
    s = _fire(())
    # whatever the hand-written handler picks, the effect resolved exactly once
    dmg = s.damage(GOOFY, 1) if s.zone(GOOFY, 1) == "play" else 0
    assert (s.zone(SMALL, 1) == "discard") != (dmg == 2)


def test_answer_policy_answers_once():
    a = ai._Answer(7)
    assert isinstance(a, ai._QuickPolicy) and a.answer_u == 7 and not a.used


def test_ir_features_cover_unseen_cards():
    from lorcana import encode, ir
    s = Scenario(p0_hand=["9-35"], p1_play=[GOOFY], ink=(10, 7))
    v = encode.ir_dense(s.g, 0)
    assert len(v) == encode.n_ir()
    assert v[ir.TAGS.index("engine")] > 0          # The Queen - Wicked and Vain in hand draws every turn
    assert sum(v[2 * len(ir.TAGS):]) == 0           # vanilla Goofy: no tags


def test_may_rollout_feature_runs():
    from lorcana.engine import Game
    from lorcana.decks import DECKS
    names = list(DECKS)
    pols = [ai.LookaheadPolicy(1, feat=("may_rollout", "search_targets")), ai.LookaheadPolicy(2)]
    g = Game([DECKS[names[0]], DECKS[names[1]]], pols, seed=3)
    g.play_game()
    assert g.ended
