"""Human-style options (2026-12-09): mull="human" keeps cards as often as duels.ink players do, and Megatron's
human_prior nudges near-ties toward the human move net's favourite."""
import random

from lorcana import duels_mulligan as DM
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import MCTSPolicy
from lorcana.ai import LookaheadPolicy, GreedyPolicy




def test_human_bottom_matches_people_keep_rate():
    deck = "circle-of-life-worlds"
    data = DM.load()[deck]
    cid = max(data, key=lambda c: data[c][1])          # the card seen most in openers
    want = DM.keep_prob(deck, cid, True)
    rng = random.Random(3)
    deck_ids = [cid] * 4 + [c for c in data if c != cid][:20] * 2
    hand = [cid] + [c for c in data if c != cid][:6]
    kept = sum(0 not in DM.human_bottom(hand, deck_ids, True, rng) for _ in range(2000))
    assert abs(kept / 2000 - want) < 0.05


def test_human_bottom_never_bottoms_seven():
    rng = random.Random(1)
    deck = "circle-of-life-worlds"
    data = DM.load()[deck]
    worst = sorted(data, key=lambda c: data[c][2] / max(1, data[c][1]))[:7]
    for _ in range(300):
        assert len(DM.human_bottom(worst, worst * 4, True, rng)) <= 6


def test_human_mulligan_runs_for_both_ais():
    for pol in (LookaheadPolicy(1, mull="human"), MCTSPolicy(1, mull="human")):
        g = Game([DECKS["circle-of-life-worlds"], DECKS["amber-steel-worlds"]], [pol, GreedyPolicy(2)], seed=5, first=0)
        g.draw(0, 7)
        hand = list(g.players[0].hand)
        back = pol.mulligan(g, 0, hand)
        assert set(back) <= set(hand) and len(back) < 7


def test_megatron_human_bias_off_when_zero_and_bounded():
    g = Game([DECKS["circle-of-life-worlds"], DECKS["amber-steel-worlds"]], [GreedyPolicy(1), GreedyPolicy(2)],
             seed=7, first=0)
    g.setup()
    for _ in range(3):       # a few turns in, so there are several non-ink moves
        g.begin_turn()
        inks = [a for a in g.legal_actions() if a[0] == "ink"]
        if inks:
            g.do(inks[0])
        if g.turn < 3:
            g.do(("end",))
    acts = g.legal_actions()
    assert MCTSPolicy(1, human_prior=0)._human_bias(g, g.active, acts) == [0.0] * len(acts)
    pol = MCTSPolicy(1, human_prior=2.0)
    hb = pol._human_bias(g, g.active, acts)
    assert all(-pol.human_cap * pol.eps - 1e-9 <= b <= 0.0 for b in hb)
    assert any(b < 0 for b in hb)


def test_ink_when_table():
    from lorcana.ink_when import p_ink
    assert p_ink(3, 6) > 0.85 and p_ink(8, 1) < 0.2      # early with a full hand: ink; late with 1 card: keep it
    assert p_ink(7, 4) > p_ink(7, 2)


def test_megatron_ink_nudge_follows_people():
    """With the human prior, ink moves are nudged by how often people ink (no longer always 0)."""
    from lorcana.ink_when import p_ink
    g = Game([DECKS["circle-of-life-worlds"], DECKS["amber-steel-worlds"]], [GreedyPolicy(1), GreedyPolicy(2)],
             seed=7, first=0)
    g.setup()
    g.begin_turn()
    acts = g.legal_actions()
    pol = MCTSPolicy(1, human_prior=2.0)
    p = g.active
    pl = g.players[p]
    hb = pol._human_bias(g, p, acts)
    ink_b = [b for a, b in zip(acts, hb) if a[0] == "ink"]
    end_b = [b for a, b in zip(acts, hb) if a[0] == "end"]
    assert p_ink(len(pl.inkwell), len(pl.hand)) > 0.5
    assert all(b == 0.0 for b in ink_b) and end_b and end_b[0] < 0


def test_order_free_and_play_first():
    from lorcana.sanity import order_free, play_before_challenge
    g = Game([DECKS["amber-steel-worlds"], DECKS["detectives-worlds"]], [GreedyPolicy(1), GreedyPolicy(2)],
             seed=11, first=0)
    g.setup()
    found = False
    for _ in range(14):
        g.begin_turn()
        acts = g.legal_actions()
        inks = [a for a in acts if a[0] == "ink"]
        if inks:
            g.do(inks[0])
            acts = g.legal_actions()
        chals = [a for a in acts if a[0] == "challenge"]
        plays = [a for a in acts if a[0] == "play"]
        if chals and plays:
            b = play_before_challenge(g, g.active, chals[0], acts, lambda a: True)
            if b is not None:
                assert b[0] == "play" and order_free(g, g.active, b, chals[0])
                found = True
                break
        for a in plays[:2]:
            if a in g.legal_actions():
                g.do(a)
        g.end_turn()
        if g.ended:
            break
    assert play_before_challenge(g, 0, ("end",), [], lambda a: True) is None


def test_quest_home_model_and_nudge():
    from lorcana.quest_home import features, p_quest, nudge
    me = {"lore": 2, "strength": 2, "willpower": 3, "damage": 0, "evasive": False, "bodyguard": False}
    weak = dict(me, lore=1)
    opp = [{"lore": 1, "strength": 4, "willpower": 4, "damage": 0, "evasive": False, "bodyguard": False,
            "exerted": False, "alert": False}]
    hi = p_quest(features(me, 2, [], 5, 5, 5))
    lo = p_quest(features(weak, 2, opp * 3, 5, 5, 5))
    assert 0 < lo < hi < 1
    assert nudge(0.8, 4, 1.0, 2) == 0.0 and -2.0 <= nudge(0.2, 4, 1.0, 2) < 0
