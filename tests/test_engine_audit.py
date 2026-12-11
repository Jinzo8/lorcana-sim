"""Engine and card rulings found by the 2026-12-10 logic audit (results/engine-audit/README.md). The same cases run
on the Rust engine in rust/tests/rules.rs."""
from lorcana import abilities as A
from lorcana.cards import CARDS
from lorcana.sanity import cares_about_plays, prune
from tests.test_core_cards import make_game, find

DALE, LUISA, THOMAS, MOWGLI = "12-22", "12-62", "11-1", "10-19"
WITHER, MEILIN, LENNY, JUDY, MILO, MICKEY = "13-101", "13-16", "12-79", "14-9", "12-82", "14-23"


def test_dale_deals_willpower_without_challenger():
    g = make_game(p0_play=[LUISA], p1_play=[THOMAS])
    luisa, thomas = find(g, 0, LUISA), find(g, 1, THOMAS)
    g.c(thomas).exerted = True
    assert A.challenge_damage(g, luisa, challenging=True) == 2      # strength 0, Challenger +2
    g = make_game(p0_play=[LUISA, DALE], p1_play=[THOMAS])
    luisa, thomas = find(g, 0, LUISA), find(g, 1, THOMAS)
    g.c(thomas).exerted = True
    assert A.challenge_damage(g, luisa, challenging=True) == 3      # willpower 3; Challenger is a strength bonus
    g.do(("challenge", luisa, thomas))
    assert g.c(thomas).damage == 3


def test_mowgli_reveals_the_hand():
    g = make_game(p0_hand=[MOWGLI], p1_hand=[THOMAS, THOMAS, THOMAS])
    hand = list(g.players[1].hand)
    assert not g.players[1].known_hand
    g.do(("play", find(g, 0, MOWGLI, "hand")))
    assert len(g.players[1].hand) == 3 and set(hand) <= g.players[1].known_hand


def test_play_counts_are_read_from_the_text():
    low = lambda i: CARDS[i].text.lower()
    assert not cares_about_plays(low(MEILIN))       # an on-play text that mentions a song
    assert not cares_about_plays(low("14-14"))      # "played 2 or more characters"
    assert not cares_about_plays(low("10-17"))      # Ariel's song trigger is resolved by the trial, not exempted
    assert cares_about_plays("its own reward {e} — if you've played 2 or more cards this turn, gain 1 lore.", False)
    rush = "electric move if you've played a song this turn, this character gains rush this turn."
    assert cares_about_plays(rush) and not cares_about_plays(rush, False)


def test_action_with_no_effect_is_pruned_next_to_meilin():
    g = make_game(p0_play=[MEILIN], p0_hand=[WITHER], p1_play=[THOMAS])
    play = ("play", find(g, 0, WITHER, "hand"))
    acts = g.legal_actions()
    assert play in acts and play not in prune(g, 0, acts)
    # Lenny readies when an action is played: with him exerted the play does something, so it stays
    g = make_game(p0_play=[MEILIN, LENNY], p0_hand=[WITHER], p1_play=[THOMAS])
    play = ("play", find(g, 0, WITHER, "hand"))
    assert play not in prune(g, 0, g.legal_actions())
    g.c(find(g, 0, LENNY)).exerted = True
    assert play in prune(g, 0, g.legal_actions())


def test_judy_cannot_heal_an_opposing_ward_character():
    g = make_game(p0_hand=[JUDY], p1_play=[MILO])
    milo = find(g, 1, MILO)
    g.c(milo).damage = 2
    seen = []
    ask = g.ask
    g.ask = lambda p, kind, opts, **info: (seen.append((kind, list(opts))), ask(p, kind, opts, **info))[1]
    g.do(("play", find(g, 0, JUDY, "hand")))
    assert all(milo not in opts for kind, opts in seen if kind == "heal")
    assert g.c(milo).damage == 2


