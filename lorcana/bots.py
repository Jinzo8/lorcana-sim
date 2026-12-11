"""Named human-like bots: four personas built on the human move model (lorcana/humannet.py, data/human_policy4.json,
fitted to real duels.ink players' moves), so human-style players can be played against each other.

    python h2h_all.py cody zach --games 200
    python tools/bot_league.py --games 96          # every bot vs every other bot + realism report

- CODY  casual:  samples each move from the human model's odds (temp 1.0), so he makes the slips real players make
- MOOO  steady:  always the move real players make most often in that spot (temp 0), the "typical" player, nudged
                 by the six fundamentals (lorcana/fundamentals.py)
- MATT  racer:   human model leaning a little toward questing and developing the board (temp 0.5)
- ZACH  thinker: a small look-ahead (2 candidates, 1 sample) where the human move model decides anything the search
                 sees no clear edge in: a good human, weaker than Optimus
"""

# Human move model the bots use. v4 (2026-12-09) adds the moves of players whose hand was hidden (the overlay's
# spectated games and the opponent seat of every replay) to v3's data: same on Hayden's own moves, +4.6 points
# top-1 on other players' moves (results/human-v4).
NET = "data/human_policy4.json"

BOTS = {
    # 2026-12-09 skill round (results/bots/skill-round.md): all three human bots got the same three additions, each
    # kept small enough that the human model still picks the move in most spots:
    #   guard  - quest for the win when ready characters reach 20; challenge away a lethal board (they used to sit on
    #            19 lore with a winning quest up, 28 games in the seed-60000 audit league)
    #   gain   - 0.3 x the move's one-step board gain added to log P_human: between moves people pick about equally
    #            often, the one that looks better wins
    #   trade  - challenges read like players count damage: + for "banish it and survive", - for "lose my character
    #            and leave theirs" (the audit saw CODY throw away 5.7% of his challenges)
    # plus a challenge lean, because the bots quest far more than real players (quest share 0.78-0.83 vs 0.66).
    "cody": {"ai": "human", "kw": {"temp": 1.0, "net_file": NET, "guard": True, "gain": 0.3, "trade": 2.0, "bias": {"challenge": 2.0}}},
    # MOOO plays the six fundamentals from the 2026-12-09 study on top (lorcana/fundamentals.py, weight 2 in
    # lore-equivalents; results/bots/fundamentals-tuning.md).
    "mooo": {"ai": "human", "kw": {"temp": 0.0, "net_file": NET, "guard": True, "gain": 0.3, "trade": 2.0, "bias": {"challenge": 1.0},
                                   "fund": 2.0}},
    # MATT's lean halved on 2026-12-09 (quest 0.8 -> 0.25): quest share 0.85 -> 0.78 (real players 0.66, MOOO 0.71).
    # Still the bot that leans most toward questing: his challenge lean is the smallest of the three.
    "matt": {"ai": "human", "kw": {"temp": 0.5, "net_file": NET, "bias": {"quest": 0.25, "play": 0.15, "challenge": 0.5},
                                   "guard": True, "gain": 0.3, "trade": 2.0}},
    # ZACH's search shrunk on 2026-12-09 so he is no longer Optimus: 2 candidates, 1 sample, no extra end-game or
    # close-call search, and an uncapped human prior at 8, so the human move wins whenever the search sees no
    # clear edge. Screen (48 games each): 35% vs Optimus, 71% vs MOOO.
    # 2026-12-09 (Hayden): deeper look-ahead (3 candidates, each played out 2 more turns: our next turn and their
    # reply) and the six fundamentals as a position term (lorcana/fundamentals.position, weight 1), tested as one
    # change: 53.8% +- 3.9 vs the previous ZACH over 320 games (results/bots/zach-deep-fund.md).
    "zach": {"ai": "optimus", "kw": {"top_k": 3, "samples": 1, "adaptive": 0, "endgame_turns": 0, "extra_turns": 2,
                                     "all_challenges": False, "human_prior": 8.0, "human_cap": None,
                                     "human_policy": NET, "fund": 1.0}},
    # 2026-12-11 (Hayden): DEVEN: the card-text roadmap (PRs 202-209) as one bot to test before merging: Optimus plus the
    # ability-aware scoring (step 7: W c_abil, tag_keep) and search over effect choices (step 8: search_targets
    # without boost targets, may_rollout). Everything else is Optimus as it is on main.
    "deven": {"ai": "optimus", "kw": {"feat": ["search_targets", "may_rollout"]},
                "w": {"c_abil": 0.0, "tag_keep": 1.0}},
    # 2026-12-11 retune (results/deven/tuning.md): every c_abil tried (0.05-0.25, board only, own characters only)
    # scored 47-48% against Optimus over 200 games; with c_abil off DEVEN plays Optimus even (49.5% +/- 1.7).
}

# How each bot uses the opponent's ink colours at the mulligan when a runner shows them (Game.reveal_colors,
# lorcana/matchup.py): CODY notices half the time, MOOO makes the textbook adjustment, MATT plays for tempo,
# ZACH folds the guess into his whole-hand search.
MULL_STYLE = {"cody": "casual", "mooo": "steady", "matt": "racer", "zach": "thinker"}
# CODY, MOOO and MATT mulligan like duels.ink players (duels_mulligan.human_bottom: each card kept as often as
# people keep it), at their move temperatures: CODY samples like players, MOOO keeps a card when people mostly do,
# MATT in between. Their old checklist put back 0-1 cards a hand; people put back 3-4 (results/human-style/).
# ZACH keeps his whole-hand search, which already puts back ~3.
MULL_HUMAN = {"cody": 1.0, "mooo": 0.0, "matt": 0.5}

ABOUT = {
    "cody": "casual: samples moves by real players' odds",
    "mooo": "steady: most common human move + fundamentals",
    "matt": "racer: human model, slight lean to quests",
    "zach": "thinker: small look-ahead + human instincts",
    "deven": "Optimus + card-text roadmap (ability scoring, effect-choice search)",
}


def bot_config(name):
    """The h2h_all.py config for a bot name (any case), or None."""
    c = BOTS.get(str(name).lower())
    if c is None:
        return None
    out = {"ai": c["ai"], "kw": {k: (dict(v) if isinstance(v, dict) else v) for k, v in c["kw"].items()},
           "mull_style": MULL_STYLE.get(str(name).lower()), "mull_human": MULL_HUMAN.get(str(name).lower())}
    if "w" in c:
        out["w"] = dict(c["w"])
    return out
