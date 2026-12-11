"""Quick checks: python -m advisor.test_advisor"""
import copy

from .advise import advise
from .demo import sample_state


def test_main_phase():
    st = sample_state(7, 3)
    out = advise(st)
    assert out["best"]["text"] and out["plan"] and out["plan"][-1].startswith(("End turn", "(wins", "(then ask again"))
    assert not out["unknown_cards"]


def test_opponent_turn_and_mulligan():
    st = sample_state(7, 3)
    st2 = dict(st, active=1 - st["me"])
    assert advise(st2)["best"]["kind"] == "wait"
    st3 = copy.deepcopy(st)
    st3["phase"] = "mulligan"
    assert "mulligan" in advise(st3)


def test_unknown_cards_and_names():
    st = sample_state(7, 3)
    me = st["players"][st["me"]]
    me["hand"].append({"id": "99-999", "ref": "x"})                         # unknown, no stats
    me["hand"].append({"name": "Judy Hopps - Helpful Officer"})             # by name only
    st["cards"] = {"98-1": {"name": "Test Guy - Vanilla", "cost": 1, "strength": 1, "willpower": 1, "lore": 1}}
    me["hand"].append("98-1")
    st["players"][1 - st["me"]] = {k: v for k, v in st["players"][1 - st["me"]].items() if k != "inkwell"}
    st["players"][1 - st["me"]]["inkwell_count"] = 4
    out = advise(st)
    assert out["unknown_cards"] == ["99-999"], out["unknown_cards"]


def _card(cid, **kw):
    from lorcana.cards import CARDS
    d = CARDS.get(cid)
    base = {"id": cid, "fullName": d.full_name if d else "Test Card - Stand In", "type": "character",
            "cost": d.cost if d else 2, "inkable": True, "strength": 2, "willpower": 3, "lore": 1,
            "abilities": [{"ability": "Evasive"}], "subtypes": ["Storyborn"], "instanceId": "i-" + cid,
            "damage": 0, "exerted": False, "justPlayed": False, "cardsUnder": []}
    base.update(kw)
    return base


def duels_snapshot():
    """A small duels.ink snapshot in the shape its client receives (see advisor/duels.py)."""
    return {
        "id": "test-game", "currentPlayer": 2, "firstPlayer": 1, "turnNumber": 3, "viewingAs": 2,
        "status": "playing", "hasInkedThisTurn": False, "pendingPrompts": [], "winner": None,
        "myPlayer": {"hand": [_card("14-9"), _card("14-RPH-5"), _card("10-12")],
                     "field": [_card("14-PD1-13"), _card("10-5", justPlayed=True)],
                     "items": [], "discard": [], "lore": 2, "inkDrops": 0, "deckCount": 3,
                     "deckOrder": ["10-7", "14-16", "10-235"],
                     "inkwell": [{"hidden": True, "exerted": False}, {"hidden": True, "exerted": False},
                                 {"hidden": False, "card": _card("14-14", exerted=True)}]},
        "opponent": {"handCount": 4, "deckCount": 45, "items": [], "discard": [_card("99-T1")],
                     "field": [_card("99-T2", exerted=True, damage=1)], "lore": 3, "inkDrops": 0,
                     "inkwell": [{"hidden": True, "exerted": True}] * 3},
    }


def test_duels_mapping():
    from .duels import to_state
    st = to_state(duels_snapshot())
    assert st["me"] == 1 and st["active"] == 1 and st["first"] == 0 and st["turn"] == 4
    me = st["players"][1]
    assert me["inkwell_count"] == 3 and me["ink_ready"] == 2 and me["deck"] == ["10-235", "14-16", "10-7"]
    assert [c["dry"] for c in me["play"]] == [True, False]
    assert st["cards"]["99-T2"]["evasive"] is True
    out = advise(st)
    assert out["best"]["kind"] in ("ink", "play", "quest", "challenge", "end"), out["best"]
    assert out["my_deck"] is None and out["plan"]


def test_duels_prompt_and_mulligan():
    from .duels import to_state
    snap = duels_snapshot()
    snap["pendingPrompts"] = [{"player": 2, "type": "select_target", "message": "chooseCharacterToHeal"}]
    assert advise(to_state(snap))["best"]["kind"] == "prompt"
    snap["pendingPrompts"] = []
    snap["status"] = "mulligan"
    snap["mulliganState"] = {"currentMulliganPlayer": 2, "myDone": False}
    assert "mulligan" in advise(to_state(snap))


