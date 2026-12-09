"""duels.ink's decoy spectator states (fake "decoy-..." card ids) are not logged or used as games."""
import json
import os
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import human_games as hg  # noqa: E402
from advisor import server  # noqa: E402

DECOY = {"id": "g-decoy", "viewingAs": 1, "turnNumber": 11,
         "myPlayer": {"field": [{"card": {"id": "decoy-498896618-3"}, "instanceId": "decoy-498896618-3"}]}}
REAL = {"id": "g-real", "viewingAs": 1, "myPlayer": {"field": [{"card": {"id": "14-206"}, "instanceId": "a1"}]}}


def test_is_decoy_game():
    rec = lambda d: {"t": 1, "type": "snapshot", "duels": d}
    assert hg.is_decoy_game({"records": [rec(DECOY)]})
    assert hg.is_decoy_game({"records": [{"t": 1, "type": "decoy"}]})
    assert not hg.is_decoy_game({"records": [rec(REAL)]})


def test_server_does_not_log_decoy_snapshots(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "LOG_DIR", str(tmp_path))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    srv.verbose = False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/log"

    def post(body):
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=30).read())
    try:
        assert post({"game_id": "g-decoy", "type": "snapshot", "duels": DECOY}).get("decoy")
        post({"game_id": "g-decoy", "type": "snapshot", "duels": DECOY})
        recs = [json.loads(l) for l in open(tmp_path / "g-decoy.jsonl")]
        assert [r["type"] for r in recs] == ["decoy"]
        assert not post({"game_id": "g-real", "type": "snapshot", "duels": REAL}).get("decoy")
        assert [json.loads(l)["type"] for l in open(tmp_path / "g-real.jsonl")] == ["snapshot"]
    finally:
        srv.shutdown()