def test_hot_dog_gives_both_players_a_drop():
    g = make_game(p0_play=[MICKEY])
    g.c(find(g, 0, MICKEY)).exerted = True
    g.end_turn()
    assert (g.players[0].ink_drops, g.players[1].ink_drops) == (1, 1)


def test_damage_goes_where_resist_does_not_soak_it():
    flash, fire = "14-171", "9-P3-8"     # Flash 3/2 Resist +1; Strength of a Raging Fire: 1 damage per character
    g = make_game(p0_play=[THOMAS], p0_hand=[fire], p1_play=[flash, THOMAS])
    g.do(("play", find(g, 0, fire, "hand")))
    assert (g.c(find(g, 1, flash)).damage, g.c(find(g, 1, THOMAS)).damage) == (0, 1)


def test_damage_skips_lilos_extra_layers():
    from lorcana.abilities import shielded
    lilo, fire = "11-195", "9-P3-8"      # Lilo - Bundled Up: takes no damage the first time each opposing turn
    g = make_game(p0_play=[THOMAS], p0_hand=[fire], p1_play=[lilo, THOMAS])
    assert shielded(g, find(g, 1, lilo)) and not shielded(g, find(g, 1, THOMAS))
    g.do(("play", find(g, 0, fire, "hand")))
    assert (g.c(find(g, 1, lilo)).damage, g.c(find(g, 1, THOMAS)).damage) == (0, 1)
    assert shielded(g, find(g, 1, lilo))


def test_own_banish_abilities_are_pinned():
    """Every "whenever one of your characters is banished" ability, with whether its printed text also covers the
    card itself. A new card fails here and gets read by a person (the engine decides it from the ability text)."""
    from lorcana.cards import CARDS
    from lorcana.generic import abil, sees_own_banish
    got = sorted((cid, sees_own_banish(ab)) for cid in CARDS for a in [abil(cid)] if a is not None
                 for ab in a.by_trigger.get("your_banished", ()))
    assert got == sorted([("10-116", True), ("11-158", True), ("12-119", False), ("3-78", False), ("5-100", True),
                          ("7-12", False), ("7-27", False), ("8-194", False), ("8-22", True)])


def test_thunderbolt_gives_deities_challenger():
    bolt, hermes = "10-197", "10-112"    # He Hurled His Thunderbolt; Hermes is a Deity
    g = make_game(p0_play=[MILO, hermes, THOMAS], p0_hand=[bolt], p1_play=[hermes, THOMAS])   # Milo takes the 4
    theirs = find(g, 1, hermes)
    g.do(("play", find(g, 0, bolt, "hand")))
    assert g.c(find(g, 0, hermes)).tmp.get("challenger", 0) == 2
    assert g.c(find(g, 0, THOMAS)).tmp.get("challenger", 0) == 0
    assert g.c(theirs).tmp.get("challenger", 0) == 0


def test_hand_written_cards_match_the_printed_data():
    """The hand-written cards carry their numbers and keywords in code (lorcana/cards.py), not from the card file:
    each must agree with the printed card in lorcana/data/core_cards.json."""
    import json
    import os
    path = os.path.join(os.path.dirname(__file__), "..", "lorcana", "data", "core_cards.json")
    printed = {}
    for c in json.load(open(path, encoding="utf-8"))["cards"]:
        for cid in [c["id"]] + c.get("alt", []):
            printed.setdefault(cid, c)
    checked, wrong = 0, []
    for cid, d in CARDS.items():
        c = printed.get(cid)
        if not d.handwritten or c is None:
            continue
        checked += 1
        want = {"cost": c["cost"], "strength": c.get("s") or 0, "willpower": c.get("w") or 0, "lore": c.get("l") or 0,
                "inkable": c["inkable"], "type": c["type"]}
        lines = [a.lower() for a in c.get("abilities", [])]
        for kw in ("support", "evasive", "ward", "rush", "bodyguard", "reckless", "alert"):
            want[kw] = any(a == kw or a.startswith(kw + " ") or a.startswith(kw + " /") for a in lines)
        wrong += [(cid, d.full_name, k, getattr(d, k), v) for k, v in want.items() if getattr(d, k) != v]
    assert checked >= 60 and not wrong, wrong


