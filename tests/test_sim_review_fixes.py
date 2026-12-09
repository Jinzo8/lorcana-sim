"""Rules fixes from the 2026-12-09 review of logged sim games (one game per pairing of the 8 decks).

    python -m pytest tests/test_sim_review_fixes.py
"""
from advisor.state import build_game
from lorcana.ai import GreedyPolicy


class Pick(GreedyPolicy):
    """Greedy, except for the choice kinds given in `answers` (a function of the options)."""

    def __init__(self, seed=1, **answers):
        super().__init__(seed)
        self.answers = answers

    def choose(self, g, p, kind, options, info=None):
        if kind in self.answers:
            return self.answers[kind](g, options)
        return super().choose(g, p, kind, options, info or {})


def game(p0=(), p1=(), hand0=(), ink0=10, disc1=(), deck0=None, pols=None):
    ent = lambda x: {"id": x, "dry": True} if isinstance(x, str) else x
    st = {"me": 0, "active": 0, "first": 0, "turn": 6, "phase": "main",
          "players": [{"lore": 0, "hand": list(hand0), "deck_count": 30, "inkwell_count": ink0, "ink_ready": ink0,
                       "play": [ent(x) for x in p0], **({"deck": deck0} if deck0 else {})},
                      {"lore": 0, "hand": [], "hand_count": 3, "deck_count": 30, "inkwell_count": 5,
                       "play": [ent(x) for x in p1], "discard": list(disc1)}]}
    g, _, _ = build_game(st, pols or [GreedyPolicy(1), GreedyPolicy(2)])
    return g


def one(g, p, cid, zone="play"):
    return next(u for u in getattr(g.players[p], zone) if g.c(u).def_id == cid)


def names(g, p, zone):
    return sorted(g.name(u) for u in getattr(g.players[p], zone))


def test_judy_on_the_case_inks_an_item_with_another_detective():
    g = game(p0=["10-5"], hand0=["10-137"], p1=["14-132"])     # Higgins (Detective); they have Rivera Family Photo
    ink = len(g.players[1].inkwell)
    g.do(("play", one(g, 0, "10-137", "hand")))
    assert not g.players[1].play
    assert len(g.players[1].inkwell) == ink + 1


def test_judy_on_the_case_needs_another_detective():
    g = game(hand0=["10-137"], p1=["14-132"])
    g.do(("play", one(g, 0, "10-137", "hand")))
    assert names(g, 1, "play") == ["Rivera Family Photo"]


def test_aladdin_pays_1_to_banish_an_item():
    g = game(hand0=["13-85"], p1=["10-66"], ink0=3)            # Junior Woodchuck Guidebook
    g.do(("play", one(g, 0, "13-85", "hand")))
    assert names(g, 1, "discard") == ["Junior Woodchuck Guidebook"]
    assert g.ink_available(0) == 0


def test_aladdin_and_genie_draws_nothing_if_no_cards_go_to_the_bottom():
    g = game(p0=["13-85"], hand0=["13-59", "9-96"], deck0=["13-81"] * 5)
    g.do(("shift", one(g, 0, "13-59", "hand"), one(g, 0, "13-85")))
    assert names(g, 0, "hand") == ["Improvise"]


def test_bounced_shifted_character_returns_with_its_stack():
    bounce = lambda g, opts: next(u for u in opts if g.c(u).owner == 1)
    pols = [Pick(1, bounce=bounce), GreedyPolicy(2)]
    g = game(hand0=["12-82", "9-96"], p1=[{"id": "14-206", "under": ["14-9"]}], pols=pols)   # Milo bounces Judy
    g.players[1].hand.clear()
    g.do(("play", one(g, 0, "12-82", "hand")))
    assert names(g, 1, "hand") == ["Judy Hopps - Always Vigilant", "Judy Hopps - Helpful Officer"]
    assert not g.players[1].discard


def test_shuffled_shifted_character_takes_its_stack_into_the_deck():
    pols = [Pick(1, shuffle_away=lambda g, opts: opts[0]), GreedyPolicy(2)]
    g = game(hand0=["11-77"], p1=[{"id": "12-60", "under": ["12-62"]}], pols=pols)            # Chernabog
    luisa = one(g, 1, "12-60")
    base = g.c(luisa).under[0]
    g.do(("play", one(g, 0, "11-77", "hand")))
    assert g.c(luisa).zone == "deck" and g.c(base).zone == "deck"
    assert not g.players[1].play                               # nothing in their discard to play back


def test_lilo_bundled_up_prevents_damage_counters_on_opponents_turn():
    g = game(hand0=["10-97"], p1=["11-195", "13-180"])         # Malicious, Mean, and Scary
    g.do(("play", one(g, 0, "10-97", "hand")))
    lilo, stitch = one(g, 1, "11-195"), one(g, 1, "13-180")
    assert g.c(lilo).damage == 0 and g.c(stitch).damage == 1


# ---- round 2 (2026-12-09): decks built from S14 cards no benchmark deck plays

def _shifts(g):
    return [a for a in g.legal_actions() if a[0] == "shift"]


def test_duo_shift_needs_a_mickey_and_a_minnie():
    g = game(p0=["12-26"], hand0=["13-99"], ink0=0)            # only a Mickey: Duo Shift can't be used
    assert _shifts(g) == []


def test_duo_shift_onto_both_takes_their_state():
    g = game(p0=[{"id": "12-26", "damage": 1}, {"id": "9-5", "exerted": True, "damage": 1}], hand0=["13-99"], ink0=0)
    (act,) = _shifts(g)
    g.do(act)
    duo = one(g, 0, "13-99")
    c = g.c(duo)
    assert names(g, 0, "play") == ["Mickey Mouse & Minnie Mouse - Adventuring Duo"]
    assert len(c.under) == 2 and c.exerted and c.damage == 2


def test_combo_shift_onto_one_or_both():
    g = game(p0=["13-24", "13-19"], hand0=["13-29"])           # Sulley and Boo in play: Sulley & Boo
    assert sorted(len(a) for a in _shifts(g)) == [3, 3, 4]     # onto Sulley, onto Boo, onto both


def test_optimus_handles_cards_outside_its_policy_net_vocabulary(monkeypatch):
    # a deck added to DECKS grows encode.vocab(); the saved human policy net must keep its own card indexes
    from lorcana import encode as E
    from lorcana.ai import LookaheadPolicy
    v = dict(E.vocab())
    for cid in ("14-56", "10-183", "14-38", "11-197", "14-187", "13-156"):
        v.setdefault(cid, len(v) + 1)
    monkeypatch.setattr(E, "_VOCAB", v)
    pols = [LookaheadPolicy(1), GreedyPolicy(2)]
    g = game(p0=["14-56", "10-183"], hand0=["14-38", "11-197", "14-187"], p1=["13-156"], pols=pols)
    act = pols[0].choose_action(g, 0, g.legal_actions())
    assert act in g.legal_actions()
