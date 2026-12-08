"""Play games with invariant checks on every action (current engine).
python tools/rules_audit.py --games 400 [--ai greedy|optimus|megatron]"""
import argparse, collections, multiprocessing as mp, os, random, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lorcana.engine import Game, GameOver
from lorcana.decks import DECKS
from lorcana.ai import GreedyPolicy, LookaheadPolicy
from lorcana.mcts import MCTSPolicy

ISSUES = collections.Counter()
EX = {}


def flag(g, k, msg):
    if g.policies and getattr(g, "_audit", False):
        ISSUES[k] += 1
        EX.setdefault(k, []).append(msg) if len(EX.get(k, [])) < 3 else None


_do = Game.do
_end = Game.end_turn


def do(self, act):
    if getattr(self, "_audit", False):
        p = self.active
        k = act[0]
        if k == "ink":
            if self.players[p].inked:
                flag(self, "second ink from hand in one turn", (self.turn, self.name(act[1])))
        if k == "quest" and self.lore_value(act[1]) <= 0:
            flag(self, f"AI {type(self.policies[p]).__name__}: quested for 0 lore", (self.turn, self.name(act[1])))
        if k == "end":
            playable = [a for a in self.legal_actions() if a[0] in ("play", "shift")]
            if playable and self.ink_available(p) >= 2:
                flag(self, f"AI {type(self.policies[p]).__name__}: ended turn with 2+ ink and a playable card",
                     (self.turn, self.ink_available(p), self.name(playable[0][1])))
        if k in ("quest", "challenge"):
            u = act[1]; c = self.c(u)
            if c.exerted:
                flag(self, f"{k} with an exerted character", (self.turn, self.name(u)))
            if c.entered_turn >= self.turn and not self.has_rush(u) and k == "challenge":
                flag(self, "challenge with a wet (just played) character, no Rush", (self.turn, self.name(u)))
            if k == "quest" and c.entered_turn >= self.turn and not (not c.d.handwritten and self.flag(u, "quest_fresh")):
                flag(self, "quest with a wet character", (self.turn, self.name(u)))
            if k == "quest" and self.has_reckless(u):
                flag(self, "Reckless character quested", (self.turn, self.name(u)))
        chk = None
        if k == "challenge":
            chk = (act[1], act[2], self.c(act[2]).damage, self.name(act[1]), self.name(act[2]))
        if k == "challenge":
            a, t = act[1], act[2]; tc = self.c(t)
            if tc.d.type == "character":
                if not tc.exerted and not self.can_challenge_ready(a):
                    flag(self, "challenged a ready character", (self.turn, self.name(a), self.name(t)))
                if self.has_evasive(t) and not (self.has_evasive(a) or self.has_alert(a)):
                    flag(self, "non-Evasive challenged Evasive", (self.turn, self.name(a), self.name(t)))
                o = 1 - p
                guards = [x for x in self.chars(o) if self.has_bodyguard(x) and self.c(x).exerted and x != t]
                if guards and not self.has_bodyguard(t) and (not self.has_evasive(guards[0]) or self.has_evasive(a)):
                    flag(self, "Bodyguard ignored", (self.turn, self.name(a), self.name(t)))
    pre = [pl.lore for pl in self.players]
    who = type(self.policies[self.active]).__name__
    r = _do(self, act)
    if getattr(self, "_audit", False):
        if chk:
            a, t, d0, na, nt = chk
            a_gone = self.c(a).zone != "play"
            t_left = self.c(t).zone == "play"
            if a_gone and t_left:
                dealt = self.c(t).damage - d0
                flag(self, f"AI {who}: attacker banished, defender survives" + (" with no damage" if dealt <= 0 else ""),
                     (self.turn, na, nt, dealt))
        for q in (0, 1):
            for u in self.players[q].play:
                c = self.c(u)
                if c.d.type == "character" and c.damage >= self.willpower(u) and self.willpower(u) > 0:
                    flag(self, "character survives with damage >= willpower", (self.turn, act[0], self.name(u), c.damage, self.willpower(u)))
            if self.players[q].lore >= 20 and not self.ended:
                flag(self, "20+ lore but game not over", (self.turn, act[0], q))
        zones = collections.Counter()
        for q in (0, 1):
            pl = self.players[q]
            for z in ("hand", "deck", "play", "inkwell", "discard"):
                for u in getattr(pl, z):
                    zones[u] += 1
                    if self.c(u).zone != z and z != "play":
                        flag(self, f"zone mismatch: in {z} list but zone={self.c(u).zone}", (self.turn, act[0], self.name(u)))
        dup = [u for u, n in zones.items() if n > 1]
        if dup:
            flag(self, "card in two zones at once", (self.turn, act[0], [self.name(u) for u in dup]))
    return r


Game.do = do
_clone = Game.clone


def clone(self):
    h = _clone(self)
    h._audit = False   # only audit the real game, not the AIs' search copies
    return h


Game.clone = clone
A = None


def one(i):
    rng = random.Random(i)
    names = sorted(DECKS)
    da, db = rng.choice(names), rng.choice(names)
    mk = {"greedy": lambda s: GreedyPolicy(s), "optimus": lambda s: LookaheadPolicy(s), "megatron": lambda s: MCTSPolicy(s),
          "mvo": None}[A.ai] if A.ai != "mvo" else None
    pols = [mk(i * 2), mk(i * 2 + 1)] if mk else [MCTSPolicy(i * 2), LookaheadPolicy(i * 2 + 1)]
    g = Game([DECKS[da], DECKS[db]], pols, seed=i, log=True)
    g._audit = True
    ISSUES.clear(); EX.clear()
    err = None
    try:
        g.play_game()
    except Exception as e:
        err = repr(e)[:200] + " | " + traceback.format_exc().splitlines()[-3][:150]
    return dict(ISSUES), EX, err, (da, db), g.turn


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=400)
    ap.add_argument("--ai", default="greedy")
    A = ap.parse_args()
    tot = collections.Counter(); ex = {}; errs = []
    with mp.Pool(initializer=_init, initargs=(A,)) as pool:
        for iss, e, err, decks, t in pool.imap_unordered(one, range(A.games)):
            tot.update(iss)
            for k, v in e.items():
                ex.setdefault(k, []).extend([(decks,) + tuple(x) if isinstance(x, tuple) else x for x in v][:2])
            if err:
                errs.append((decks, err))
    print(f"{A.games} games ({A.ai})")
    for k, n in tot.most_common():
        print(f"  {n:5d}  {k}")
        for x in ex[k][:4]:
            print("          ", x)
    print(f"  crashes: {len(errs)}")
    for x in errs[:8]:
        print("    ", x)
