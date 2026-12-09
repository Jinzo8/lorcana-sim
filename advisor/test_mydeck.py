"""Your real decklist from duels.ink's first snapshot (roomView.mySetup.deckCardIds), advisor/mydeck.py."""
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from lorcana.decks import DECKS

from . import mydeck, server
from .demo import sample_board_snapshot
from .facts import facts


def _live(snap):
    """A live-game snapshot: no deckOrder (only replays have it)."""
    snap = dict(snap, myPlayer=dict(snap["myPlayer"]))
    snap["myPlayer"].pop("deckOrder", None)
    return snap


def _first(snap, ids):
    return dict(snap, roomView={"viewingAs": snap.get("viewingAs", 1), "mySetup": {"deckCardIds": ids, "isReady": True}})


def test_remember_and_facts_use_the_real_list():
    mydeck.forget_all()
    snap = _live(sample_board_snapshot(seed=5))
    snap["id"] = "g-facts"
    ids = list(DECKS["circle-of-life-worlds"])
    assert facts(snap)["me"]["deck"]["inkable"] is None          # the bug: no list, no counts
    assert mydeck.remember(_first(snap, ids)) == ids
    real = mydeck.deck_for("g-facts")
    f = facts(snap, real)
    assert f["me"]["deck"]["inkable"] is not None and f["my_deck"] == "circle-of-life-worlds"
    assert mydeck.deck_in(snap) is None and mydeck.deck_for("other") is None


def test_deck_for_reads_the_game_log_after_a_restart(tmp_path):
    mydeck.forget_all()
    snap = _live(sample_board_snapshot(seed=5))
    ids = list(DECKS["porfiry"])
    (tmp_path / "g-log.jsonl").write_text(
        json.dumps({"type": "start"}) + "\n" + json.dumps({"type": "snapshot", "duels": _first(dict(snap, id="g-log"), ids)}) + "\n")
    assert mydeck.deck_for("g-log", str(tmp_path)) == ids
    assert mydeck.deck_for("g-none", str(tmp_path)) is None


def test_server_fills_my_deck_from_the_first_snapshot(tmp_path, monkeypatch):
    mydeck.forget_all()
    monkeypatch.setattr(server, "LOG_DIR", str(tmp_path))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    srv.verbose = False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"

    def post(path, body):
        req = urllib.request.Request(url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=120).read())
    try:
        snap = _live(sample_board_snapshot(seed=5))
        snap["id"] = "g-srv"
        post("/log", {"game_id": "g-srv", "type": "snapshot", "duels": _first(snap, list(DECKS["circle-of-life-worlds"]))})
        f = post("/facts", {"duels": snap})
        assert f["my_deck"] == "circle-of-life-worlds" and f["me"]["deck"]["inkable"] is not None
        a = post("/advise", {"duels": snap, "game_id": "g-srv", "ai": {"samples": 1}})
        assert a.get("my_deck_list") == 60 and a.get("my_deck") == "circle-of-life-worlds"
    finally:
        srv.shutdown()
