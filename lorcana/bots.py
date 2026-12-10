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
    # STARSCREEN (2026-12-09): ZACH plus the six principles from docs/fundamentals.md, weighed in every position
    # the search judges. General terms, no card or matchup rules:
    #   1 initiative     p_bodies: more characters in play = you choose the exchanges (the search's existing
    #                    "initiative" term, on for ZACH too, already rewards questers they can't banish)
    #   2 clocks         p_clock: lore per turn on board, ours minus theirs, on top of the turns-to-20 race term
    #   3 threat = life  p_threat: each opposing quester costs lore/turn x expected turns it keeps questing
    #   4 clean kills    p_bodies again: banish-and-survive swings the body count by one, a trade by zero
    #   5 earn quests    threat_ahead/behind lowered: an exerted character they can banish profitably is worth
    #                    less, so the search quests only when it is safe or the lore is worth the character
    #   6 flip to score  p_flip: the race counts more once their lore rate is no faster than ours, less before
    "starscreen": {"ai": "optimus", "kw": {"top_k": 2, "samples": 1, "adaptive": 0, "endgame_turns": 0,
                                           "all_challenges": False, "human_prior": 8.0, "human_cap": None,
                                           "human_policy": NET},
                   "w": {"p_bodies": 1.0, "p_clock": 1.5, "p_threat": 0.6, "p_flip": 0.3,
                         "threat_ahead": 0.5, "threat_behind": 0.35}},
    # KRISTON (2026-12-09): ZACH plus the start-of-turn principles assessment (lorcana/principles.py): before each
    # turn he works out both clocks, who has the initiative, each character's threat value, which questers are
    # safe and whether this is the turn to flip to scoring; the best principled challenge and quest join his
    # 2-candidate search, and every candidate is nudged by its principles bonus (1 lore = one close call)
    "kriston": {"ai": "optimus", "kw": {"top_k": 2, "samples": 1, "adaptive": 0, "endgame_turns": 0,
                                      "all_challenges": False, "human_prior": 8.0, "human_cap": None,
                                      "human_policy": NET, "principles": 1.0, "pv": 2, "core": 1.0}},
    # 2026-12-10 (Hayden): KRISTON and KRISTON-LITE weigh every principle of the full fundamentals doc (pv 2:
    # principles 1-17, ink and mulligan; lorcana/principles.py). The -v1 bots keep the six-principle version.
    "kriston-v1": {"ai": "optimus", "kw": {"top_k": 2, "samples": 1, "adaptive": 0, "endgame_turns": 0,
                                         "all_challenges": False, "human_prior": 8.0, "human_cap": None,
                                         "human_policy": NET, "principles": 1.0}},
    # KRISTON-LITE (2026-12-10): KRISTON without the search, so he runs on the Rust engine: MOOO (the human model's
    # top move, temp 0) plus the start-of-turn principles assessment (lorcana/principles.py), every move nudged by
    # principles x its bonus in logits per lore. Against MOOO the difference is the principles alone.
    "kriston-lite": {"ai": "human", "kw": {"temp": 0.0, "net_file": NET, "guard": True, "gain": 0.3, "trade": 2.0,
                                           "bias": {"challenge": 1.0}, "principles": 1.0, "pv": 2, "core": 1.0}},
    "kriston-lite-v1": {"ai": "human", "kw": {"temp": 0.0, "net_file": NET, "guard": True, "gain": 0.3, "trade": 2.0,
                                              "bias": {"challenge": 1.0}, "principles": 1.0}},
}

# How each bot uses the opponent's ink colours at the mulligan when a runner shows them (Game.reveal_colors,
# lorcana/matchup.py): CODY notices half the time, MOOO makes the textbook adjustment, MATT plays for tempo,
# ZACH folds the guess into his whole-hand search.
MULL_STYLE = {"cody": "casual", "mooo": "steady", "matt": "racer", "zach": "thinker", "starscreen": "thinker", "kriston": "thinker", "kriston-v1": "thinker", "kriston-lite": "steady", "kriston-lite-v1": "steady"}
# CODY, MOOO and MATT mulligan like duels.ink players (duels_mulligan.human_bottom: each card kept as often as
# people keep it), at their move temperatures: CODY samples like players, MOOO keeps a card when people mostly do,
# MATT in between. Their old checklist put back 0-1 cards a hand; people put back 3-4 (results/human-style/).
# ZACH keeps his whole-hand search, which already puts back ~3.
MULL_HUMAN = {"cody": 1.0, "mooo": 0.0, "matt": 0.5, "kriston-lite": 0.0, "kriston-lite-v1": 0.0}

ABOUT = {
    "cody": "casual: samples moves by real players' odds",
    "mooo": "steady: most common human move + fundamentals",
    "matt": "racer: human model, slight lean to quests",
    "zach": "thinker: small look-ahead + human instincts",
    "kriston": "ZACH + start-of-turn principles assessment",
    "kriston-v1": "KRISTON with the first six principles only",
    "kriston-lite": "KRISTON without the search: MOOO + principles",
    "kriston-lite-v1": "KRISTON-LITE with the first six principles only",
    "starscreen": "ZACH + six fundamentals: tempo, clocks, threat life, clean kills, safe quests, flip turn",
}


def bot_config(name):
    """The h2h_all.py config for a bot name (any case), or None."""
    c = BOTS.get(str(name).lower())
    if c is None:
        return None
    return {"ai": c["ai"], "kw": {k: (dict(v) if isinstance(v, dict) else v) for k, v in c["kw"].items()},
            **({"w": dict(c["w"])} if "w" in c else {}),
            "mull_style": MULL_STYLE.get(str(name).lower()), "mull_human": MULL_HUMAN.get(str(name).lower())}
