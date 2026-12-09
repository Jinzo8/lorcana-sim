"""Named human-like bots: four personas built on the human move model (lorcana/humannet.py, data/human_policy3.json,
fitted to real duels.ink players' moves), so human-style players can be played against each other.

    python h2h_all.py cody zach --games 200
    python tools/bot_league.py --games 96          # every bot vs every other bot + realism report

- CODY  casual:  samples each move from the human model's odds (temp 1.0), so he makes the slips real players make
- MOOO  steady:  always the move real players make most often in that spot (temp 0), the "typical" player
- MATT  racer:   human model leaning toward questing and developing the board, away from challenges (temp 0.5)
- ZACH  thinker: Optimus's look-ahead with a strong human tie-break (human_prior 4, the most human-agreeing Optimus
                 setting in results/human-v3), so he plans like the AI but picks the human move among close options
"""

BOTS = {
    "cody": {"ai": "human", "kw": {"temp": 1.0}},
    "mooo": {"ai": "human", "kw": {"temp": 0.0}},
    "matt": {"ai": "human", "kw": {"temp": 0.5, "bias": {"quest": 0.8, "play": 0.3, "challenge": -0.6}}},
    "zach": {"ai": "optimus", "kw": {"human_prior": 4.0}},
}

ABOUT = {
    "cody": "casual: samples moves by real players' odds",
    "mooo": "steady: always the most common human move",
    "matt": "racer: human model leaning to quests and board",
    "zach": "thinker: look-ahead + strong human tie-break",
}


def bot_config(name):
    """The h2h_all.py config for a bot name (any case), or None."""
    c = BOTS.get(str(name).lower())
    if c is None:
        return None
    return {"ai": c["ai"], "kw": {k: (dict(v) if isinstance(v, dict) else v) for k, v in c["kw"].items()}}