def test_reprint_ids_use_real_cards():
    st = sample_state(7, 3)
    me = st["players"][st["me"]]
    me["hand"].append({"id": "3-18", "ref": "pluto"})    # Pluto - Friendly Pooch, older printing
    out = advise(st)
    assert not out["unknown_cards"], out["unknown_cards"]
    assert not any("Unknown" in r["text"] for r in out["ranking"]), out["ranking"]


def test_blind_card_never_suggested():
    st = sample_state(7, 3)
    me = st["players"][st["me"]]
    me["hand"] = [{"id": "99-998", "ref": "x"}]          # only an unknown card in hand
    out = advise(st)
    assert out["unknown_cards"] == ["99-998"]
    assert not any("Unknown card" in p for p in out["plan"]), out["plan"]
    assert out["confidence"] == "low" and "doesn't know" in out["warnings"][0], out["warnings"]


def test_medallion_weights():
    from lorcana.ai import GreedyPolicy
    from .state import build_game
    st = {"me": 0, "active": 0, "first": 0, "turn": 5, "phase": "main", "players": [
        {"lore": 0, "hand": [], "inkwell_count": 4, "deck": ["10-5"] * 5,
         "play": [{"id": "4-132"}, {"id": "14-9"}]},
        {"lore": 0, "hand_count": 3, "inkwell_count": 4, "deck_count": 20,
         "play": [{"id": "11-1", "exerted": True}]}]}
    g, _, unknown = build_game(st, [GreedyPolicy(1), GreedyPolicy(2)])
    assert not unknown
    acts = [a for a in g.legal_actions() if a[0] == "ability" and a[2] == "discipline_and_strength"]
    assert acts, g.legal_actions()
    judy, thomas = g.players[0].play[1], g.players[1].play[0]
    hand0 = len(g.players[0].hand)
    g.do(acts[0])
    assert g.strength(judy) == 4 and g.ink_available(0) == 2
    g.do(("challenge", judy, thomas))
    assert len(g.players[0].hand) == hand0 + 1     # drew from Medallion Weights


def test_mulligan_detail_and_thinking():
    import random
    from lorcana import mulligan as M
    from lorcana.decks import DECKS
    st = sample_state(7, 3)
    st["phase"] = "mulligan"
    out = advise(st)
    md = out.get("mulligan_detail")
    assert md and len(md["cards"]) == len(st["players"][st["me"]]["hand"]), md
    assert all(c["reason"] for c in md["cards"])
    assert out["thinking"] and all(t["topic"] and t["text"] for t in out["thinking"])
    main = advise(sample_state(7, 3))
    topics = [t["topic"] for t in main["thinking"]]
    assert "Lore math" not in topics and "Why this move" in topics, topics
    # explain_bottom makes the same call as choose_bottom with the same random draws
    deck = next(d for d in M.load_models() if d in DECKS)
    lib = list(DECKS[deck])
    for seed in range(5):
        random.Random(seed).shuffle(lib)
        hand, rest = lib[:7], lib[7:]
        a, _ = M.choose_bottom(hand, rest, 1, deck, rng=random.Random(seed))
        b = M.explain_bottom(hand, rest, 1, deck, rng=random.Random(seed))
        assert a == b["back"] and len(b["solo"]) == 7 and b["options"][0]["back"] == a


def test_flag_saved():
    import json
    import os
    import tempfile
    from . import server
    with tempfile.TemporaryDirectory() as d:
        server.FLAG_FILE = os.path.join(d, "flags.jsonl")
        server.LOG_DIR = d
        st = sample_state(7, 3)
        server.save_flag({"game_id": "g1", "note": "should challenge", "advice": advise(st), "state": st})
        rec = json.loads(open(server.FLAG_FILE).read().splitlines()[0])
        assert rec["note"] == "should challenge" and rec["state"]["players"] and rec["advice"]["thinking"]
        from .flags import describe
        assert "should challenge" in describe(rec)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_duels_live_socket_card_ids():
    """The live game socket sends {definitionId, instanceId, ...} with no stats, not replay-style {id, ...}."""
    from .duels import to_state

    def live(c):
        return {"definitionId": c["id"], "instanceId": c["instanceId"], "damage": c["damage"],
                "exerted": c["exerted"], "justPlayed": c["justPlayed"], "appliedEffects": [], "cardsUnder": []}
    snap = duels_snapshot()
    for side in ("myPlayer", "opponent"):
        for z in ("hand", "field", "discard"):
            if z in snap[side]:
                snap[side][z] = [live(c) for c in snap[side][z]]
    st = to_state(snap)
    me = st["players"][1]
    assert [c["id"] for c in me["hand"]] == ["14-9", "14-RPH-5", "10-12"]
    assert [c["id"] for c in me["play"]] == ["14-PD1-13", "10-5"]
    assert st["players"][0]["play"][0]["id"] == "99-T2" and st["players"][0]["discard"] == ["99-T1"]
    assert advise(st)["best"]["kind"] in ("ink", "play", "quest", "challenge", "end")


