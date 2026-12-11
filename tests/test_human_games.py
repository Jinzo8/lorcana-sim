"""tools/human_games.py: live logs -> human-game/v1 records, and the sim check of each logged move."""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import human_games as hg  # noqa: E402
from advisor.state import export_state  # noqa: E402
from tests.test_core_cards import make_game, find  # noqa: E402

JUDY, POOCH = "14-206", "9-21"
GAME = "01a2513e-c4f4-70c6-b286-41f57dbbb4d1"


def _quest_log(tmp_path, lore_after=None):
    """A two-snapshot own game on duels.ink: P0 quests with Judy Hopps, then wins."""
    g = make_game(p0_play=[JUDY], p1_play=[POOCH], p0_hand=[POOCH])
    judy = find(g, 0, JUDY)
    before = export_state(g, 0)
    g.do(("quest", judy))
    after = export_state(g, 0)
    if lore_after is not None:
        after["players"][0]["lore"] = lore_after
    after["_meta"] = {"gameId": GAME, "lastAction": {"type": "QUEST", "player": 1, "cardId": JUDY,
                                                     "cardInstanceId": f"c{judy}", "cardName": "Judy Hopps"}}
    recs = [{"t": 1, "type": "start", "url": f"https://duels.ink/game/{GAME}", "source": "duels.ink"},
            {"t": 2, "type": "snapshot", "state": before},
            {"t": 3, "type": "snapshot", "state": after},
            {"t": 4, "type": "result", "winner": 0, "me": 0}]
    path = tmp_path / f"{GAME}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    return path, g.players[0].lore


def _build(path):
    games = hg.group_live([str(path)])
    (gid, g), = games.items()
    return hg.build_live_game(gid, g)


def test_logged_quest_matches_the_sim(tmp_path):
    path, _ = _quest_log(tmp_path)
    rec, decisions = _build(path)
    assert rec["schema"] == "human-game/v1" and rec["game_id"] == GAME and rec["pov"] == "self"
    assert rec["winner"] == 0 and rec["players"][0]["me"]
    (d,) = decisions
    assert d["action"]["kind"] == "quest" and d["action"]["source"] == "duels" and d["seat"] == 0
    assert d["sim_check"] == "ok", d["sim_detail"]
    assert d["won"] is True
    assert JUDY in rec["players"][0]["deck_seen"]


def test_wrong_lore_is_a_divergence(tmp_path):
    path, lore = _quest_log(tmp_path, lore_after=None)
    recs = [json.loads(line) for line in path.read_text().splitlines()]
    recs[2]["state"]["players"][0]["lore"] = lore + 1      # duels.ink says one more lore than the sim gives
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    _, (d,) = _build(path)
    assert d["sim_check"] == "diverged"
    assert "seat0.lore" in d["sim_detail"]


def test_result_seat_by_reader():
    assert hg.result_seat({"winner": 1}, {"duels.ink"}) == 1      # duels.ink reader logs the seat
    assert hg.result_seat({"winner": 2}, {"generic"}) == 1        # generic reader logs duels.ink's player id
    assert hg.result_seat({"winner": None}, {"generic"}) is None


