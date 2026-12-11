# Deck notes: deck knowledge every bot can use

`rust/data/deck_notes.json` holds what the sim has learned about piloting particular decks, as rules. Every
human-style bot built through the roster (`rust/src/bot/roster.rs`: CODY, MATT, MOOO, ZACH and any `+search` bot)
applies a note when **its own deck** shares at least `min_match` of the note's `signature` cards. Matching is by
cards, not deck names, so a list with a few swaps still gets the notes. The search bots get the notes through the
bot they wrap (move ranking, inking, effect choices); the rollouts inside the search don't use them.

- Turn off for one bot with `-notes` in its name: `mooo-notes`, `zach-notes`, `mooo-notes+search`.
- The `-v4` bots (`mooo-v4`, ...) and `bot_config` on its own (the parity tools such as `bottrace`) keep notes off,
  so they stay move for move with the Python bots.
- Code: `rust/src/bot/notes.rs`. Tests: `rust/tests/notes.rs`.

## Rule types

`vs` picks the matchups a rule applies to, from the opponent's colours as shown before the mulligan
(`lorcana/matchup.py` profile): `any`, `fast` (aggro share >= 0.5), `slow` (slow share >= 0.5) or `not_slow`.

| type | fields | effect |
| --- | --- | --- |
| `no_ink` | `cards` | keep these cards out of the inkwell while another card can be inked |
| `bias` | `kind`, `logit` | add `logit` to every move of that kind (`challenge`, `quest`, `play`, `sing`, ...) |
| `combo` | `first`, `then`, `from_turn`, `min_kill`, `logit` | from own turn `from_turn`, push `first` when `then` is in hand, still castable this turn, and the 1 + 2 damage would banish `min_kill`+ characters; push `then` onto 2+ damaged characters |
| `prefer` | `choice`, `cards` | for this effect choice (e.g. `play_from_discard`), take the first of these cards on offer |
| `want` | `cards`, `logit` | +logit to play one of these cards while no copy is in play, half of it to use its ability |
| `ink_plan` | `plan` | the deck's own inking and "choose and discard" answers, in place of the general ones (`leviathan`: `notes.rs` `leviathan_keep`) |
| `engine_first` | `cards`, `plan` | use these items' activated abilities before the rest of the turn (`always`, or `spare`: only while the biggest castable card stays castable; The Torn Corner only with 10+ in the discard; `to_turn` N: only on own turns up to N). `bot/enginefirst.rs`; not on for any deck (results/er-human: no gain) |

`ink_plan` also takes `mull_keep` (the cards the opening hand keeps one copy of; default Photo, Corner, Device, Tod)
and `keep` (card id -> keep value for a first copy, in place of `leviathan_keep`'s built-in one).
`LORCANA_DECK_NOTES=path` reads the notes from another file, so a changed note can be A/B tested without a rebuild.

Each rule carries a `why` with its evidence, and each deck a `left_out` list of what was tried and didn't help.

## Adding a deck

1. Study it: `rust/target/release/circle --out DIR --secs 300 --hero-deck <deck> --events`, then
   `python tools/circle_deck_cards.py DIR/games.jsonl` and `python tools/circle_deck_matchups.py DIR/games.jsonl`.
2. Add an entry to `decks` in `deck_notes.json`: `name`, `about`, 6-8 `signature` cards that define the deck (its
   engine, not generic staples), `min_match`, and the rules.
3. Add the deck to `notes_match_by_cards` in `rust/tests/notes.rs`, and check that no other pool deck matches.
4. Compare on the same deals: run `circle` with `--hero mooo` and `--hero mooo-notes`, then
   `python tools/circle_paired.py`.

## Decks

| note | signature | source |
| --- | --- | --- |
| `circle-of-life` | Circle of Life, Prince Phillip, Malicious Mean and Scary, To Wither a Flower, Milo, Chernabog, Akood et Emuti, Don Karnage (5 of 8) | Circle of Life notes (project files), 2026-12-10. Rules not yet tested as a set. |
| `emerald-ruby` | Olaf, The Leviathan, Retro Evolution Device, The Torn Corner, Rivera Family Photo, Roller Bob, Stegmutt, Prince Phillip, Malicious Mean and Scary, To Wither a Flower (5 of 10) | Emerald/Ruby notes (project files), 2026-12-10. `ink_plan` from the 20-game audit: Emerald/Ruby wins vs STARSCREEN on Circle of Life went from 33 to 63 of 180 (results/kriston-mcts-vs-starscreen). |