def test_mulligan_badges_data(monkeypatch):
    """Each mulligan card carries the page's instance id and its put-back win change, for the on-card badges
    (the old per-deck model's numbers: only with LORCANA_OLD_MULL=1; the bots' mulligan sends no change)."""
    monkeypatch.setenv("LORCANA_OLD_MULL", "1")
    from .demo import sample_mulligan_snapshot
    from .duels import to_state
    snap = sample_mulligan_snapshot(3, "porfiry")
    st = to_state(snap)
    st["my_deck"] = "porfiry"
    md = advise(st)["mulligan_detail"]
    assert [c["ref"] for c in md["cards"]] == [c["instanceId"] for c in snap["myPlayer"]["hand"]]
    assert all(isinstance(c["delta"], float) for c in md["cards"]), md["cards"]


def test_replay_turns_are_counted():
    """turnNumber counts rounds in some replays; the sim turn is counted from who is playing."""
    from .duels import replay_steps, to_state
    snap = duels_snapshot()
    snap.update(status="coin_toss", firstPlayer=2, currentPlayer=1, turnNumber=1)
    frames = [{"actionType": "CHOOSE_STARTING_PLAYER", "patch": [
                  {"op": "replace", "path": "/status", "value": "playing"},
                  {"op": "replace", "path": "/firstPlayer", "value": 1}]},
              {"actionType": "END_TURN", "patch": [{"op": "replace", "path": "/currentPlayer", "value": 2}]},
              {"actionType": "END_TURN", "patch": [{"op": "replace", "path": "/currentPlayer", "value": 1},
                                                   {"op": "replace", "path": "/turnNumber", "value": 2}]}]
    turns = [to_state(a)["turn"] for _, _, a, _ in replay_steps({"baseSnapshot": snap, "frames": frames})]
    assert turns == [1, 2, 3]
    st = to_state(list(replay_steps({"baseSnapshot": snap, "frames": frames}))[1][2])
    assert st["first"] == 0 and st["active"] == 1      # player 2 (seat 1) is on their first turn


def test_duels_locations_effects_and_enchanted_printings():
    from lorcana.ai import GreedyPolicy
    from lorcana.cards import CARDS
    from .duels import to_state
    from .state import build_game
    snap = duels_snapshot()
    merlin = _card("14-68", type="location", abilities=[])
    demona = _card("14-56", justPlayed=True, abilities=[], locationInstanceId=merlin["instanceId"],
                   appliedEffects=[{"type": "Rush", "duration": "until_start_of_next_turn", "expiresForPlayer": 2},
                                   {"type": "Evasive", "duration": "until_start_of_next_turn", "expiresForPlayer": 2},
                                   {"type": "Resist", "duration": "permanent", "value": 1}])
    marie = _card("14-238", fullName="Marie - Caught in the Act")       # enchanted printing of 14-187
    snap["myPlayer"]["field"] = [merlin, demona]
    snap["myPlayer"]["hand"].append(marie)
    st = to_state(snap)
    me = st["players"][1]
    assert [c["id"] for c in me["play"]] == ["14-68", "14-56"]
    assert me["play"][1]["at"] == merlin["instanceId"]
    assert [e["key"] for e in me["play"][1]["effects"]] == ["kw:rush", "kw:evasive"]   # permanent ones skipped
    assert "14-238" not in st["cards"] and CARDS["14-187"]
    g, refs, unknown = build_game(st, [GreedyPolicy(1), GreedyPolicy(2)])
    d = next(u for u, r in refs.items() if r == demona["instanceId"])
    loc = next(u for u, r in refs.items() if r == merlin["instanceId"])
    assert g.c(d).at == loc and g.has_rush(d) and g.has_evasive(d)
    assert "14-238" not in unknown


