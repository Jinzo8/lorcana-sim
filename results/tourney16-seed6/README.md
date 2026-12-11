# 16-bot Bo3 tournament, seed 6 (2026-12-11)

Twin of `results/tourney16/` (same entries, decks, single-elimination Bo3 bracket, same code at 1317319); the only
difference is `--seed 6`, the league16 seed with the most earlier runs (original season 6 =
`league16-ten/season-5`, plus `league16-v2` and `league16-s6-fixed4`).

    cd rust && ./target/release/league_season --entries ../results/tourney16/entries.json --legs 0 --playoff 16 \
        --best-of 3 --seed 6 --out ../results/tourney16-seed6

37 games, 118 s on 4 cores. Champion MOOO-NOEXPOSE (mooo+search:expose=0, Amber/Steel), 6 seed, beat MOOO-SEARCH
(Detectives) 2-1 in the final. Full bracket in `standings.md`, games in `games.jsonl`.

## Against the earlier seed-6 runs

Game seeds are `seed*1e6 + 500000 + round*10000 + series*100 + game`, so 18 of these 37 games reuse a seed from the
old 8-team playoff, but none has the same two decks in the same seats (different bots, decks and bracket), so no
game is a replay. The comparison is by deck:

| deck | this run W-L | original season 6 W-L |
|---|---|---|
| amber-steel-worlds | 8-3 (champion) | 36-11 (77%, champion) |
| detectives-worlds | 7-3 (finalist) | 25-12 (68%) |
| circle-of-life-worlds (x3) | 9-6 | 13-17 (43%) |
| emerald-steel-mexico | 4-3 | 22-18 (55%) |
| amber-amethyst-glasgow | 3-3 | 22-22 (50%) |
| emerald-amethyst-red (x3) | 4-7 | 19-16 (54%) |
| amethyst-steel-ccq | 1-2 | 12-18 (40%) |
| princess-aggro-worlds | 1-2 | 32-17 (65%) |
| amethyst-ruby-glasgow | 0-2 | 17-18 (49%) |
| emerald-ruby-portugal (x3) | 0-6 | not in that league |

Script: compare `games.jsonl` against the old files by (seed, deck_a, deck_b, a_first) for exact matches and by deck
for win rates.
