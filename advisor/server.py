"""Local advice server for the duels.ink overlay extension.

    python -m advisor.server            # listens on http://127.0.0.1:8765

POST /advise   body: game state JSON (see advisor/state.py) -> advice JSON (see advisor/advise.py)
POST /log      body: {"game_id", "type": "snapshot"|"result"|..., ...} -> appended to the game's log
POST /flag     body: {"game_id", "note", "advice", "duels" or "state"} -> a "this looks wrong" moment,
               appended to data/flagged/flags.jsonl for later review (python -m advisor.flags)
GET  /decks    known decklists
GET  /health   "ok"
GET  /demo     a test page that feeds a sample position to the extension's overlay
GET  /demo-mulligan.json?seed=&deck=   a duels.ink-style mulligan snapshot for /demo (card pictures at /demo-card/<id>.svg)
GET  /demo-board.json?seed=   a duels.ink-style mid-game snapshot for trying the hover info on /demo
GET  /review   upload a duels.ink .replay.gz and see the AI's moves next to yours
POST /review   body: .replay.gz bytes -> {"markdown": review}
POST /facts    body: {"duels": <snapshot>, "my_deck"?, "opp_deck"?, "opp_inked"?} -> deck/discard counts and warnings
               for the overlay's hover info (advisor/facts.py; counting only, no AI)
POST /advise also takes {"duels": <raw duels.ink snapshot>, "my_deck"?, "opp_deck"?}
--brain <braincana v0 run folder>: /advise answers also carry BRAIN's view under "brain" (advisor/brain_bridge.py)
POST /brain    body: {"duels": <snapshot>} -> {"brain": BRAIN's view alone} (null without --brain), for a prompt on
               screen, when the overlay asks no advice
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
from urllib.parse import parse_qs, urlparse

from lorcana.decks import DECKS

from .advise import advise
from .duels import to_state, track_discounts
from .mydeck import deck_for, remember

# Since 2026-12-08 duels.ink sends spectators decoy game states: made-up card ids ("decoy-<n>-<k>"),
# turn numbers that jump around, and no live updates. They are not real games, so they are not logged.
DECOY_RE = re.compile(r'"decoy-[0-9]')
_decoy_games = set()
BRAIN = None   # advisor.brain_bridge.Bridge when started with --brain


def has_decoys(v):
    return bool(DECOY_RE.search(v if isinstance(v, str) else json.dumps(v)))

HEAVY = {"imageUrl", "imageSmallUrl", "flavorText", "rulesText", "foil", "tcgplayer", "franchises",
         "specialAbilities", "preferences", "playerRanks", "triggerBagView"}


def slim(v):
    """A duels.ink snapshot without images, card text and other bulk (for the game logs)."""
    if isinstance(v, dict):
        return {k: slim(x) for k, x in v.items() if k not in HEAVY}
    if isinstance(v, list):
        return [slim(x) for x in v]
    return v


def review_bytes(raw):
    import gzip
    import tempfile
    from .review import review, to_markdown
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as f:
        f.write(raw)
    try:
        return to_markdown(*review(f.name))
    finally:
        os.unlink(f.name)

HERE = os.path.dirname(os.path.abspath(__file__))
# Every real game is logged here (one JSONL file per game) so the sim can learn from it later:
# state snapshots as the game goes, each piece of advice, and the result.
# See docs/live-game-logs.md for the format.
LOG_DIR = os.environ.get("LORCANA_LOG_DIR", os.path.join(os.path.dirname(HERE), "data", "live-games"))
FLAG_FILE = os.environ.get("LORCANA_FLAG_FILE", os.path.join(os.path.dirname(HERE), "data", "flagged", "flags.jsonl"))
_log_lock = threading.Lock()


def log_event(game_id, rec):
    if not game_id:
        return
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(game_id))[:80]
    os.makedirs(LOG_DIR, exist_ok=True)
    rec = {"t": time.time(), **rec}
    with _log_lock, open(os.path.join(LOG_DIR, safe + ".jsonl"), "a") as f:
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")


def save_flag(body):
    """A moment the player marked as 'this looks wrong': position, the advice shown, and their note."""
    rec = {"t": time.time(), "game_id": body.get("game_id"), "note": (body.get("note") or "")[:2000],
           "advice": body.get("advice")}
    if isinstance(body.get("duels"), dict):
        rec["state"] = to_state(body["duels"])
        rec["duels"] = slim(body["duels"])
    elif isinstance(body.get("state"), dict):
        rec["state"] = body["state"]
    os.makedirs(os.path.dirname(FLAG_FILE), exist_ok=True)
    with _log_lock, open(FLAG_FILE, "a") as f:
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")
    log_event(body.get("game_id"), {"type": "flag", "note": rec["note"]})
    return rec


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
        if self.path.startswith("/demo-mulligan.json"):
            from .demo import sample_mulligan_snapshot
            q = parse_qs(urlparse(self.path).query)
            return self._send(200, sample_mulligan_snapshot(int((q.get("seed") or ["3"])[0]), (q.get("deck") or ["porfiry"])[0]))
        if self.path.startswith("/demo-board.json"):
            from .demo import sample_board_snapshot
            q = parse_qs(urlparse(self.path).query)
            return self._send(200, sample_board_snapshot(seed=int((q.get("seed") or ["5"])[0])))
        if self.path.startswith("/demo-card/"):
            from .demo import demo_card_svg
            cid = os.path.basename(urlparse(self.path).path)[:-4] if self.path.endswith(".svg") else ""
            return self._send(200, demo_card_svg(cid), "image/svg+xml")
        if self.path.startswith("/review"):
            with open(os.path.join(HERE, "review.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path.startswith("/demo"):
            with open(os.path.join(HERE, "demo.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path not in ("/advise", "/log", "/review", "/flag", "/facts", "/brain"):
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(n)
            if self.path == "/review":
                return self._send(200, {"markdown": review_bytes(raw)})
            body = json.loads(raw or b"{}")
            if self.path == "/flag":
                save_flag(body)
                return self._send(200, {"ok": True})
            if self.path == "/facts":
                from .facts import facts
                if not isinstance(body.get("duels"), dict):
                    return self._send(400, {"error": "needs a duels.ink snapshot"})
                remember(body["duels"])
                my_deck = deck_for(body["duels"].get("id"), LOG_DIR) or body.get("my_deck")
                return self._send(200, facts(body["duels"], my_deck, body.get("opp_deck"), body.get("opp_inked")))
            if self.path == "/brain":
                # BRAIN's view alone, for a prompt on screen (the overlay asks no advice then): its answer to the
                # choice, from the same bridge and cache as /advise, so the snapshot joins the game's history once
                if not isinstance(body.get("duels"), dict):
                    return self._send(400, {"error": "needs a duels.ink snapshot"})
                return self._send(200, {"brain": BRAIN.ask(slim(body["duels"])) if BRAIN else None})
            if self.path == "/log":
                gid = body.pop("game_id", None)
                if any(isinstance(body.get(k), dict) and has_decoys(body[k]) for k in ("duels", "state", "last_state")):
                    if gid not in _decoy_games:   # one marker per game instead of fake snapshots
                        _decoy_games.add(gid)
                        log_event(gid, {"type": "decoy", "note": "duels.ink sent decoy (fake) game data; not logged"})
                    return self._send(200, {"ok": True, "decoy": True})
                if isinstance(body.get("duels"), dict):
                    remember(body["duels"])
                    track_discounts(body["duels"])
                    body["state"] = to_state(body["duels"])
                    body["duels"] = slim(body["duels"])
                    if BRAIN and body.get("type") == "snapshot":
                        BRAIN.seen(body["duels"])
                log_event(gid, body)
                return self._send(200, {"ok": True})
            ai = body.pop("ai", None)
            gid = body.pop("game_id", None)
            if isinstance(body.get("duels"), dict):
                # raw duels.ink snapshot from the extension: map it here, so mapping fixes
                # only need a server restart, not an extension update
                track_discounts(body["duels"])
                state = to_state(body["duels"])
                for k in ("my_deck", "opp_deck"):
                    if body.get(k):
                        state[k] = body[k]
                if body.get("me") in (0, 1):
                    state["me"] = body["me"]
                gid = gid or state.get("game_id")
                # your real list from duels.ink (sent once at game start) beats a deck picked in settings
                remember(body["duels"])
                real = deck_for(body["duels"].get("id") or gid, LOG_DIR)
                if real:
                    if isinstance(state.get("my_deck"), str):
                        state["my_deck_name"] = state["my_deck"]
                    state["my_deck"] = real
            else:
                state = body
                state.pop("_meta", None)
            adv = advise(state, ai=ai)
            if BRAIN and isinstance(body.get("duels"), dict):
                adv = dict(adv, brain=BRAIN.ask(slim(body["duels"])))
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
    ap.add_argument("--brain", help="a braincana v0 run folder: add BRAIN's view to each answer")
    ap.add_argument("--brain-device", default="cpu")
    args = ap.parse_args()
    if args.brain:
        global BRAIN
        from .brain_bridge import Bridge
        BRAIN = Bridge(args.brain, args.brain_device)
        print(f"BRAIN's view on, from {args.brain}")
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    srv.verbose = args.verbose
    print(f"Lorcana advisor listening on http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