def test_replay_next_character_discounts_follow_the_log():
    """Grandmother Willow / Akood et Emuti: "pay N less for the next character" lives only in the log."""
    from .duels import replay_steps, to_state
    snap = duels_snapshot()
    snap.update(status="playing", firstPlayer=2, currentPlayer=2, turnNumber=1)
    rep = {"baseSnapshot": snap, "frames": [
        {"actionType": "PLAY_CARD", "logCountAfter": 1, "patch": []},
        {"actionType": "PLAY_CARD", "logCountAfter": 2, "patch": []},
        {"actionType": "END_TURN", "logCountAfter": 3, "patch": [{"op": "replace", "path": "/currentPlayer", "value": 1}]}],
        "logs": [{"message": "{card:0}'s AKOOD ET EMUTI you pay 2 less for the next character this turn"},
                 {"message": "You played {card:0} (cost 7 → 5, AKOOD ET EMUTI)"},
                 {"message": "Your turn begins"}]}
    states = [to_state(a) for _, _, a, _ in replay_steps(rep)]
    assert [s["players"][1].get("discounts") for s in states] == [[2], None, None]


def test_duels_turn_counters_for_either_player():
    from .duels import to_state
    snap = duels_snapshot()
    snap["currentPlayer"] = 1                             # the opponent's turn
    snap["opponent"]["field"] = [_card("14-23", justPlayed=True)]
    snap["turnGateState"] = {"cardsPutIntoDiscardThisTurn": {"1": 2, "2": 0}}
    st = to_state(snap)
    opp = st["players"][0]
    assert opp["chars_played"] == 1 and opp["discarded_turn"] == 2 and "discarded_turn" not in st["players"][1]


def test_day_camp_judy_after_another_character():
    """Hayden 2026-12-10: the overlay suggested Judy Hopps - Day Camp Instructor, then Higgins. LEND A PAW only inks
    the top card if another character was played first, so Higgins goes first (Python AI and the Rust search)."""
    from lorcana import rust
    st = {"me": 0, "active": 0, "turn": 5, "phase": "main", "my_deck": "porfiry", "opp_deck": "porfiry",
          "players": [
              {"lore": 2, "inked": False, "hand": ["13-15", "14-PD1-13", "10-5", "14-206", "11-10"], "deck_count": 40,
               "inkwell": [{"id": "10-5", "exerted": False}, {"id": "14-9", "exerted": False}], "play": [], "discard": []},
              {"lore": 2, "inked": True, "hand_count": 6, "deck_count": 40,
               "inkwell": [{"id": "10-5", "exerted": True}] * 3, "play": [{"id": "14-9", "exerted": True, "dry": True}],
               "discard": []}]}
    engines = [False] + ([True] if rust.binary("advise") else [])
    for use_rust in engines:
        plan = [s.split("  [")[0] for s in advise(copy.deepcopy(st), use_rust=use_rust)["plan"]]
        plays = [s for s in plan if s.startswith("Play")]
        assert plays.index("Play Higgins - Undercover Officer (1 ink)") < \
            plays.index("Play Judy Hopps - Day Camp Instructor (2 ink)"), (use_rust, plan)


def test_information_first_and_ink():
    """Hayden 2026-12-10: Judy Hopps - Uncovering Clues' quest looks at the top 3 cards, so it goes first; the plan
    still inks (6 ink, 3 cards in hand: MOOO's "enough ink" rule skipped it); and the second Day Camp Judy is
    named "the other" once the first one has quested. Python AI and the Rust search."""
    from lorcana import rust
    from lorcana.sanity import info_text
    from lorcana.cards import CARDS
    assert info_text(CARDS["10-D23-14"].text, "quest") and info_text(CARDS["13-34"].text, "action")
    assert not info_text(CARDS["14-PD1-13"].text, "char")       # conditional: stays where the search put it
    ch = lambda i, **k: dict({"id": i, "exerted": False, "dry": True}, **k)
    st = {"me": 0, "active": 0, "turn": 9, "phase": "main", "my_deck": "porfiry",
          "players": [
              {"lore": 3, "inked": False, "hand": ["13-15", "14-9", "14-16"], "deck_count": 40,
               "inkwell": [{"id": "10-5", "exerted": False}] * 6,
               "play": [ch("12-11"), ch("14-9"), ch("14-PD1-13"), ch("10-D23-14"), ch("14-PD1-13")], "discard": []},
              {"lore": 12, "inked": True, "hand_count": 6, "deck_count": 42,
               "inkwell": [{"id": "9-109", "exerted": True}] * 4,
               "play": [ch("9-110", exerted=True), ch("9-109", exerted=True), ch("11-25", dry=False)], "discard": []}]}
    engines = [False] + ([True] if rust.binary("advise") else [])
    for use_rust in engines:
        out = advise(copy.deepcopy(st), use_rust=use_rust)
        plan = [s.split("  [")[0] for s in out["plan"]]
        assert plan[0] == "Quest with Judy Hopps - Uncovering Clues (+1 lore)", (use_rust, plan)
        inks = [i for i, s in enumerate(plan) if s.startswith("Ink ")]
        # the quest looks at our deck, so the plan may stop there and plan again from the real cards (PR 184)
        stopped = len(plan) == 2 and plan[1].startswith("(then ask again")
        assert inks == [1] or (not inks and (not use_rust or stopped)), (use_rust, plan)   # Python's ink search may keep the cards
        assert out["best"]["text"] == plan[0]
        judy = [s for s in plan if "Day Camp Instructor" in s and not s.startswith("Play")]
        assert all("the other" in s for s in judy[1:]), (use_rust, plan)


