"""P5 + P12: an opponent style pool for Optimus's rollouts.

Poker players model *who* they are playing; Optimus used to assume every opponent is a copy of itself. Here the
opponent in each rollout is drawn from a few play styles, each a set of evaluation-weight overrides for the
greedy rollout policy. The draw is weighted by how well each style explains what this opponent has done so far
(its public per-turn stats in PlayerState.turn_stats: quests, challenges, characters played, ink left unused).

Styles:
- self      our own weights (the old behaviour)
- racer     quests whenever it can, ignores threats
- control   challenges and removes first, weighs our lore heavily
- holder    keeps cards and ink back
- human     fitted from real duels.ink games by tools/human_model.py (lorcana/data/human_style.json), if present (P12)
"""
import json
import math
import os

STYLES = {
    "self": {"w": {}, "profile": {"quest_share": 0.72, "ink_left": 1.0, "chars": 1.0}},
    "racer": {"w": {"opp_mult": 0.6, "race": 9.0, "lore_h": 3.0, "threat_ahead": 0.3, "threat_behind": 0.25},
              "profile": {"quest_share": 0.9, "ink_left": 0.8, "chars": 1.2}},
    "control": {"w": {"opp_mult": 1.6, "opp_threat": 1.0, "threat_ahead": 0.9, "threat_behind": 0.7},
                "profile": {"quest_share": 0.5, "ink_left": 1.2, "chars": 0.9}},
    "holder": {"w": {"hand": 1.6, "ink": 0.9},
               "profile": {"quest_share": 0.7, "ink_left": 2.2, "chars": 0.7}},
}

_HUMAN_FILE = os.path.join(os.path.dirname(__file__), "data", "human_style.json")


def _load_human():
    try:
        with open(_HUMAN_FILE) as f:
            d = json.load(f)
        if d.get("games", 0) >= 5:
            return {"w": d.get("w", {}), "profile": d["profile"]}
    except (OSError, ValueError, KeyError):
        pass
    return None


class StyleModel:
    def __init__(self, which="pool"):
        if which in (True, "pool"):
            names = list(STYLES)
        elif isinstance(which, str):
            names = [which]
        else:
            names = list(which)
        self.styles = {n: STYLES[n] for n in names if n in STYLES}
        human = _load_human()
        if human and (which in (True, "pool") or "human" in names):
            self.styles["human"] = human
        if not self.styles:
            self.styles = {"self": STYLES["self"]}

    def posterior(self, g, o):
        """P(style | opponent o's finished turns). Each turn's quest share, unused ink and characters played
        are scored against each style's profile with simple Poisson / binomial likelihoods."""
        stats = g.players[o].turn_stats[-8:]   # recent turns matter most; styles can change with the game state
        logs = {}
        for n, st in self.styles.items():
            pr = st["profile"]
            q = min(0.97, max(0.03, pr["quest_share"]))
            lp = 0.0
            for quests, chals, chars, left in stats:
                if quests + chals:
                    lp += quests * math.log(q) + chals * math.log(1 - q)
                lam = max(0.1, pr["ink_left"])
                lp += left * math.log(lam) - lam - math.lgamma(left + 1)
                lam_c = max(0.1, pr["chars"])
                lp += chars * math.log(lam_c) - lam_c - math.lgamma(chars + 1)
            logs[n] = lp
        m = max(logs.values())
        z = sum(math.exp(v - m) for v in logs.values())
        return {n: math.exp(v - m) / z for n, v in logs.items()}

    def sample(self, g, o, rng, post=None):
        post = post or self.posterior(g, o)
        r, acc = rng.random(), 0.0
        for n, pv in post.items():
            acc += pv
            if r <= acc:
                return n, self.styles[n]["w"]
        n = next(iter(post))
        return n, self.styles[n]["w"]
