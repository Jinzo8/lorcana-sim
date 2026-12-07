"""Sim-and-improve loop, step 1: play N self-play games of one AI config across every deck pairing, with a
misplay audit, per-game results and end-of-turn positions (for refitting the learned evaluation).

python tools/loop_sim.py '{"kw": {}, "w": {"learned": 1}}' --games 50 --out results/loop/r01
Writes <out>-sim.json (metrics + examples), <out>-positions.jsonl (train_eval.py fit format), <out>-logs.txt.
The config is the same JSON h2h_all.py takes (or "optimus").
"""
import argparse, itertools, json, multiprocessing as mp, os, sys, time, traceback
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from h2h_all import config, make
from lorcana.abilities import challenge_damage
from lorcana.ai import evaluate
from lorcana.decks import DECKS
from lorcana.engine import WIN_LORE, Game, GameOver
from lorcana.learned import features

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]
A = None


class Audit(Game):
    """Flags clear misplays as they happen (same checks as analysis/misplays.py, plus ink and lethal checks)."""

    def begin_turn(self):
        super().begin_turn()
        self._paid_songs = []
        self._acts = []
        p, o = self.active, 1 - self.active
        self._opp_lethal = self.players[o].lore + sum(self.lore_value(u) for u in self.chars(o)) >= WIN_LORE
        self._kill_opts = 0
        self._preventable = False
        if self._opp_lethal:
            kills = defaultdict(set)
            # challenges that would banish a lore-carrying opposing character (a way to cut their lethal)
            for a in self.legal_actions():
                if a[0] == "challenge" and self.lore_value(a[2]) > 0:
                    sa = max(0, challenge_damage(self, a[1], challenging=True) - self.resist(a[2]))
                    if sa >= self.willpower(a[2]) - self.cr(a[2]).damage:
                        self._kill_opts += 1
                        kills[a[1]].add(a[2])
            # best lore we could remove with one killing challenge per attacker (ignores counter-damage, bodyguard)
            att = list(kills)
            def best(i, used):
                if i == len(att):
                    return 0
                r = best(i + 1, used)
                for t in kills[att[i]] - used:
                    r = max(r, self.lore_value(t) + best(i + 1, used | {t}))
                return r
            opot = sum(self.lore_value(u) for u in self.chars(o))
            self._preventable = bool(att) and self.players[o].lore + opot - best(0, frozenset()) < WIN_LORE

    def do(self, act):
        p = self.active
        if act[0] == "challenge":
            a, t = act[1], act[2]
            sa = max(0, challenge_damage(self, a, challenging=True) - self.resist(t))
            sd = max(0, challenge_damage(self, t) - self.resist(a))
            dies = sd >= self.willpower(a) - self.cr(a).damage
            kills = sa >= self.willpower(t) - self.cr(t).damage
            if dies and not kills:
                self.mark("suicide_challenge", f"{self.name(a)} into {self.name(t)}")
            elif not kills and sa == 0:
                self.mark("zero_damage_challenge", f"{self.name(a)} into {self.name(t)}")
            elif dies and kills and self.cr(a).d.cost > self.cr(t).d.cost + 1:
                self.mark("bad_trade", f"{self.name(a)} ({self.cr(a).d.cost}) for {self.name(t)} ({self.cr(t).d.cost})")
        if act[0] == "play" and self.cr(act[1]).d.song:
            from lorcana.abilities import singer_value
            d = self.cr(act[1]).d
            self._paid_songs.append((d.full_name, [u for u in self.chars(p) if not self.cr(u).exerted
                                     and self.is_dry(u) and singer_value(self, u) >= d.cost]))
        self._acts.append(act[0])
        super().do(act)

    def mark(self, kind, msg):
        self.mflags[self.active][kind] += 1
        if len(self.examples[kind]) < A.examples:
            self.examples[kind].append(f"g{self.gid} T{self.turn} P{self.active}: {msg}")

    def end_turn(self):
        p = self.active
        pl = self.players[p]
        o = 1 - p
        ready = [u for u in self.chars(p) if not self.cr(u).exerted and self.is_dry(u) and not self.has_reckless(u)]
        pot = sum(self.lore_value(u) for u in ready)
        if pl.lore + pot >= WIN_LORE:
            self.mark("missed_lethal", f"lore {pl.lore} + {pot} available from {[self.name(u) for u in ready]}")
        left = self.ink_available(p)
        aff = [u for u in pl.hand if self.cr(u).d.type == "character" and self.char_cost(p, u, self.cr(u).d.cost) <= left
               and self.cr(u).def_id != "14-15"]
        if aff:
            self.mark("unspent_ink_char", f"{left} ink left, held {[self.name(u) for u in aff]}")
        if not pl.inked and self.turn <= 14 and any(self.cr(u).d.inkable for u in pl.hand):
            self.mark("no_ink_early", f"hand {len(pl.hand)}, ink {len(pl.inkwell)}")
        for song, singers in self._paid_songs:
            idle = [u for u in singers if u in ready]
            if idle:
                self.mark("paid_for_song_singer_idle", f"paid for {song}; {self.name(idle[0])} could sing")
        if ready:
            self.mark("idle_ready_chars", f"{[self.name(u) for u in ready]} lore {pl.lore}-{self.players[o].lore}")
        opot = sum(self.lore_value(u) for u in self.chars(o))
        if self.players[o].lore + opot >= WIN_LORE > self.players[o].lore:
            self.mark("opp_has_lethal_after_our_turn", f"opp {self.players[o].lore}+{opot}")
            if self._opp_lethal and self._preventable:
                self.mark("lethal_preventable_by_challenges", f"opp {self.players[o].lore}+{opot}, had {self._kill_opts} killing challenges, "
                          f"acts {self._acts}, our lore {pl.lore}")
        self.turns_by[p] += 1
        self.unspent[p] += left
        super().end_turn()


