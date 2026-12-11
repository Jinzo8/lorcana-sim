# duels.ink move advisor (Chrome extension)

Shows the lorcana-sim AI's suggested move in a small overlay while you play on duels.ink.
**Advisory only:** it reads the game, it never clicks, plays or sends anything for you.

```
duels.ink page ──(game traffic, read-only)──> extension ──> local advice server ──> sim AI (lorcana/ai.py)
                                               overlay <── best move + suggested turn
```

The overlay is a thin client: all the thinking happens in the local server, so every AI upgrade
shows up in the overlay without touching the extension.

**Which AI picks the move (since 2026-12-10):** the Rust search, MOOO + search (`rust/src/bin/advise.rs`,
`rust/src/bot/search.rs`), picks the move and the rest-of-turn plan, and its rollout win chances fill "Other
options" (shown as %). Everything else stays in Python: the mulligan call, matchup tips, "What I'm thinking", hover
info and warnings. Build it once with `cd rust && cargo build --release`. If the build is missing or out of date,
or `LORCANA_ENGINE=python` is set, the overlay uses the Python AI (Optimus, `LookaheadPolicy`) as before.
The overlay's bot is `mooo+turnplan+search:sims=100,lines=true,info_first=0.01,punish=1` (MOOO + search with the turn planner under it, 100 rollouts a decision, about 0.5 s on early turns, plus SEGHER's set-up lines and the draw-first and hold-back checks of `results/hold-back/`; since 2026-12-11, see `results/overlay-lines/`). Settings after `+search:` are separated by commas. `LORCANA_ADVISE_BOT=mooo+search` gives the old one; `LORCANA_ADVISE_BOT=zach` picks another roster bot with a search. Why: on the same 96 deals against the same
opponent (MOOO v4), MOOO + search won 69.8% and Optimus 60.4% (`results/advisor-rust/`), and it answers in
about 0.3 to 5 s instead of 7 to 12 s.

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
- a warning when the game has cards the sim doesn't know yet (they're played as plain stand-ins);
- during your mulligan, a keep / put back call for every card with the numbers behind it, and the
  next-best mulligan choices with their estimated win chance. The same call is also shown as a green
  **Keep** or red **Put back** badge on each card of your hand on the page, with the win-chance change
  from putting back only that card (turn off under Settings; try it with the third button on /demo);