def test_fixed_rule_choices_reach_the_policy():
    """Belle's "you may" and Luisa's source pass through Game.decide / Game.prefer: the default is the old fixed
    rule, a policy with decide()/prefer() may answer differently."""
    belle, luisa = "11-158", "12-60"
    for contrary in (False, True):
        g = make_game(p0_play=[belle, THOMAS, luisa, THOMAS, MILO])
        if contrary:
            g.policies[0].decide = lambda g, p, kind, default, info: not default
            g.policies[0].prefer = lambda g, p, kind, opts, default: next(u for u in opts if u != default)
        thomas = find(g, 0, THOMAS)
        g.banish(thomas)
        assert g.c(thomas).zone == ("discard" if contrary else "inkwell")
        a, b = find(g, 0, THOMAS), find(g, 0, MILO)
        g.c(a).damage = g.c(b).damage = 1
        lu = find(g, 0, luisa)
        act = next(x for x in g.legal_actions() if x[0] in ("ability", "gen_ability") and x[1] == lu)
        g.do(act)
        assert g.c(lu).damage == 1
        assert (g.c(a).damage, g.c(b).damage) == ((0, 1) if contrary else (1, 0))


def test_twin_blades_must_hit_someone():
    wasabi = "14-125"     # Called into Battle 4/5: "deal damage ... to another chosen character", no "may"
    g = make_game(p0_play=[wasabi, THOMAS], p1_play=[THOMAS])
    w, mine, theirs = find(g, 0, wasabi), find(g, 0, THOMAS), find(g, 1, THOMAS)
    g.c(theirs).exerted = True
    n = g.strength(w, challenging=True)
    g.do(("challenge", w, theirs))
    assert g.c(theirs).zone == "discard" and g.c(w).damage == n and g.c(mine).damage == 0


REMEMBER, JEBIDIAH, HERCULES, TIME_TO_GO = "14-29", "12-117", "12-123", "10-131"


def test_remember_me_plays_from_discard_exerted_once_per_name():
    g = make_game(p0_hand=[REMEMBER], ink=(12, 7))
    from lorcana.engine import CardInst
    pl, uid = g.players[0], max(g.cards) + 1
    for did in (JEBIDIAH, JEBIDIAH, HERCULES):
        g.cards[uid] = CardInst(uid, did, 0, zone="discard", entered_turn=0)
        g._owned.add(uid)
        pl.discard.append(uid)
        uid += 1
    jebs = [u for u in pl.discard if g.cards[u].def_id == JEBIDIAH]
    herc = find(g, 0, HERCULES, "discard")
    assert not any(a[0] == "play" and a[1] in jebs for a in g.legal_actions())
    g.do(("play", find(g, 0, REMEMBER, "hand")))
    jeb = next(a[1] for a in g.legal_actions() if a[0] == "play" and a[1] in jebs)
    g.do(("play", jeb))
    assert g.cards[jeb].zone == "play" and g.cards[jeb].exerted
    acts = g.legal_actions()
    assert not any(a[0] in ("play", "shift") and g.cards[a[1]].d.name == "Jebidiah Farnsworth" for a in acts)
    assert ("play", herc) in acts


def test_time_to_go_banishes_own_and_draws_two():
    g = make_game(p0_play=[JEBIDIAH], p0_hand=[TIME_TO_GO])
    jeb = find(g, 0, JEBIDIAH)
    g.do(("play", find(g, 0, TIME_TO_GO, "hand")))
    assert g.cards[jeb].zone == "discard" and len(g.players[0].hand) == 2