def one(i):
    cfg = config(A.cfg)
    da, db = PAIRS[i % len(PAIRS)]
    first = (i // len(PAIRS)) % 2
    pols = [make(cfg, (A.seed + i) * 13 + 1), make(cfg, (A.seed + i) * 13 + 2)]
    g = Audit([DECKS[da], DECKS[db]], pols, seed=A.seed + i, first=first, log=A.logs)
    g.gid = i
    g.mflags = [Counter(), Counter()]
    g.examples = defaultdict(list)
    g.turns_by = [0, 0]
    g.unspent = [0, 0]
    rows, err = [], None
    try:
        g.setup()
        while not g.ended:
            g.take_turn()
            if not g.ended:
                for p in (0, 1):
                    rows.append([p, features(g, p), evaluate(g, p), g.turn])
    except GameOver:
        pass
    except Exception:
        err = traceback.format_exc()
    pos = [] if g.winner is None else [
        {"f": f, "y": int(g.winner == p), "old": old, "t": t, "decks": [da, db][p:] + [da, db][:p], "game": A.seed + i}
        for p, f, old, t in rows]
    return {"i": i, "decks": [da, db], "first": first, "winner": g.winner, "turns": g.turn,
            "lore": [g.players[0].lore, g.players[1].lore], "flags": [dict(f) for f in g.mflags],
            "ex": dict(g.examples), "turns_by": g.turns_by, "unspent": g.unspent, "error": err,
            "log": g.log_lines if A.logs else []}, pos


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("cfg")
    ap.add_argument("--games", type=int, default=50)
    ap.add_argument("--seed", type=int, default=880000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--examples", type=int, default=4)
    ap.add_argument("--logs", action="store_true", help="also save every game log")
    A = ap.parse_args()
    t0 = time.time()
    with mp.Pool() as pool:
        res = pool.map(one, range(A.games), chunksize=1)
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    games = [r for r, _ in res]
    with open(A.out + "-positions.jsonl", "w") as f:
        for _, pos in res:
            for row in pos:
                f.write(json.dumps(row) + "\n")
    if A.logs:
        with open(A.out + "-logs.txt", "w") as f:
            for r in games:
                f.write(f"===== game {r['i']}: {r['decks'][0]} (P0) vs {r['decks'][1]} (P1), P{r['first']} first, "
                        f"winner P{r['winner']} lore {r['lore']} =====\n" + "\n".join(r["log"]) + "\n" + (r["error"] or "") + "\n")
    turns = sum(sum(r["turns_by"]) for r in games)
    tot, ex = Counter(), defaultdict(list)
    for r in games:
        for s in (0, 1):
            tot.update(r["flags"][s])
        for k, v in r["ex"].items():
            ex[k] += v
    m = {"games": len(games), "seconds": round(time.time() - t0), "errors": sum(1 for r in games if r["error"]),
         "draws": sum(1 for r in games if r["winner"] is None), "player_turns": turns,
         "avg_game_turns": round(sum(r["turns"] for r in games) / len(games), 2),
         "first_player_win": round(sum(r["winner"] == r["first"] for r in games) / len(games), 3),
         "avg_unspent_ink": round(sum(sum(r["unspent"]) for r in games) / max(1, turns), 3),
         "flags_per_100_turns": {k: round(100 * v / turns, 2) for k, v in tot.most_common()},
         "flags": dict(tot)}
    deck_w = defaultdict(lambda: [0, 0])
    for r in games:
        if r["decks"][0] != r["decks"][1] and r["winner"] is not None:
            for s in (0, 1):
                deck_w[r["decks"][s]][0] += r["winner"] == s
                deck_w[r["decks"][s]][1] += 1
    m["deck_win_rate"] = {d: f"{w}/{n}" for d, (w, n) in sorted(deck_w.items())}
    m["examples"] = {k: v[:A.examples * 2] for k, v in ex.items()}
    json.dump(m, open(A.out + "-sim.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in m.items() if k != "examples"}, indent=1))
    for k, v in m["examples"].items():
        print(f"  {k}:")
        for e in v[:4]:
            print("     ", e)
    if m["errors"]:
        print(next(r["error"] for r in games if r["error"]))


if __name__ == "__main__":
    main()