- **Hover info**: hover a card, a deck or a discard pile on the page for counts that are hard to keep
  track of (from `advisor/facts.py`, counting only):
  - a card: copies left in its owner's deck, the chance the next draw is one, and copies in its owner's discard;
  - a deck: inkable vs uninkable cards left and the chance the next draw is inkable, plus songs left when
    that deck's original list has more than 7 songs;
  - a discard pile: how many characters, actions, items and locations are in it.
  - the opponent's inkwell: every card they've been seen inking this game. duels.ink shows a card face up
    the turn it's inked; the overlay remembers it after it turns face down (this also sharpens the
    opponent's deck estimates).
  Your deck comes from your real 60-card list: duels.ink sends it once, in the game's first snapshot
  (`roomView.mySetup.deckCardIds`), and the server remembers it for the rest of the game (also across a
  server restart, from the game's log). Live games don't send your deck order, so your counts are your
  list minus every card of yours seen; they are exact only from a replay (`deckOrder`). The opponent's is
  an estimate from their deck list (picked in Settings or guessed from the cards seen) and is labelled as one. Turn it off under Settings;
  try it with the "Mid-game board" button on /demo;
- **Warnings** at the top of the panel: you have lethal this turn, the opponent has lethal next turn
  (their lore plus what their characters can quest for), and you haven't inked yet this turn;
- **Opponent's mulligan**: how many cards they put back, shown until both players have taken a turn
  (read from duels.ink's game log entries);
- **Cards to expect next turn**: the opponent's cards they could afford next turn, with the chance
  they already hold one (an estimate from their deck list);
- **What I'm thinking**: the AI's live reasoning for this position (lethal-on-board checks, rollout scores of its
  pick vs the runner-up, what its line leaves exposed, their questers, what they may play next);
- **Matchup tips**: what the sims already learned about your deck and this matchup (from
  `docs/playbook.md` and the learned mulligan model), kept separate from the live reasoning;
- **This looks wrong**: saves the position, the suggestion and its reasoning plus your note to
  `data/flagged/flags.jsonl`. Read them back with `python -m advisor.flags` (`--rerun` asks the
  current AI again, to check whether a fix changed its answer).

**A− / A+** in the title bar change the overlay's size (remembered).

Your own decklist is read from duels.ink automatically (see Hover info above), so "My deck" under
**Settings & capture** is only a fallback for when the game started before the overlay was loaded.
Pick your opponent's deck there (it guesses their hand from the list), or which seat is yours if it guesses wrong.

## Reading duels.ink's game data

duels.ink has no public API, so the extension listens to the page's own WebSocket traffic and
JSON responses (read-only). duels.ink's format was worked out from a real replay: the client gets
one snapshot of the game from its own seat (`viewingAs`, `currentPlayer`, `myPlayer`, `opponent`,
`pendingPrompts`, ...) and then JSON-Patch updates. The extension keeps that snapshot current and
sends it to the local server, which maps it into the sim in `advisor/duels.py`. So a fix to the
mapping only needs a server restart, not a new extension.

If duels.ink's live socket turns out to wrap things differently from its replays, the generic
reader in `adapter.js` is the fallback. If the overlay says "no game state recognised", or the
badges or hover info don't find the cards, click **Save capture** after a few turns and share the file
(it holds the raw frames and an outline of the page's card elements; no passwords).

What the overlay handles: your mulligan (the learned per-deck mulligan model), every main-phase
decision, "finish the choice on screen" while duels.ink waits on a target or trigger choice, and
the opponent's turn. It dims a suggestion once the board has changed since it was made.
Items and locations aren't simulated yet, and cards the sim doesn't implement are played as
plain characters with their printed stats and keywords (the overlay lists them).

## Watching other players' games (spectate)

**Not usable since 2026-12-08:** duels.ink now sends spectators decoy game states (made-up `decoy-...` card ids,
turn numbers that jump around, no live updates), so spectated games look paused and are not the real game. The
server no longer logs them (it writes one `"type": "decoy"` line per game instead), `tools/human_games.py` skips any
such game, and the overlay says so on the page. Keep Auto-watch off and use downloaded replays (`data/replays/`)
for real games. The rest of this section describes how it worked before.

Open any live game from duels.ink's home page (Live Games). On a `/spectate/` page the overlay never gives advice;
it logs the game with every move exactly as duels.ink reports it (both players), the players' ratings, and the
result, to `data/live-games/<game id>.jsonl`. It watches player 1's seat, or the player named in `?focus=`, or
the seat picked under "I am player".

**Auto-watch top games** (Settings & capture, off by default): when a spectated game ends, the overlay opens the
highest-rated live game at or above **min rating** (default 2200) that has just started, else one still far from
the end, about 4 seconds after the result (before duels.ink's own 10-second "next game" countdown). If none
qualifies it looks again every 30 seconds; duels.ink's own countdown may move you first. Leave a tab open on a
spectate page with the advice server running and it keeps collecting games.

**Start without picking games:** open `https://duels.ink/?autowatch`. The tab turns Auto-watch on and opens the
best live game (at or above min rating) that no other tab is watching. Open it in several tabs to watch several
games; the plain home page never navigates by itself.

**Format:** Auto-watch only picks games whose duels.ink queue starts with the "format" box (default `S14`, Core
Set 14: S14-BO1 / S14-BO3). Clear the box to watch any format. To build the dataset from S14 games only, run
`python tools/human_games.py --queue S14`. Downloaded replays (`data/replays/**`) get their format, first
player and ratings from `match-history.json` there; S14 includes ranked BO1/BO3 and Core + Set 14 quick play (S14-QP).

**Several games at once:** open a few spectate tabs (different games), or several `?autowatch` tabs, with Auto-watch on. Each tab claims the game
it shows (shared through the extension's storage, renewed every minute, dropped 5 minutes after the tab closes or
moves on), and a tab looking for its next game skips games another tab holds, so tabs never pile onto the same
game. Every game has its own log file. duels.ink limits how many games one account may spectate
(`SPECTATE_LIMIT_REACHED`); start with 3 tabs. Turn the dataset into training data
with `python tools/human_games.py`.

**Background tabs:** watched tabs keep running while they are not in front. On spectate pages and the `?autowatch`
tab the overlay tells the page it is always visible and keeps its animation frames running on a timer while the
tab is hidden (your own games are left alone). If Chrome's Memory Saver is on, add `duels.ink` under
Settings > Performance > "Always keep these sites active", or Chrome may unload watched tabs.

## Replay review

Open http://127.0.0.1:8765/review (with the server running) and pick a `.replay.gz` downloaded
from duels.ink. For each of your turns it shows the AI's plan next to what you did, and marks
the moves where it would have played differently. Same thing from the command line:
`python -m advisor.review game.replay.gz --out review.md`.

## Game logs (for getting smarter over time)

Every game the overlay sees is logged by the server to `data/live-games/<game>.jsonl`: state
snapshots as the game goes, every piece of advice with the position it was given for, and the
result when the page reports one. See `docs/live-game-logs.md`. Commit or upload these files to
let the sim learn from real games.

## Spectator mode (data only)

"Settings & capture" -> **Spectating (log only)**: when watching someone else's game, the overlay logs both players for the human-opponent model and never asks for advice. See `docs/live-game-logs.md`.
