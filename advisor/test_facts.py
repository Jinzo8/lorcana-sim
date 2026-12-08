"""Counting facts behind the overlay's hover info and warnings (advisor/facts.py)."""
from lorcana.cards import CARDS
from lorcana.decks import DECKS

from .demo import sample_board_snapshot
from .facts import facts


def _char(cid, **kw):
    return dict({"id": cid, "type": "character", "lore": CARDS[cid].lore}, **kw)


def test_my_deck_is_exact_and_follows_shuffles():
    snap = sample_board_snapshot(seed=5)
    order = snap["myPlayer"]["deckOrder"]
    f = facts(snap, "circle-of-life-worlds")
    deck = f["me"]["deck"]
    assert deck["exact"] and deck["count"] == len(order)
    assert deck["inkable"] + deck["uninkable"] == len(order)
    assert deck["list_songs"] > 7 and deck["songs"] == sum(1 for c in order if CARDS[c].song)
    cid = order[0]
    assert f["me"]["cards"][cid]["in_deck"] == order.count(cid)
    # a card shuffled back into the deck shows up in the counts
    snap["myPlayer"]["deckOrder"] = order + [cid]
    assert facts(snap, "circle-of-life-worlds")["me"]["cards"][cid]["in_deck"] == order.count(cid) + 1


def test_songs_only_for_lists_with_more_than_7():
    snap = sample_board_snapshot(seed=5)
    snap["myPlayer"]["deckOrder"] = list(DECKS["porfiry"][:40])
    assert facts(snap, "porfiry")["me"]["deck"]["songs"] is None      # porfiry runs no songs


def test_opponent_estimate_and_discard_split():
    snap = sample_board_snapshot(seed=5)
    f = facts(snap, "circle-of-life-worlds", "emerald-ruby-worlds")
    deck = f["opp"]["deck"]
    assert not deck["exact"] and abs(deck["inkable"] + deck["uninkable"] - deck["count"]) < 0.2
    disc = f["opp"]["discard"]
    assert disc["count"] == len(snap["opponent"]["discard"]) == sum(disc["types"].values())
    for c in snap["opponent"]["discard"]:
        assert f["opp"]["cards"][c["id"]]["in_discard"] >= 1
    ex = f["tools"]["expect"]
    assert ex and all(c["cost"] <= ex["ink"] for c in ex["cards"])


def test_lethal_and_ink_warnings():
    snap = sample_board_snapshot(seed=5)
    quester = next(c for c in DECKS["circle-of-life-worlds"] if CARDS[c].type == "character" and CARDS[c].lore >= 2)
    snap["opponent"]["lore"] = 19
    snap["opponent"]["field"] = [_char(quester, exerted=True)]      # exerted now, ready on their turn
    snap["myPlayer"]["lore"] = 18
    snap["myPlayer"]["field"] = [_char(quester), _char(quester, justPlayed=True)]   # one dry, one drying
    t = facts(snap)["tools"]
    assert t["opp_lethal"]["total"] >= 20
    assert t["my_lethal"] and t["my_lethal"]["can_quest"] == CARDS[quester].lore
    snap["myPlayer"]["field"] = [_char(quester, justPlayed=True)]
    assert facts(snap)["tools"]["my_lethal"] is None
    assert facts(snap)["tools"]["not_inked"]
    snap["hasInkedThisTurn"] = True
    assert not facts(snap)["tools"]["not_inked"]
    snap["currentPlayer"] = 3 - snap["viewingAs"]
    assert facts(snap)["tools"]["my_lethal"] is None


def test_opponent_inked_cards_are_remembered_once():
    snap = sample_board_snapshot(seed=5)
    up = [c for c in snap["opponent"]["inkwell"] if not c.get("hidden")]
    assert len(up) == 1
    now = up[0]["card"]
    earlier = next(c for c in DECKS["emerald-ruby-worlds"] if c != now["id"])
    # the extension remembers this turn's card (same ref) and one from an earlier turn
    f = facts(snap, opp_inked=[{"id": now["id"], "ref": now["instanceId"]}, {"id": earlier, "ref": "old-1"}])
    w = f["opp"]["inkwell"]
    assert w["count"] == len(snap["opponent"]["inkwell"]) and w["known"] == 2
    assert {c["name"] for c in w["cards"]} == {CARDS[now["id"]].full_name, CARDS[earlier].full_name}
    assert facts(snap)["opp"]["inkwell"]["known"] == 1      # without the memory: only the face-up card
    assert f["sim_turn"] == 9
