"""Local advice server for the duels.ink overlay extension.

    python -m advisor.server            # listens on http://127.0.0.1:8765

POST /advise   body: game state JSON (see advisor/state.py) -> advice JSON (see advisor/advise.py)
POST /log      body: {"game_id", "type": "snapshot"|"result"|..., ...} -> appended to the game's log
GET  /decks    known decklists
GET  /health   "ok"
GET  /demo     a test page that feeds a sample position to the extension's overlay
Only listens on localhost. No dependencies beyond the standard library.
"""
import argparse
import json
import os
import re
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from lorcana.decks import DECKS

from .advise import advise

HERE = os.path.dirname(os.path.abspath(__file__))
# Every real game is logged here (one JSONL file per game) so the sim can learn from it later:
# state snapshots as the game goes, each piece of advice, and the result.
# See docs/live-game-logs.md for the format.
LOG_DIR = os.environ.get("LORCANA_LOG_DIR", os.path.join(os.path.dirname(HERE), "data", "live-games"))
_log_lock = threading.Lock()


def log_event(game_id, rec):
    if not game_id:
        return
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(game_id))[:80]
    os.makedirs(LOG_DIR, exist_ok=True)
    rec = {"t": time.time(), **rec}
    with _log_lock, open(os.path.join(LOG_DIR, safe + ".jsonl"), "a") as f:
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self._send(204, b"")

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"ok": True})
        if self.path == "/decks":
            return self._send(200, sorted(DECKS))
        if self.path == "/demo-state.json":
            from .demo import sample_state
            return self._send(200, sample_state())
        if self.path.startswith("/demo"):
            with open(os.path.join(HERE, "demo.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path not in ("/advise", "/log"):
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/log":
                gid = body.pop("game_id", None)
                log_event(gid, body)
                return self._send(200, {"ok": True})
            state = body
            ai = state.pop("ai", None)
            gid = state.pop("game_id", None)
            state.pop("_meta", None)
            adv = advise(state, ai=ai)
            log_event(gid, {"type": "advice", "state": state, "advice": adv})
            self._send(200, adv)
        except Exception as e:   # report, don't crash the server mid-game
            traceback.print_exc()
            self._send(400, {"error": f"{type(e).__name__}: {e}"})

    def log_message(self, fmt, *args):
        if self.server.verbose:
            super().log_message(fmt, *args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    srv.verbose = args.verbose
    print(f"Lorcana advisor listening on http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
