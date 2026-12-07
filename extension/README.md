# duels.ink move advisor (Chrome extension)

Shows the lorcana-sim AI's suggested move in a small overlay while you play on duels.ink.
**Advisory only:** it reads the game, it never clicks, plays or sends anything for you.

```
duels.ink page ──(game traffic, read-only)──> extension ──> local advice server ──> sim AI (lorcana/ai.py)
                                               overlay <── best move + suggested turn
```

The overlay is a thin client: all the thinking happens in the Python sim, so every AI upgrade
in `lorcana/` shows up in the overlay without touching the extension.

## Setup (once)

1. Start the advice server from the repo root (Python 3.10+, no dependencies):
   `python -m advisor.server`  → listens on http://127.0.0.1:8765 (local only).
2. In Chrome open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**
   and pick this `extension/` folder.
3. Check it works: open http://127.0.0.1:8765/demo and click
   "Send as a made-up game frame". The overlay should show a suggested move.

## Playing

Open a game on duels.ink. The overlay (top right, drag it by its title) shows:
- the best move now, and the AI's suggested order for the rest of your turn;
- "Other options" with the score of each alternative;
- a warning when the game has cards the sim doesn't know yet (they're played as plain stand-ins).

Under **Settings & capture** pick your deck and your opponent's (it fills in your library and
guesses their hand from the list), or which seat is yours if it guesses wrong.

## Reading duels.ink's game data

duels.ink has no public API, so the extension listens to the page's own WebSocket traffic and
JSON responses. `adapter.js` has a generic reader (JSON, Socket.IO and MessagePack frames; finds
two players with hand / inkwell / play / discard zones; cards by duels.ink id like `14-9`).
If the overlay says "no game state recognised", click **Save capture** after a few turns and
share the file: it holds the raw frames, which is what's needed to add an exact duels.ink
mapping to `KNOWN_FORMATS` in `adapter.js`. Captures include your game data only (no passwords:
those aren't sent over the game socket), but have a look before sharing.

## Game logs (for getting smarter over time)

Every game the overlay sees is logged by the server to `data/live-games/<game>.jsonl`: state
snapshots as the game goes, every piece of advice with the position it was given for, and the
result when the page reports one. See `docs/live-game-logs.md`. Commit or upload these files to
let the sim learn from real games.