def test_plan_hides_unrevealed_cards():
    """A plan step that reveals or draws from a deck (Mike Wazowski - Heroic Climber's FIND A FRIEND: each player
    reveals their top card and may take a character) must not name the card it finds, since the game hasn't
    revealed it yet; the plan stops there and the overlay plans again from the real card."""
    from lorcana.ai import GreedyPolicy
    from .advise import _play_step, describe
    from .state import build_game
    st = sample_state(7, 3)
    me = st["me"]
    st["players"][me]["hand"].append("13-18")
    g, _, _ = build_game(st, [GreedyPolicy(1), GreedyPolicy(2)])
    g.logging = True
    for q in (0, 1):     # a character on top of each deck, so both players take one
        d = g.players[q].deck
        top = next(u for u in d if g.c(u).d.type == "character")
        d.remove(top)
        d.insert(0, top)
    tops = [g.name(g.players[q].deck[0]) for q in (0, 1)]
    mike = next(u for u in g.players[me].hand if g.c(u).def_id == "13-18")
    a = ("play", mike)
    text, stop = _play_step(g, a, me, describe(g, a))
    assert stop and not any(t in text for t in tops), text
    assert "unknown until you see it" in text
    assert all(g.c(u).zone == "hand" for u in g.players[me].hand[-1:])   # the step itself still resolved


def test_shown_discount_from_duels_play_blocks():
    """Hayden 2026-12-11, turn 2: Pluto - Friendly Pooch's GOOD DOG used (pay 1 less for the next character), 1 ink
    left. A played game's snapshot has no lastAction, so the discount was lost and the overlay offered Mickey Mouse -
    Best in Town for 1 ink, then end turn. duels.ink's own "Need N ink" shows it: Grandmother Willow for 1, then Mickey
    free (her SMOOTH THE WAY)."""
    from .duels import to_state, shown_discount
    hand = [_card("14-23"), _card("11-13"), _card("14-15"), _card("11-20")]
    snap = {
        "id": "test-gooddog", "currentPlayer": 2, "firstPlayer": 1, "turnNumber": 2, "viewingAs": 2,
        "status": "playing", "hasInkedThisTurn": True, "pendingPrompts": [], "winner": None,
        "myPlayer": {"hand": hand, "field": [_card("9-21", exerted=True), _card("9-78", justPlayed=True)],
                     "items": [], "discard": [], "lore": 0, "inkDrops": 0, "deckCount": 51,
                     "inkwell": [{"hidden": True, "exerted": True}, {"hidden": True, "exerted": False}]},
        "opponent": {"handCount": 6, "deckCount": 52, "items": [], "discard": [], "lore": 0, "inkDrops": 0,
                     "field": [_card("99-T2", justPlayed=True)], "inkwell": [{"hidden": True, "exerted": True}]},
        "availableActions": {"availableInk": 1, "inkDrops": 0, "cards": {
            "i-14-23": {"canPlay": True}, "i-11-13": {"canPlay": True},
            "i-14-15": {"canPlay": False, "playBlockedReason": "Need 2 ink"},
            "i-11-20": {"canPlay": False, "playBlockedReason": "Need 2 ink"}}},
    }
    assert shown_discount(snap) == 1
    st = to_state(snap)
    assert st["players"][1]["discounts"] == [1]
    plays = [s.split("  [")[0] for s in advise(st)["plan"] if s.startswith("Play")]
    assert any(p.startswith("Play Grandmother Willow") for p in plays) and \
        any(p.startswith("Play Mickey Mouse - Best in Town") for p in plays), plays
    # nothing blocked by ink: duels.ink shows no discount, the tracked ones stand
    snap["availableActions"]["cards"] = {}
    assert shown_discount(snap) is None
