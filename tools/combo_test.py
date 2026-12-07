"""Combo test: Circle of Life (combo AI vs current default AI) against Porfiry, paired seeds.
Counts how often each Circle of Life combo fires in the real game (not in look-ahead clones).

python tools/combo_test.py --games 50 --out results/combo-test/x.jsonl
"""
import argparse, json, math, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game

MMS, WITHER, CIRCLE, PHILLIP, CHART_TOPPER = "10-97", "13-101", "9-26", "9-73", "9-77"
COMBO_KW = dict(feat="all", combos=True, combo_keep=True, w={"combo": 0.5})
ME = 0  # Circle of Life seat

_orig_do = Game.do


def _do(self, act):
    ev = getattr(self, "combo_ev", None)
    if ev is None or not self.logging or self.active != ME:
        return _orig_do(self, act)
    o = 1 - ME
    card = self.c(act[1]).def_id if act[0] in ("play", "sing", "shift") else None
    from_discard = card and self.cards[act[1]].zone == "discard"
    opp_before = len(self.chars(o))
    ph_before = sum(1 for u in self.chars(ME) if self.c(u).def_id == PHILLIP)
    t = self.turn
    try:
        return _orig_do(self, act)
    finally:
        killed = opp_before - len(self.chars(o))
        ph_after = sum(1 for u in self.chars(ME) if self.c(u).def_id == PHILLIP)
        rec = None
        if card in (MMS, WITHER, CIRCLE):
            rec = {MMS: "malicious", WITHER: "wither", CIRCLE: "circle"}[card]
        if act[0] == "quest" and self.c(act[1]).def_id == CHART_TOPPER:
            rec = "chart_topper_quest"
        if rec:
            ev.append({"t": t, "e": rec, "kill": killed, "how": act[0]})
        if from_discard and card and card != CIRCLE:
            ev.append({"t": t, "e": "replay_from_discard", "card": card, "kill": killed})
        if ph_after > ph_before:
            ev.append({"t": t, "e": "phillip_enters", "kill": killed,
                       "via": "circle" if card == CIRCLE else act[0]})


Game.do = _do


def play(args):
    seed, first, arm = args
    kw = COMBO_KW if arm == "combo" else {}
    g = Game([DECKS["circle-of-life-worlds"], DECKS["porfiry"]],
             [LookaheadPolicy(seed * 31 + 1, **kw), LookaheadPolicy(seed * 31 + 2)], seed=seed, first=first, log=True)
    g.combo_ev = []
    w = g.play_game()
    return {"arm": arm, "seed": seed, "first": first, "winner": w, "turns": g.turn,
            "lore": [g.players[0].lore, g.players[1].lore], "events": g.combo_ev, "log": g.log_lines}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=50)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--arms", default="combo,base")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    jobs = [(a.seed * 100000 + i, i % 2, arm) for arm in a.arms.split(",") for i in range(a.games)]
    with mp.Pool(os.cpu_count()) as pool, open(a.out, "w") as f:
        for r in pool.imap_unordered(play, jobs):
            f.write(json.dumps(r) + "\n"); f.flush()
