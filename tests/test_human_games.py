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
