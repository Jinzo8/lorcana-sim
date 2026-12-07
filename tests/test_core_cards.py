"""Checks for the Core card database and the parsed (generic) abilities.

    python -m pytest tests/
"""
import random

from lorcana.ai import GreedyPolicy
from lorcana.cards import CARDS, canon
from lorcana.decks import DECKS
from lorcana.engine import Game, GameOver
from lorcana.generic import card_status


def make_game(p0_play=(), p1_play=(), p0_hand=(), p1_hand=(), ink=(7, 7), seed=1):
    """A game in the middle of P0's turn 3 with the given cards placed directly (dry, ready)."""
    filler = ["9-198"] * 60
    g = Game([filler, filler], [GreedyPolicy(1), GreedyPolicy(2)], seed=seed, first=0)
    g.turn = 3
    g.active = 0
    uid = max(g.cards) + 1
    from lorcana.engine import CardInst
    for p, plays, hand in ((0, p0_play, p0_hand), (1, p1_play, p1_hand)):
        pl = g.players[p]
        pl.turns_taken = 2
        for _ in range(ink[p]):
            u = pl.deck.pop()
            g.cards[u].zone = "inkwell"
            pl.inkwell.append(u)
        for did, zone in [(d, "play") for d in plays] + [(d, "hand") for d in hand]:
            g.cards[uid] = CardInst(uid, did, p, zone=zone, entered_turn=0)
            g._owned.add(uid)
            getattr(pl, zone).append(uid)
            uid += 1
    g.refresh_auras()
    return g


def find(g, p, did, zone="play"):
    return next(u for u in getattr(g.players[p], zone) if g.cards[u].def_id == canon(did))


def test_database_loaded():
    defs = {id(d): d for d in CARDS.values()}
    assert len(defs) >= 1200
    phillip = CARDS["9-73"]
    assert phillip.shift == 6 and phillip.evasive and phillip.handwritten
    # other printings resolve to the hand-written card
    assert canon("14-24") == "14-206"    # Judy Hopps - Always Vigilant
    assert CARDS["13-31"].shift == 3 and CARDS["13-31"].support


def test_existing_decks_still_play():
    for name, deck in DECKS.items():
        g = Game([deck, DECKS["porfiry"]], [GreedyPolicy(1), GreedyPolicy(2)], seed=3)
        g.play_game()
        assert g.ended


def test_random_core_decks_play_without_errors():
    defs = [d for d in {id(d): d for d in CARDS.values()}.values()]
    inks = ["amber", "amethyst", "emerald", "ruby", "sapphire", "steel"]
    for i in range(25):
        rng = random.Random(i)
        decks = []
        for _ in range(2):
            pair = set(rng.sample(inks, 2))
            pool = [d.id for d in defs if set(d.colors) <= pair]
            decks.append([x for x in rng.sample(pool, 15) for _ in range(4)])
        g = Game(decks, [GreedyPolicy(i), GreedyPolicy(i + 1)], seed=i)
        g.play_game()
        assert g.ended


def test_action_deals_damage():
    g = make_game(p1_play=["9-35"], p0_hand=["9-198"])        # Smash: deal 3 damage to chosen character
    queen = find(g, 1, "9-35")
    g.do(("play", find(g, 0, "9-198", "hand")))
    assert g.cards[queen].damage == 3


def test_activated_ability_on_character():
    g = make_game(p0_play=["9-35"])                            # The Queen: {E} - draw a card
    q = find(g, 0, "9-35")
    acts = [a for a in g.legal_actions() if a[0] == "gen_ability"]
    assert acts == [("gen_ability", q, 0)]
    n = len(g.players[0].hand)
    g.do(acts[0])
    assert len(g.players[0].hand) == n + 1 and g.cards[q].exerted


def test_aura_grants_ward_to_others():
    g = make_game(p0_play=["9-153", "11-81"])                  # Aurora: your other characters gain Ward
    aurora, aladdin = find(g, 0, "9-153"), find(g, 0, "11-81")
    assert g.has_ward(aladdin) and not g.has_ward(aurora)


def test_conditional_cost_reduction():
    g = make_game(p0_hand=["11-86"])                           # Vixey: 1 less with Tod in play
    vixey = find(g, 0, "11-86", "hand")
    assert g.char_cost(0, vixey, 3) == 3
    g2 = make_game(p0_play=["13-81"], p0_hand=["11-86"])
    assert g2.char_cost(0, find(g2, 0, "11-86", "hand"), 3) == 2


def test_location_move_lore_and_while_here():
    g = make_game(p0_play=["9-204", "11-81"])                  # Maui's Place of Exile: Resist +1 while here
    loc, ala = find(g, 0, "9-204"), find(g, 0, "11-81")
    assert ("move", ala, loc) in g.legal_actions()
    assert g.resist(ala) == 0
    g.do(("move", ala, loc))
    assert g.cards[ala].at == loc and g.resist(ala) == 1
    # location lore at the start of the turn (Nomanisan has 1 lore)
    g = make_game(p0_play=["12-204"])
    g.active = 1
    g.end_turn = g.end_turn
    before = g.players[0].lore
    g.active = 0
    g.turn = 4
    g.begin_turn()
    assert g.players[0].lore == before + 1


def test_locations_can_be_challenged():
    g = make_game(p0_play=["11-81"], p1_play=["9-204"])
    ala, loc = find(g, 0, "11-81"), find(g, 1, "9-204")
    assert ("challenge", ala, loc) in g.legal_actions()
    g.do(("challenge", ala, loc))
    assert g.cards[loc].damage == g.strength(ala) and g.cards[ala].damage == 0


def test_modal_action_picks_a_working_mode():
    g = make_game(p1_play=["9-35"], p0_hand=["9-98"])          # Make the Potion: banish item / 2 dmg to damaged
    queen = find(g, 1, "9-35")
    g.cards[queen].damage = 4
    g.do(("play", find(g, 0, "9-98", "hand")))
    assert g.cards[queen].zone == "discard"


def test_coverage_statuses():
    assert card_status("9-73")[0] == "hand-written"
    assert card_status("9-198")[0] == "full"
    assert card_status("13-11")[0] == "vanilla"        # Kocoum: Bodyguard only
