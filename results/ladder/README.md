# Bot rating ladder

One scale for every bot version, kept here so versions add up over time. The current table is
[LADDER.md](LADDER.md). The tool is `rust/src/bin/ladder.rs`.

## Use

```
cd rust
CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 cargo build --release --target-dir /tmp/tgt --bin ladder
L=/tmp/tgt/release/ladder

# rate a new version (plays it against the gauntlet, then prints and rewrites LADDER.md)
$L add --name planner-v1 --bot "mooo+search:plan=race/stabilize/develop"

# several variants side by side, also against each other
$L add --name p1-on --bot "mooo+search+cfg:principles=1" --name p1-off --bot "mooo+search" --among

# cheaper: only some opponents, or fewer blocks (4 games each)
$L add --name quick --bot "kriston+search" --vs cody,matt,mooo --blocks 18

# two entries on the games they share (the sharp test for "did this change help?")
$L compare planner-v1 mooo+search

$L rate        # refit and rewrite LADDER.md from the games on file
```

`--bot` is any roster name (`rust/src/bot/roster.rs`): `+search:key=value` sets any SearchConfig field,
`+cfg:key=value` any numeric or on/off BotConfig field (`BotConfig::set` in `bot/human.rs`; a new feature flag
needs one line there). Behaviour that is not behind a flag is covered by the label: build the branch, add it
under a new label, commit the games file.

## What is fixed

- **Gauntlet** (`ladder.json`): cody, matt, mooo and mooo+search, as they played when they were rated. When a
  new feature becomes a default for every bot, pin the gauntlet to the old behaviour in `ladder.json`, so the
  games on file stay true. The pins so far: `-nodeep` (deep principles), `-noerl` (Emerald/Ruby combo line) and
  `-classic` (cody and matt before they got a search of their own) and `+cfg:mull_model=0` (the learned mulligan,
  results/mulligan-model). The labels `cody` and `matt` on the ladder
  therefore mean the classic bots; rate today's defaults under new labels. Replaying a sample after the pins
  reproduced 430 of 432 recorded games. On a branch where a feature is on but the pin is not in `ladder.json`
  yet, `--opp-suffix` adds it for one run.
- **Decks**: the 11 proven decks (`cards::PROVEN_DECKS`, the default pool of every sim): four control (Circle of
  Life, Emerald/Amethyst, Emerald/Ruby Portugal and Sky), three aggro (Amber/Steel, Princess, Emerald/Steel),
  four midrange (Detectives, Amethyst/Steel, Amethyst/Ruby, Amber/Amethyst). The archetype tags are a judgement
  call, kept in `ladder.json`. Each block of four games is one deck pairing on one seed: both bots pilot both
  decks, each seat once going first. There are 66 pairings; the default run plays 33 of them (a fixed shuffle),
  `--blocks 66` plays them all.
- **Seeds**: block b always uses seed `seed + b`, so every entry sees the same shuffles against the same bots.

## Reading it

- Ratings are Bradley-Terry on the Elo scale with `mooo` pinned at 1500. Deck strength and the edge for going
  first are fitted alongside, so they do not leak into the bot ratings.
- The 95% range resamples whole seed blocks. It is the range of the gap to the anchor; two entries that both
  played the gauntlet are compared much more tightly by `ladder compare`, which pairs their games one for one.
- "on control" is the entry's rating from the games where it piloted a control deck. That column is where
  control play shows up.

## Cost

Measured (4 cores): a game with one searching side takes about 7 to 10 core-seconds, a game between two
planner bots about a quarter of a second. The default run for one searching entry is 528 games (132 against
each gauntlet bot), about 25 minutes on 4 cores. `--vs cody,matt,mooo --blocks 16` is about 6 minutes and
still pairs with every other entry on those blocks; top it up later with the same command and more blocks
(games already on file are not replayed).

## Changing the deck pool

The decks are the `decks` list in `ladder.json` (name and archetype). After changing it, also change `seed`
there (say by 1000): blocks are numbered from the seed, so the new pairings get new game ids and never pair
with or overwrite the old ones. Old games still count toward the ratings (each game records its own decks),
but entries are only compared one for one on games from the same pool, so replay the gauntlet (`ladder init`)
and the entries that matter.

## Rules of the road

- A label is one version. `add` refuses to add games to a label from another commit, or with another bot name;
  use a new label (`--same-version` overrides, for when only unrelated code changed).
- Each label's games are in `games/<label>.jsonl`, written only by the run that added it, so branches adding
  different labels do not conflict. `entries.json` and `LADDER.md` can conflict; take both sides of
  `entries.json` and run `ladder rate`.
- If the gauntlet bots themselves change (a new default model, say), old games no longer describe the current
  bots. Either add the new behaviour under new labels and leave the gauntlet alone, or start a new season:
  move this folder aside and run `ladder init`.

## Taking a deck out

List it under `exclude_decks` in `ladder.json`. Its games stay on file but count for nothing in `rate` and
`compare`, and new runs skip its pairings. Every other block keeps its decks and seed, so nothing needs a
replay. The two Emerald/Ruby lists are out since 2026-12-10, until the bots pilot them better; delete them from
the list to bring them back.

## Seasons

- **Season 2 (this folder, from 2026-12-10)**: proven decks, seed 1001, after the turn planner became the
  default for bots without search.
- **Season 1** (`classic-2026-12-10/`): the classic 8-deck pool before the turn planner. Read it with
  `ladder rate --dir ../results/ladder/classic-2026-12-10`. Ratings are not comparable across seasons.
