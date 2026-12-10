"""Replay logged games with rules invariant checks (Comprehensive Rules v2.0.0) on every action.

python tools/rules_audit.py results/no-search-as-vs-ra/kl-as-logged.jsonl --logs results/no-search-as-vs-ra/kl-as-logs
python tools/rules_audit.py results/kriston-vs-matt/k-pr.jsonl --logs results/kriston-vs-matt/k-pr-logs --limit 50

Each game is replayed with the same decks, bots, seed and first player as batch.py. Only the real game is checked
(lookahead clones have logging off). The checks re-derive legality from the game state rather than trusting
legal_actions(), then compare what the action did (ink paid, lore gained, damage dealt, zones) with what the
rules say it should do. Findings are printed per kind with a few examples (seed, turn, detail).
--logs also checks that the replay reproduces the saved log line for line.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from batch import ALL_DECKS, policy                     # noqa: E402
from lorcana import engine as E                         # noqa: E402
from lorcana.engine import Game                         # noqa: E402

FIND = None   # list of (kind, detail) for the game being replayed


def flag(g, kind, detail):
    FIND.append((kind, f"T{g.turn} P{g.active}: {detail}"))


def snap_ink(g, p):
    return len(g.ready_ink(p)), g.players[p].ink_drops


def zone_check(g, where):
    for p, pl in enumerate(g.players):
        seen = Counter()
        for z in ("deck", "hand", "play", "inkwell", "discard"):
            for u in getattr(pl, z):
                seen[u] += 1
                c = g.cards[u]
                if c.zone != z:
                    flag(g, "zone_mismatch", f"{where}: {g.name(u)} listed in {z} but zone={c.zone}")
                if c.owner != p:
                    flag(g, "wrong_owner_zone", f"{where}: {g.name(u)} owned by P{c.owner} in P{p}'s {z}")
        for u in pl.play:
            for x in g.cards[u].under:
                seen[x] += 1
        for u, n in seen.items():
            if n > 1:
                flag(g, "card_twice", f"{where}: {g.name(u)} in {n} places")
        if len(seen) != 60:
            flag(g, "card_count", f"{where}: P{p} has {len(seen)} cards tracked (expected 60)")
        if pl.ink_drops < 0:
            flag(g, "negative_drops", f"{where}: P{p} ink drops {pl.ink_drops}")
        for u in pl.play:
            c = g.cards[u]
            if c.damage < 0:
                flag(g, "negative_damage", f"{where}: {g.name(u)} damage {c.damage}")
            if c.d.type in ("character", "location") and c.damage >= g.willpower(u) and not g.ended:
                flag(g, "lethal_damage_in_play", f"{where}: {g.name(u)} {c.damage} dmg >= {g.willpower(u)} W")
            if c.d.type == "character" and c.at != -1 and c.at not in pl.play:
                flag(g, "at_missing_location", f"{where}: {g.name(u)} at a location not in play")


def g_ink_left(g, p):
    return g.ink_available(p)


def install():
    if getattr(Game, "_audit_installed", False):
        return
    Game._audit_installed = True
    orig_do, orig_begin, orig_end, orig_legal = Game.do, Game.begin_turn, Game.end_turn, Game.legal_actions

    def legal_actions(self):
        acts = orig_legal(self)
        if self.logging:
            self._audit_legal = acts
        return acts

    def begin_turn(self):
        if not self.logging:
            return orig_begin(self)
        if MAX_TURN[0] and self.turn >= MAX_TURN[0]:
            self.ended = True
            raise E.GameOver()
        p = 1 - self.active if self.turn else self.active
        p = self.active
        pl = self.players[p]
        hand0, deck0 = len(pl.hand), len(pl.deck)
        first_turn = (p == self.first and pl.turns_taken == 0)
        try:
            orig_begin(self)
        finally:
            pass
        # ready step (CR 3.2.1): everything of the active player readies unless an effect says otherwise
        for u in pl.inkwell:
            if self.cards[u].exerted:
                flag(self, "ink_not_readied", f"{self.name(u)} still exerted in inkwell at start of turn")
        for u in pl.play:
            c = self.cards[u]
            if c.exerted and self.can_ready(u) and c.d.type == "character":
                # an exert at start of turn (an effect) is allowed; record for review
                flag(self, "char_not_readied", f"{self.name(u)} exerted after ready step (can_ready True)")
        drew = len(pl.hand) - hand0
        exp = 0 if first_turn else 1
        if deck0 == 0:
            exp = 0
        if drew != exp and deck0 - len(pl.deck) != exp:
            flag(self, "draw_step", f"hand {hand0}->{len(pl.hand)}, deck {deck0}->{len(pl.deck)} (expected draw {exp})")
        zone_check(self, "begin_turn")

    def end_turn(self):
        if not self.logging:
            return orig_end(self)
        p = self.active
        pl = self.players[p]
        if not pl.inked and pl.turns_taken <= 6:
            inkable = [u for u in pl.hand if self.cards[u].d.inkable]
            key = "no_ink_with_inkable_hand" if inkable else "no_ink_no_inkable"
            AUX[key].append((self.policies[p]._audit_name, pl.turns_taken))
            if inkable:
                AUX["skip_detail"].append((self.policies[p]._audit_name, pl.turns_taken, len(pl.inkwell),
                                           g_ink_left(self, p), sorted(self.cards[u].d.full_name.split(" - ")[0] for u in pl.hand)))
        return orig_end(self)

    def do(self, act):
        if not self.logging:
            return orig_do(self, act)
        g = self
        p = g.active
        o = 1 - p
        pl = g.players[p]
        kind = act[0]
        legal = getattr(g, "_audit_legal", None)
        if legal is not None and act not in legal:
            flag(g, "not_in_legal_actions", f"{act}")
        ink0 = snap_ink(g, p)
        lore0 = [g.players[0].lore, g.players[1].lore]
        pre = {}
        if kind == "ink":
            u = act[1]
            if pl.inked:
                flag(g, "ink_twice", g.name(u))
            if not g.cards[u].d.inkable:
                flag(g, "ink_uninkable", g.name(u))
            if g.cards[u].zone != "hand":
                flag(g, "ink_not_from_hand", f"{g.name(u)} from {g.cards[u].zone}")
        elif kind == "quest":
            u = act[1]
            c = g.cards[u]
            if c.exerted:
                flag(g, "quest_exerted", g.name(u))
            if not g.is_dry(u):
                flag(g, "quest_drying", g.name(u))
            if g.has_reckless(u):
                flag(g, "quest_reckless", g.name(u))
            if c.owner != p or c.zone != "play":
                flag(g, "quest_not_mine", g.name(u))
            pre["lv"] = g.lore_value(u)
        elif kind == "challenge":
            a, t = act[1], act[2]
            ca, ct = g.cards[a], g.cards[t]
            if ca.exerted:
                flag(g, "challenge_exerted_attacker", g.name(a))
            if not g.is_dry(a) and not g.has_rush(a):
                flag(g, "challenge_drying", g.name(a))
            if ct.owner == p:
                flag(g, "challenge_own", g.name(t))
            if ct.d.type == "character":
                if not ct.exerted and not g.can_challenge_ready(a):
                    flag(g, "challenge_ready_target", f"{g.name(a)} -> {g.name(t)}")
                if g.has_evasive(t) and not (g.has_evasive(a) or g.has_alert(a)):
                    flag(g, "challenge_evasive", f"{g.name(a)} -> {g.name(t)}")
                guards = [x for x in g.chars(o) if g.has_bodyguard(x) and g.cards[x].exerted
                          and (not g.has_evasive(x) or g.has_evasive(a) or g.has_alert(a))
                          and g.can_be_challenged(x, a)]
                if guards and not g.has_bodyguard(t):
                    flag(g, "challenge_ignores_bodyguard", f"{g.name(a)} -> {g.name(t)} (guard {g.name(guards[0])})")
            pre["sa"] = E._A.challenge_damage(g, a, challenging=True)
            pre["sd"] = 0 if ct.d.type == "location" else E._A.challenge_damage(g, t)
            pre["ra"], pre["rt"] = g.resist(a), g.resist(t)
            pre["da"], pre["dt"] = ca.damage, ct.damage
            pre["names"] = (g.name(a), g.name(t))
            pre["printed"] = (ca.d.strength + ca.d.challenger, ct.d.strength, ct.d.resist, ca.d.resist)
            pre["n_log"] = len(g.log_lines)
        elif kind == "sing":
            u, singers = act[1], act[2]
            d = g.cards[u].d
            for s in singers:
                if g.cards[s].exerted:
                    flag(g, "sing_exerted", f"{g.name(s)} sings {d.full_name}")
                if not g.is_dry(s):
                    flag(g, "sing_drying", f"{g.name(s)} sings {d.full_name}")
            tot = sum(E._A.singer_value(g, s) for s in singers)
            if len(singers) == 1 and tot < d.cost:
                flag(g, "sing_too_cheap", f"{g.name(singers[0])} ({tot}) sings {d.full_name} ({d.cost})")
            if len(singers) > 1 and (d.sing_together is None or tot < d.sing_together):
                flag(g, "sing_together_bad", f"{[g.name(s) for s in singers]} sing {d.full_name}")
        elif kind == "shift":
            u, t = act[1], act[2]
            d, td = g.cards[u].d, g.cards[t].d
            names = d.shift_names or tuple(d.name.split(" & "))
            if not (d.shift_any or d.shift_class or td.name in names or any(n in td.name.split(" & ") for n in names)):
                flag(g, "shift_wrong_name", f"{d.full_name} onto {td.full_name}")
            pre["base"] = (g.cards[t].exerted, g.cards[t].damage, g.cards[t].entered_turn)
        elif kind == "play":
            u = act[1]
            pre["zone"] = g.cards[u].zone
            pre["d"] = g.cards[u].d
        n_log = len(g.log_lines)
        orig_do(self, act)
        new = g.log_lines[n_log:]
        ink1 = snap_ink(g, p)
        spent = (ink0[0] - ink1[0]) + (ink0[1] - ink1[1])
        if kind in ("play", "shift"):
            # cost from the log line "plays X for N" / "shifts X onto Y for N"
            line = next((l for l in new if (" plays " in l or " shifts " in l) and l.rsplit(" for ", 1)[-1].isdigit()), None)
            if line is not None:
                logged = int(line.rsplit(" for ", 1)[-1])
                # effects of the card itself can add ink/drops back (e.g. gain drops on play); only flag overpay/underpay
                if spent != logged and not any("ink drop" in l or "inkwell" in l for l in new):
                    flag(g, "ink_paid_mismatch", f"{line.split(': ', 1)[1]} but spent {spent} (ready ink {ink0}->{ink1})")
            if kind == "play" and pre["d"].type == "character" and g.cards[u].zone == "play":
                d = pre["d"]
                logged_cost = int(line.rsplit(" for ", 1)[-1]) if line else None
                if logged_cost is not None and logged_cost > d.cost:
                    flag(g, "cost_above_printed", f"{d.full_name} printed {d.cost} paid {logged_cost}")
        if kind == "shift" and g.cards[act[1]].zone == "play":
            c = g.cards[act[1]]
            ex, dm, et = pre["base"]
            if c.entered_turn != et:
                flag(g, "shift_drying_changed", f"{c.d.full_name} entered {c.entered_turn} vs base {et}")
            if c.damage < dm and not any("heal" in l or "remove" in l for l in new):
                flag(g, "shift_damage_lost", f"{c.d.full_name} {dm}->{c.damage}")
        if kind == "quest":
            gained = g.players[p].lore - lore0[p]
            if gained < pre["lv"] and not g.ended:
                flag(g, "quest_lore_short", f"{g.name(act[1])} lore {pre['lv']} but gained {gained}")
        if kind == "challenge":
            line = next((l for l in new if " challenges " in l and ": deals " in l), None)
            a, t = act[1], act[2]
            if line is not None:
                rest = line.rsplit(": deals ", 1)[1]
                dealt, took = int(rest.split(",")[0]), int(rest.split("takes ")[1])
                exp_dealt = max(0, pre["sa"] - pre["rt"])
                exp_took = max(0, pre["sd"] - pre["ra"])
                if dealt != exp_dealt or took != exp_took:
                    flag(g, "challenge_damage_differs", f"{pre['names'][0]} -> {pre['names'][1]}: "
                         f"expected deals {exp_dealt} takes {exp_took} (pre-challenge S {pre['sa']}/{pre['sd']},"
                         f" resist {pre['rt']}/{pre['ra']}), logged deals {dealt} takes {took}")
                AUX["challenges"].append((pre["names"], dealt, took, pre["printed"]))
        zone_check(g, f"after {kind}")

    Game.do, Game.begin_turn, Game.end_turn, Game.legal_actions = do, begin_turn, end_turn, legal_actions


AUX = defaultdict(list)
MAX_TURN = [0]


def run(args):
    rec, logdir, mt = args
    MAX_TURN[0] = mt
    global FIND
    FIND = []
    AUX.clear()
    g = Game([ALL_DECKS[rec["deck_a"]], ALL_DECKS[rec["deck_b"]]],
             [policy(rec["ai_a"], rec.get("kw_a", {}), rec["seed"] * 31 + 1),
              policy(rec["ai_b"], rec.get("kw_b", {}), rec["seed"] * 31 + 2)],
             seed=rec["seed"], first=rec["first"], log=True)
    g.policies[0]._audit_name, g.policies[1]._audit_name = rec["ai_a"], rec["ai_b"]
    w = g.play_game()
    if mt:
        if logdir and os.path.exists(os.path.join(logdir, f"{rec['seed']}.txt")):
            saved = open(os.path.join(logdir, f"{rec['seed']}.txt")).read().splitlines()[:len(g.log_lines)]
            if saved != g.log_lines:
                i = next((k for k, (x, y) in enumerate(zip(saved, g.log_lines)) if x != y), 0)
                FIND.append(("log_differs", f"line {i}: saved {saved[i:i+1]} vs replay {g.log_lines[i:i+1]}"))
        return rec["seed"], FIND, dict(AUX)
    if w != rec["winner"] or g.turn != rec["turns"]:
        FIND.append(("replay_differs", f"winner {w} vs {rec['winner']}, turns {g.turn} vs {rec['turns']}"))
    if logdir:
        path = os.path.join(logdir, f"{rec['seed']}.txt")
        if os.path.exists(path):
            saved = open(path).read().splitlines()
            if saved != g.log_lines:
                i = next((k for k, (x, y) in enumerate(zip(saved, g.log_lines)) if x != y), min(len(saved), len(g.log_lines)))
                FIND.append(("log_differs", f"line {i}: saved {saved[i:i+1]} vs replay {g.log_lines[i:i+1]}"))
    return rec["seed"], FIND, dict(AUX)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jsonl")
    ap.add_argument("--logs", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--examples", type=int, default=4)
    ap.add_argument("--max-turn", type=int, default=0, help="stop each game after this game turn (rules checks up to it)")
    ap.add_argument("--dump", default=None, help="write all findings as JSON lines here")
    a = ap.parse_args()
    recs = [json.loads(l) for l in open(a.jsonl)]
    if a.limit:
        recs = recs[:a.limit]
    install()
    by = defaultdict(list)
    aux = defaultdict(list)
    with mp.Pool(a.procs, initializer=install) as pool:
        for seed, finds, ax in pool.imap_unordered(run, [(r, a.logs, a.max_turn) for r in recs], chunksize=2):
            for k, d in finds:
                by[k].append((seed, d))
            for k, v in ax.items():
                aux[k] += v
    print(f"{len(recs)} games from {a.jsonl}")
    for k, v in sorted(by.items(), key=lambda x: -len(x[1])):
        games = len({s for s, _ in v})
        print(f"\n== {k}: {len(v)} times in {games} games")
        for s, d in v[:a.examples]:
            print(f"   seed {s} {d}")
    ink = Counter((n, k) for k in ("no_ink_with_inkable_hand", "no_ink_no_inkable") for n, t in aux.get(k, []))
    if ink:
        print("\nturns 1-6 without inking, by bot:", dict(ink))
    sk = aux.get("skip_detail", [])
    if sk:
        print("\nskipped ink with an inkable card in hand (bot: count by inkwell size):")
        for bot in sorted({x[0] for x in sk}):
            print("  ", bot, dict(sorted(Counter(x[2] for x in sk if x[0] == bot).items())))
        for x in sk[:a.examples * 3]:
            print("    ", x)
    if a.dump:
        with open(a.dump, "w") as f:
            for k, v in by.items():
                for s, d in v:
                    f.write(json.dumps({"kind": k, "seed": s, "detail": d}) + "\n")


if __name__ == "__main__":
    main()
