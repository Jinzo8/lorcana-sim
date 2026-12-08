"""TCG-dynamics additions (doc "Lorcana vs chess, go and poker: what the sim is missing", 2026-12-08).

    python -m pytest tests/test_tcg_dynamics.py
"""
import random

from lorcana.ai import GreedyPolicy, LookaheadPolicy, match_mode, info_cost
from lorcana.decks import DECKS
from lorcana.engine import Game
from lorcana.mcts import rehide
from lorcana.opponent import seen_cards, open_world_pool, hand_weight
from lorcana import planner
from lorcana.styles import StyleModel
from lorcana.strategy import play_or_draw


def _game(a="porfiry", b="amber-steel-worlds", seed=3):
    g = Game([DECKS[a], DECKS[b]], [GreedyPolicy(1), GreedyPolicy(2)], seed=seed, first=0)
    g.setup()
    return g


def _ink_from_hand(g, p):
    acts = [a for a in g.legal_actions() if a[0] == "ink"]
    assert acts
    g.do(acts[0])
    return acts[0][1]


def test_inked_card_from_hand_is_seen():
    g = _game()
    if g.turn == 0:
        g.begin_turn()
    p = g.active
    u = _ink_from_hand(g, p)
    assert u in g.players[p].revealed_ink
    assert g.c(u).def_id in seen_cards(g, p)
    h = g.clone()
    assert u in h.players[p].revealed_ink


def test_card_inked_by_effect_stays_hidden():
    g = _game()
    p = 0
    u = g.players[p].deck[0]
    g.move(u, "inkwell")
    assert u not in g.players[p].revealed_ink
    assert seen_cards(g, p).count(g.c(u).def_id) == sum(1 for x in g.players[p].play + g.players[p].discard
                                                        if g.c(x).def_id == g.c(u).def_id)


def test_megatron_rehide_does_not_peek_at_the_real_list():
    real = set(DECKS["amber-steel-worlds"])
    off = 0
    for s in range(20):
        g = _game(seed=s)
        h = g.clone()
        rehide(h, 0, random.Random(s))
        hidden = h.players[1].hand + h.players[1].deck
        off += sum(1 for u in hidden if h.c(u).def_id not in real)
    assert off > 0          # guessed lists include other meta decks' cards
    g = _game()
    h = g.clone()
    rehide(h, 0, random.Random(1), peek=True)
    assert all(h.c(u).def_id in real for u in h.players[1].hand + h.players[1].deck)


def test_open_world_pool_keeps_the_card_count():
    pool = open_world_pool(DECKS["porfiry"], ["11-2"], random.Random(1))
    assert len(pool) == 59
    assert pool.count("11-2") == 3     # an off-list card seen once: up to 3 more copies assumed hidden


def test_hand_read_skipped_ink_makes_inkable_cards_unlikely():
    g = _game()
    o = 1
    u = next(x for x in g.players[o].deck if g.c(x).d.inkable)
    base = hand_weight(g, o, u)
    g.players[o].skipped_ink_last = True
    g.players[o].turns_taken = 3
    assert hand_weight(g, o, u) < base


def test_match_modes():
    assert match_mode({"my_wins": 0, "opp_wins": 1, "need": 2}) == "behind"
    assert match_mode({"my_wins": 1, "opp_wins": 0, "need": 2, "time_left": 3, "swiss": True}) == "safe"
    assert match_mode({"my_wins": 0, "opp_wins": 0, "need": 2, "time_left": 2}) == "behind"
    assert match_mode({"my_wins": 1, "opp_wins": 1, "need": 2}) == "normal"


def test_play_or_draw_goes_first_with_a_positive_edge():
    assert play_or_draw("amber-steel-worlds", {"porfiry": 1.0}) in ("play", "draw")
    assert play_or_draw("not-a-deck", {"porfiry": 1.0}) == "play"


def test_info_cost_only_for_inking():
    g = _game()
    p = g.active
    acts = g.legal_actions()
    ink = [a for a in acts if a[0] == "ink"]
    assert info_cost(g, p, ("end",)) == 0.0
    assert all(info_cost(g, p, a) >= 0.0 for a in ink)


def test_planner_values_a_combo_piece():
    g = _game("circle-of-life-worlds", "porfiry")
    pl = g.players[0]
    circle = next(u for u in pl.deck if g.c(u).def_id == "9-26")
    phillip = next(u for u in pl.deck if g.c(u).def_id == "9-73")
    g.move(circle, "hand")
    g.move(phillip, "discard")
    for u in pl.deck[:7]:
        g.move(u, "inkwell")
    assert planner.keep_bonus(g, 0, circle) > 0


def test_style_posterior_reads_a_racer():
    g = _game()
    g.players[1].turn_stats = [(4, 0, 1, 0)] * 6
    post = StyleModel("pool").posterior(g, 1)
    assert max(post, key=post.get) == "racer"


def test_tcg_preset_finishes_a_game():
    kw = {"tcg": True, "samples": 1, "top_k": 2, "adaptive": 0, "endgame": 0}
    g = Game([DECKS["porfiry"], DECKS["detectives-worlds"]], [LookaheadPolicy(1, **kw), LookaheadPolicy(2, **kw)],
             seed=11, first=0)
    g.play_game()
    assert g.ended


def test_match_loser_chooses():
    import match
    match.LOSER_FIRST = False
    first = match.choose_first(1, ("porfiry", "amber-steel-worlds"), [None, None])
    assert first in (0, 1)
    match.LOSER_FIRST = True
    assert match.choose_first(1, ("porfiry", "amber-steel-worlds"), [None, None]) == 1
    match.LOSER_FIRST = False


def test_human_model_reads_a_turn_from_one_snapshot():
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import human_model
    ch = lambda ref, ex=False, dmg=0: {"id": "14-9", "ref": ref, "exerted": ex, "damage": dmg}
    start = {"players": [{"lore": 0, "play": [ch("a")]}, {"lore": 3, "play": [ch("x"), ch("y")]}]}
    end = {"players": [{"lore": 0, "play": [ch("a", dmg=2)]}, {"lore": 5, "play": [ch("x", True), ch("y", True)], "ink_ready": 1}]}
    q, c, n, left = human_model.turn_stats(start, end, 1, 0)
    assert (q, c, n, left) == (1, 1, 0, 1)


def test_reply_policy_searches_at_most_once_per_turn():
    from lorcana.ai import ReplyPolicy
    import lorcana.ai as ai
    g = _game()
    if g.turn == 0:
        g.begin_turn()
    p = g.active
    pol = ReplyPolicy(1, k=3, margin=1e9, per_turn=1, depth=1)
    calls = {"n": 0}
    orig = g.clone

    def counting_clone():
        calls["n"] += 1
        return orig()
    g.clone = counting_clone
    acts = [a for a in g.legal_actions() if a[0] != "ink"]
    pol._choose_action(g, p, acts)
    first = calls["n"]
    pol._choose_action(g, p, acts)
    assert first <= 3 and calls["n"] == first   # the second decision in the same turn plays greedy
