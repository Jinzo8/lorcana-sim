"""Your real decklist, read from duels.ink.

duels.ink sends your whole 60-card list once, in the first game snapshot only:
roomView.mySetup.deckCardIds. Later snapshots drop roomView, so without remembering it the
overlay only ever sees your hand and board, never your list (live games have no deckOrder;
only replays do). The server remembers the list per game id here, and falls back to the
game's own log (data/live-games/<game id>.jsonl) after a server restart mid-game.

    remember(snap)            -> the list if this snapshot carries it, else None
    deck_for(game_id, log_dir) -> the remembered list for that game, or None
"""

import json
import os
import re
import threading
from collections import OrderedDict

_lock = threading.Lock()
_decks = OrderedDict()   # game id -> [card ids], or None once its log was searched without finding one
_MAX = 64


def deck_in(snap):
    """The 60-ish card list in a duels.ink snapshot (roomView.mySetup.deckCardIds), or None."""
    if not isinstance(snap, dict):
        return None
    rv = snap.get("roomView")
    setup = rv.get("mySetup") if isinstance(rv, dict) else None
    ids = setup.get("deckCardIds") if isinstance(setup, dict) else None
    if isinstance(ids, list) and len(ids) >= 40 and all(isinstance(c, str) and c for c in ids):
        return list(ids)
    return None


def remember(snap):
    ids = deck_in(snap)
    gid = snap.get("id") if isinstance(snap, dict) else None
    if ids and gid:
        _keep(str(gid), ids)
    return ids


def _keep(gid, ids):
    with _lock:
        _decks[gid] = ids
        _decks.move_to_end(gid)
        while len(_decks) > _MAX:
            _decks.popitem(last=False)


def deck_for(game_id, log_dir=None):
    if not game_id:
        return None
    gid = str(game_id)
    with _lock:
        if gid in _decks:
            return list(_decks[gid]) if _decks[gid] else None
    if not log_dir:
        return None
    path = os.path.join(log_dir, re.sub(r"[^A-Za-z0-9_.-]", "_", gid)[:80] + ".jsonl")
    try:
        with open(path) as f:
            for line in f:
                if "deckCardIds" not in line:
                    continue
                try:
                    ids = deck_in(json.loads(line).get("duels"))
                except ValueError:
                    continue
                if ids:
                    _keep(gid, ids)
                    return list(ids)
    except OSError:
        pass
    _keep(gid, None)   # don't read the log again on every request
    return None


def forget_all():
    with _lock:
        _decks.clear()