def test_spectate_files_merge_and_moves_are_inferred(tmp_path):
    g = make_game(p0_play=[JUDY], p1_play=[POOCH])
    before = export_state(g, 0)
    g.do(("quest", find(g, 0, JUDY)))
    mid = export_state(g, 0)
    g.end_turn()
    after = export_state(g, 0)
    url = f"https://duels.ink/spectate/{GAME}?focus=SomeOne"
    for i, (a, b) in enumerate(((before, mid), (mid, after))):
        recs = [{"t": 10 * i, "type": "start", "url": url, "source": "generic"},
                {"t": 10 * i + 1, "type": "snapshot", "state": a},
                {"t": 10 * i + 2, "type": "snapshot", "state": b}]
        (tmp_path / f"game-{i}.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    games = hg.group_live([str(p) for p in tmp_path.iterdir()])
    assert list(games) == [GAME] and len(games[GAME]["files"]) == 2
    rec, decisions = hg.build_live_game(GAME, games[GAME])
    assert rec["pov"] == "spectate" and rec["players"][0]["name_hash"] == hg.short_hash("SomeOne")
    kinds = [d["action"]["kind"] for d in decisions]
    assert kinds == ["quest", "end"]
    assert all(d["sim_check"] == "skipped" and d["action"]["source"] == "inferred" for d in decisions)


def test_infer_ink_and_play():
    g = make_game(p0_hand=[JUDY, POOCH])
    before = export_state(g, 0)
    h = copy.deepcopy(g)
    h.do(("ink", find(h, 0, POOCH, "hand")))
    h.do(("play", find(h, 0, JUDY, "hand")))
    acts = hg.infer_actions(before, export_state(h, 0))
    assert sorted(a["kind"] for a in acts) == ["ink", "play"]
    assert next(a for a in acts if a["kind"] == "play")["cards"] == [JUDY]


def test_deck_label():
    from lorcana.decks import DECKS
    name = next(iter(DECKS))
    assert hg.deck_label(DECKS[name][:20]) in (name, name + "?") or hg.deck_label(DECKS[name][:20]) is not None
    assert hg.deck_label(["14-206"]) is None


def _spectator_snap(version, p2_lore, judy_exerted, last_action=None, status="playing", winner=None):
    """A duels.ink spectator snapshot as the extension rebuilds it (extension/adapter.js spectatorSnap)."""
    def player(lore, field):
        return {"handCount": 5, "deckCount": 40, "field": field, "items": [], "discard": [], "lore": lore,
                "inkDrops": 0, "inkwell": [{"hidden": True, "exerted": False}] * 4}
    judy = {"definitionId": JUDY, "instanceId": "judy-1", "exerted": judy_exerted, "damage": 0,
            "justPlayed": False, "cardsUnder": [], "type": "character"}
    return {"id": GAME, "stateVersion": version, "viewingAs": 1, "currentPlayer": 2, "turnNumber": 5,
            "firstPlayer": 1, "status": status, "winner": winner, "hasInkedThisTurn": True,
            "myPlayer": player(3, []), "opponent": player(p2_lore, [judy]), "pendingPrompts": [],
            "spectator": True, "lastAction": last_action}


def test_spectated_game_with_exact_moves(tmp_path):
    """New overlay logs: raw duels.ink snapshots (the server adds the mapped state), the move in lastAction."""
    from advisor.duels import to_state
    from lorcana.cards import CARDS
    quest = {"type": "QUEST", "player": 2, "cardId": JUDY, "cardInstanceId": "judy-1", "loreGained": CARDS[JUDY].lore}
    snaps = [_spectator_snap(1, 4, False), _spectator_snap(2, 4 + CARDS[JUDY].lore, True, quest),
             _spectator_snap(3, 4 + CARDS[JUDY].lore, True, quest, status="finished", winner=2)]
    recs = [{"t": 1, "type": "start", "url": f"https://duels.ink/spectate/{GAME}", "source": "duels.ink-spectate"},
            {"t": 1.5, "type": "players", "queue": "Core-BO1", "average_elo": 2300,
             "players": [{"name": "alice", "mmr": 2250}, {"name": "bob", "mmr": 2350}]}]
    recs += [{"t": 2 + i, "type": "snapshot", "state": to_state(d), "duels": d} for i, d in enumerate(snaps)]
    recs.append({"t": 9, "type": "result", "winner": 1, "me": 0, "source": "duels.ink-spectate"})
    path = tmp_path / f"{GAME}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    rec, decisions = _build(path)
    assert rec["pov"] == "spectate" and rec["winner"] == 1 and rec["average_elo"] == 2300
    assert [p["rating"] for p in rec["players"]] == [2250, 2350]
    assert rec["players"][1]["name_hash"] == hg.short_hash("bob")
    assert to_state(snaps[0])["players"][0]["hand_count"] == 5      # neither hand is visible
    (d,) = decisions
    assert d["action"]["source"] == "duels" and d["seat"] == 1
    assert d["sim_check"] == "ok", d["sim_detail"]
    assert d["won"] is True


def test_undone_move_is_dropped(tmp_path):
    """duels.ink's free undo: the spectator sees the move, then the old position again with no move."""
    from advisor.duels import to_state
    from lorcana.cards import CARDS
    lore = CARDS[JUDY].lore
    quest = {"type": "QUEST", "player": 2, "cardId": JUDY, "cardInstanceId": "judy-1"}
    snaps = [_spectator_snap(1, 4, False), _spectator_snap(2, 4 + lore, True, quest),
             _spectator_snap(3, 4, False), _spectator_snap(4, 4 + lore, True, quest)]
    recs = [{"t": 1, "type": "start", "url": f"https://duels.ink/spectate/{GAME}", "source": "duels.ink-spectate"}]
    recs += [{"t": 2 + i, "type": "snapshot", "state": to_state(d), "duels": d} for i, d in enumerate(snaps)]
    path = tmp_path / f"{GAME}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    _, decisions = _build(path)
    assert [d["action"]["kind"] for d in decisions] == ["quest"]
    assert decisions[0]["sim_check"] == "ok"


def test_history_queue_and_apply():
    from tools.human_games import history_queue, apply_history, queue_ok
    assert history_queue({"season_name": "Core BO1 - Set 14", "queue_id": "core-bo1", "match_format": "bo1"}) == "S14-BO1"
    assert history_queue({"season_name": "Core BO3 - Set 14", "queue_id": "core-bo3", "match_format": "bo3"}) == "S14-BO3"
    assert history_queue({"queue_id": "quick-play-core-set14"}) == "S14-QP"
    assert history_queue({"season_name": "Infinity BO1 - Set 14", "queue_id": "infinity-bo1"}) == "infinity-bo1"
    # queue_name says Set 14 even for older seasons: only season_name counts
    assert history_queue({"season_name": "Core BO1 - Set 13", "queue_name": "Core Set 14 BO1", "queue_id": "core-bo1"}) == "core-bo1"
    assert queue_ok("S14-QP", "s14") and not queue_ok("core-bo1", "S14") and not queue_ok(None, "S14") and queue_ok(None, "")
    rec = {"first": 0, "players": [{"seat": 0, "focus": True, "me": True}, {"seat": 1, "focus": False, "me": False}]}
    h = {"season_name": "Core BO1 - Set 14", "queue_id": "core-bo1", "match_format": "bo1", "your_player": 2,
         "went_first": False, "mmr_before": 1707, "opp_mmr_before": 1651, "your_deck_colors": "Amber/Emerald",
         "opp_deck_colors": "Amber/Amethyst", "your_decklist": [{"cardId": "10-231", "count": 4}], "ranked": True}
    apply_history(rec, h)
    assert rec["queue"] == "S14-BO1" and rec["first"] == 0 and rec["average_elo"] == 1679
    assert rec["players"][1]["me"] and not rec["players"][0]["me"]
    assert rec["players"][1]["rating"] == 1707 and rec["players"][0]["colors"] == "Amber/Amethyst"
    assert rec["players"][1]["decklist"] == {"10-231": 4}


def test_replay_attack_is_a_challenge():
    from tools.human_games import action_from_duels
    assert action_from_duels({"type": "ATTACK", "player": 1})["kind"] == "challenge"
    a = action_from_duels({"type": "CHALLENGE", "player": 2, "attackerCardId": "1-1", "attackerInstanceId": 5,
                           "defenderCardId": "1-2", "defenderInstanceId": 9})
    assert a["kind"] == "challenge" and a["refs"] == [5, 9] and a["seat"] == 1


def test_sim_check_capture_gives_position_and_move(tmp_path):
    """tools/human_data.py relies on sim_check(capture=...) for the sim position and the matched legal move."""
    g = make_game(p0_play=[JUDY], p1_play=[POOCH], p0_hand=[POOCH])
    judy = find(g, 0, JUDY)
    before = export_state(g, 0)
    g.do(("quest", judy))
    after = export_state(g, 0)
    a = hg.action_from_duels({"type": "QUEST", "player": 1, "cardId": JUDY, "cardInstanceId": f"c{judy}"})
    a["source"] = "duels"
    cap = {}
    status, _, _ = hg.sim_check(before, a, after, capture=cap)
    assert status == "ok"
    assert cap["action"] in cap["legal"] and cap["action"][0] == "quest" and cap["seat"] == 0
    from lorcana import encode as E
    dense, sparse = E.encode(cap["game"], 0)
    assert len(dense) == E.N_DENSE


def test_replay_moves_without_instance_ids_are_checked_by_card_id():
    """duels.ink API replays name the card but not the instance: the check finds the copy itself."""
    g = make_game(p0_play=[JUDY, JUDY], p1_play=[POOCH], p0_hand=[POOCH])
    first = g.players[0].play[0]
    g.c(first).exerted = True                # only the second Judy can quest
    second = g.players[0].play[1]
    before = export_state(g, 0)
    h = g.clone()
    h.do(("quest", second))
    after = export_state(h, 0)
    quest = {"kind": "quest", "seat": 0, "cards": [JUDY], "refs": [None], "names": ["Judy Hopps"]}
    assert hg.sim_check(before, quest, after)[0] == "ok"
    pooch = g.players[0].hand[0]
    h = g.clone()
    h.do(next(a for a in h.legal_actions() if a[0] == "play" and a[1] == pooch))
    play = {"kind": "play", "seat": 0, "cards": [POOCH], "refs": [None], "names": ["Pooch"]}
    assert hg.sim_check(before, play, export_state(h, 0))[0] == "ok"


def test_moves_that_are_not_game_moves_or_name_no_card_are_skipped():
    g = make_game(p0_play=[JUDY])
    s = export_state(g, 0)
    for a in ({"kind": "choose_starting_player", "seat": 0, "cards": [], "refs": []},
              {"kind": "play", "seat": 0, "cards": [], "refs": []}):
        assert hg.sim_check(s, a, s)[0] == "skipped"


def test_a_choice_the_ai_would_make_differently_still_matches():
    """Rivera Family Photo: the human mills 2 where the AI would gain 1 lore; the check tries the other mode."""
    g = make_game(p0_play=["14-132"])
    pl = g.players[0]
    for _ in range(10):                                  # 10+ cards in discard: both modes do something
        u = pl.deck.pop()
        g.c(u).zone = "discard"
        pl.discard.append(u)
    photo = find(g, 0, "14-132")
    act = next(a for a in g.legal_actions() if a[1] == photo and a[0] in ("ability", "gen_ability"))
    probe = []
    ai = hg._run_scripted(g, act, {}, probe)
    other = next(h for h in (hg._run_scripted(g, act, {0: i}, []) for i in range(len(probe[0][1])))
                 if h.players[0].lore != ai.players[0].lore)
    before = export_state(g, 0)
    before["players"][0]["deck"] = [g.c(u).def_id for u in pl.deck]   # our own deck order is known
    after = export_state(other, 0)
    move = {"kind": "ability", "seat": 0, "cards": ["14-132"], "refs": [None], "names": ["Rivera Family Photo"]}
    status, detail, _ = hg.sim_check(before, move, after)
    assert status == "ok", detail


def test_hades_deal_answer_can_be_overridden():
    """The opponent's side of Hades - Looking for a Deal is a fixed rule in the sim; the check may flip it."""
    g = make_game(p0_hand=["10-56"], p1_play=[POOCH])
    probe = []
    hades = g.players[0].hand[0]
    act = next(a for a in g.legal_actions() if a[0] == "play" and a[1] == hades)
    hg._run_scripted(g, act, {}, probe)
    kinds = [k for k, _ in probe]
    assert "hades_tuck" in kinds
    n = kinds.index("hades_tuck")
    tucked = hg._run_scripted(g, act, {n: True}, [])
    kept = hg._run_scripted(g, act, {n: False}, [])
    assert len(tucked.players[1].play) == 0 and len(kept.players[1].play) == 1


def test_granted_ability_logged_on_the_character_using_it():
    """duels.ink logs Dumbo - Ninth Wonder's MAKING HISTORY on the Evasive character that exerts for it."""
    g = make_game(p0_play=["9-45", "14-47"])
    shadow = find(g, 0, "14-47")
    runs = [hg._run_scripted(g, a, {}, [], {"14-47"}) for a in g.legal_actions()
            if a[0] in ("ability", "gen_ability") and g.c(a[1]).def_id == "9-45"]
    used = next(h for h in runs if h.c(shadow).exerted)      # MAKING HISTORY, not Dumbo's own BREAKING RECORDS
    move = {"kind": "ability", "seat": 0, "cards": ["14-47"], "refs": [None], "names": ["Peter Pan's Shadow"]}
    status, detail, _ = hg.sim_check(export_state(g, 0), move, export_state(used, 0))
    assert status == "ok", detail


def _replay_file(tmp_path, frames_fn):
    """A tiny duels.ink replay: base snapshot from the sim game (player 1's view), then frames_fn's frames."""
    import gzip
    base = {"viewingAs": 1, "currentPlayer": 1, "firstPlayer": 1, "turnNumber": 3, "status": "playing",
            "myPlayer": {"hand": [], "field": [], "inkwell": [], "discard": [], "lore": 0, "deckCount": 20},
            "opponent": {"handCount": 0, "deckCount": 20, "field": [], "inkwell": [], "discard": [], "lore": 0}}
    rep = {"gameId": "g1", "winner": 1, "baseSnapshot": base, "baseSnapshotLogCount": 0}
    rep["frames"], rep["logs"] = frames_fn(base)
    path = tmp_path / "g1_p1.replay.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(rep, f)
    return str(path)


def test_card_named_only_in_the_answering_frames_log(tmp_path):
    """A play that opens a choice first logs CARD_PLAYED with the answer (the next RESPOND_TO_PROMPT frame);
    the move still gets its card."""
    def frames(base):
        logs = [{"id": "l1", "type": "CARD_PLAYED", "player": 1, "cardRefs": [{"id": POOCH, "name": "Pooch"}]}]
        return [
            {"seq": 1, "actionType": "PLAY_CARD", "player": 1, "logCountAfter": 0,
             "patch": [{"op": "add", "path": "/pendingPrompts", "value": [{"player": 1, "type": "choose"}]}]},
            {"seq": 2, "actionType": "RESPOND_TO_PROMPT", "player": 1, "logCountAfter": 1,
             "patch": [{"op": "replace", "path": "/pendingPrompts", "value": []}]},
        ], logs
    rec, ds = hg.build_replay_game(_replay_file(tmp_path, frames), sim=False)
    (d,) = ds
    assert d["action"]["kind"] == "play" and d["action"]["cards"] == [POOCH]


def test_opponent_side_value_row_leaves_out_the_hidden_hand():
    import human_data as hd
    from lorcana import encode as E
    g = make_game(p0_play=[JUDY], p1_play=[POOCH], p0_hand=[POOCH], p1_hand=[JUDY])
    nc = len(E.vocab()) + 1
    dense, sparse = E.encode(g, 1)
    assert any(i < nc for i in sparse)          # seat 1's own hand is in its normal encoding
    row = hd.opp_value_row(g, 0, 1.0)
    assert row[2] == 0.0 and row[0] == dense
    assert all(i >= nc for i in row[1]) and sorted(row[1]) == sorted(i for i in sparse if i >= nc)


def test_item_ability_that_logs_only_draws_is_named_by_the_item_that_left_play(tmp_path):
    def frames(base):
        base["myPlayer"]["items"] = [{"id": "1-200", "instanceId": "i1", "type": "item"}]
        logs = [{"id": "l1", "type": "CARD_DRAWN", "player": 1, "cardRefs": [{"id": JUDY}]}]
        return [{"seq": 1, "actionType": "ACTIVATE_ABILITY", "player": 1, "logCountAfter": 1,
                 "patch": [{"op": "remove", "path": "/myPlayer/items/0"},
                           {"op": "add", "path": "/myPlayer/discard/-", "value": {"id": "1-200"}}]}], logs
    rec, ds = hg.build_replay_game(_replay_file(tmp_path, frames), sim=False)
    (d,) = ds
    assert d["action"]["cards"] == ["1-200"] and d["action"]["refs"] == ["i1"]


def test_alternate_printings_map_to_the_core_card():
    """duels.ink's enchanted / alt-art ids (missing from the catalogue dump) play as the real card, not a stand-in."""
    from lorcana.cards import canon, CARDS
    assert canon("14-229") == "14-89" and CARDS["14-229"].name == "Max Goof"
    assert canon("1-216") == "9-188" and canon("3-D23-3") == "9-90"
    states = [{"cards": {"14-229": {"name": "Max Goof - Karaoke Star"}, "99-999": {"name": "Nobody"}}}]
    assert hg.sim_unknown(states) == ["99-999"]


def test_sung_song_keeps_its_singers():
    a = hg.action_from_duels({"type": "PLAY_CARD", "player": 1, "cardId": "9-26", "cardInstanceId": "s",
                              "cardName": "Circle of Life", "cardType": "action", "source": "hand",
                              "singers": [{"instanceId": "a", "cardName": "Tod - Clever Fox"},
                                          {"instanceId": "b", "cardName": "Chernabog - Unnatural Force"}]})
    assert a["kind"] == "play" and a["singers"] == ["a", "b"]
    assert a["singer_names"] == ["Tod - Clever Fox", "Chernabog - Unnatural Force"]
    assert "singers" not in hg.action_from_duels({"type": "PLAY_CARD", "player": 1, "cardId": "9-26"})


def test_move_log_is_kept_with_the_game(tmp_path):
    """The overlay's "moves" records (duels.ink's own log): kept once each, summarised, and the cards a player
    inked or played before we joined count as seen."""
    path, _ = _quest_log(tmp_path)
    e = lambda i, turn, player, typ, msg, cards=(): {
        "id": f"e{i}", "timestamp": 1000 + i, "turnNumber": turn, "player": player, "type": typ, "message": msg,
        "cardRefs": [{"id": c, "name": c} for c in cards]}
    entries = [e(0, 1, 2, "MULLIGAN", "Opponent mulliganed 3 cards"),
               e(1, 1, 1, "MULLIGAN", "You mulliganed 0 cards"),
               e(2, 1, 1, "TURN_START", "Your turn begins"),
               e(3, 1, 1, "CARD_INKED", "You added {card:0} to ink", ["10-5"]),
               e(4, 1, 1, "CARD_PLAYED", "You played {card:0} (cost 1)", [JUDY]),
               e(5, 1, 1, "TURN_END", "You ended your turn"),
               e(6, 1, 2, "CARD_DRAWN", "Opponent drew a card"),
               e(7, 1, 2, "CARD_INKED", "Opponent added {card:0} to ink", ["10-12"])]
    with open(path, "a") as f:
        f.write(json.dumps({"t": 5, "type": "moves", "entries": entries[:5]}) + "\n")
        f.write(json.dumps({"t": 6, "type": "moves", "entries": entries[3:]}) + "\n")   # entries 3 and 4 again
    rec, _ = _build(path)
    m = rec["move_log"]
    assert m["entries"] == 8 and m["turns"] == [1, 1] and m["first"] == 0
    assert m["mulligans"] == {"1": 3, "0": 0}
    assert [x[2] for x in m["moves"]] == ["MULLIGAN", "MULLIGAN", "CARD_INKED", "CARD_PLAYED", "TURN_END", "CARD_INKED"]
    assert m["moves"][2] == [1, 0, "CARD_INKED", ["10-5"]]
    seen0, seen1 = rec["players"][0]["deck_seen"], rec["players"][1]["deck_seen"]
    assert "10-5" in seen0 and seen0.count(JUDY) == 1      # Judy is on the board in the snapshots: not counted twice
    assert "10-12" in seen1


def test_no_move_log_in_older_logs(tmp_path):
    path, _ = _quest_log(tmp_path)
    rec, _ = _build(path)
    assert rec["move_log"] is None
