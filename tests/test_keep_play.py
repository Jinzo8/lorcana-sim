"""Inking: don't ink the only character we can play this turn (2026-12-09 audit: Detectives on turn 3 with 2 ink inked
Judy Hopps - Helpful Officer and played nothing; 23 of 630 logged turns inked a playable character and left the ink unspent)."""
from lorcana.ai import GreedyPolicy
from tests.test_core_cards import make_game

# the turn 3 hand from the logged game: Judy Helpful Officer (1), Belle (4), Nick Toy Drive (4), Elisa (4), Priscilla (3), Fangmeyer (5)
JUDY1, BELLE, NICK4, ELISA, PRISCILLA, FANG = "14-9", "11-158", "14-14", "14-16", "14-148", "11-10"


def _ink_pick(feat=()):
    g = make_game(p0_hand=[JUDY1, BELLE, NICK4, ELISA, PRISCILLA, FANG], ink=(1, 1))
    pol = GreedyPolicy(1, feat=feat)
    g.policies = [pol, GreedyPolicy(2)]
    inks = [a for a in g.legal_actions() if a[0] == "ink"]
    a = pol.choose_ink(g, 0, inks, g.legal_actions())
    return g.c(a[1]).def_id if a[0] == "ink" else None


def test_keeps_the_one_drop():
    assert _ink_pick() != JUDY1


def test_old_behaviour_inks_it():
    assert _ink_pick(feat=("no_keep_play",)) == JUDY1
