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


def test_megatron_human_bias_off_by_default_and_bounded():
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
    assert MCTSPolicy(1)._human_bias(g, g.active, acts) == [0.0] * len(acts)
    pol = MCTSPolicy(1, human_prior=2.0)
    hb = pol._human_bias(g, g.active, acts)
    assert all(-pol.eps - 1e-9 <= b <= 0.0 for b in hb)
    assert all(b == 0.0 for a, b in zip(acts, hb) if a[0] == "ink")
    assert any(b < 0 for b in hb)
