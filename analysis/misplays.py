"""Count clear misplays across many lookahead-vs-lookahead games (all deck pairings).
python analysis/misplays.py --games 120 [--kw '{"feat":"all"}'] [--examples 3]"""
import argparse, itertools, json, multiprocessing as mp, sys
from collections import Counter, defaultdict
sys.path.insert(0, ".")
from lorcana.ai import LookaheadPolicy, GreedyPolicy
from lorcana.decks import DECKS
from lorcana.engine import Game, WIN_LORE

NAMES = list(DECKS)
PAIRS = list(itertools.combinations(NAMES, 2)) + [(n, n) for n in NAMES]
A = None


class Audit(Game):
    def begin_turn(self):
        super().begin_turn()
        self._acts = []
        self._ink_ctx = None
        self._paid_songs = []

    def do(self, act):
        p = self.active
        if act[0] == "ink":
            pl = self.players[p]
            ink_after = len(pl.inkwell) + 1 + pl.ink_drops
            D = lambda u: self.cr(u).d
            u = act[1]
            # inked a card castable this turn while every other castable card is absent and an inkable card
            # we can't cast for 3+ turns stays in hand
            castable = [h for h in pl.hand if D(h).cost <= ink_after and h != u and D(h).type == "character"]
            far = [h for h in pl.hand if h != u and D(h).inkable and D(h).cost > ink_after + 2 and not D(h).song]
            if D(u).type == "character" and D(u).cost <= ink_after and not castable and far:
                self.flag("inked_only_play", f"inked {D(u).full_name} (castable) keeping {[D(h).full_name for h in far]}")
        if act[0] == "challenge":
            a, t = act[1], act[2]
            from lorcana.abilities import challenge_damage
            sa = max(0, challenge_damage(self, a, challenging=True) - self.resist(t))
            sd = max(0, challenge_damage(self, t) - self.resist(a))
            dies = sd >= self.willpower(a) - self.cr(a).damage
            kills = sa >= self.willpower(t) - self.cr(t).damage
            if dies and not kills:
                self.flag("suicide_challenge", f"{self.name(a)} into {self.name(t)}")
            elif not kills and self.cr(a).d.cost >= self.cr(t).d.cost and sa == 0:
                self.flag("zero_damage_challenge", f"{self.name(a)} into {self.name(t)}")
        if act[0] == "play" and self.cr(act[1]).d.song:
            from lorcana.abilities import singer_value
            d = self.cr(act[1]).d
            self._paid_songs.append((d.full_name, [u for u in self.chars(self.active) if not self.cr(u).exerted
                                     and self.is_dry(u) and singer_value(self, u) >= d.cost]))
        self._acts.append(act[0])
        super().do(act)

    def flag(self, kind, msg):
        self.flags[self.active][kind] += 1
        if len(self.examples[kind]) < A.examples:
            self.examples[kind].append(f"g{self.gid} T{self.turn} P{self.active}: {msg}")

    def end_turn(self):
        p = self.active
        pl = self.players[p]
        ready = [u for u in self.chars(p) if not self.cr(u).exerted and self.is_dry(u) and not self.has_reckless(u)]
        pot = sum(self.lore_value(u) for u in ready)
        if pl.lore + pot >= WIN_LORE:
            self.flag("missed_lethal", f"lore {pl.lore} + {pot} available from {[self.name(u) for u in ready]}")
        left = self.ink_available(p)
        aff = [u for u in pl.hand if self.cr(u).d.type == "character" and self.cr(u).d.cost <= left
               and self.cr(u).def_id != "14-15"]
        if aff:
            self.flag("unspent_ink_char", f"{left} ink left, held {[self.name(u) for u in aff]}")
        for song, singers in self._paid_songs:
            idle = [u for u in singers if u in ready]
            if idle:
                self.flag("paid_for_song_singer_idle", f"paid for {song}; {self.name(idle[0])} could sing and stayed idle")
        if ready:
            self.flag("idle_ready_chars", f"{[self.name(u) for u in ready]} lore {pl.lore}-{self.players[1-p].lore}")
        o = 1 - p
        # opponent can win next turn by questing everything they have (ignores new plays)
        opot = sum(self.lore_value(u) for u in self.chars(o))
        if self.players[o].lore + opot >= WIN_LORE and self.players[o].lore < WIN_LORE:
            self.flag("opp_has_lethal_after_our_turn", f"opp {self.players[o].lore}+{opot}")
        super().end_turn()


def one(i):
    block, k = divmod(i, 2)
    da, db = PAIRS[block % len(PAIRS)]
    kw = json.loads(A.kw)
    AI = LookaheadPolicy if A.ai == "lookahead" else GreedyPolicy
    g = Audit([DECKS[da], DECKS[db]], [AI(i * 3 + 1, **kw), AI(i * 3 + 2, **kw)], seed=A.seed + block, first=k)
    g.gid = i
    g.flags = [Counter(), Counter()]
    g.examples = defaultdict(list)
    w = g.play_game()
    return {"decks": [da, db], "winner": w, "flags": [dict(f) for f in g.flags], "ex": dict(g.examples), "turns": g.turn}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=60)
    ap.add_argument("--seed", type=int, default=99000)
    ap.add_argument("--kw", default="{}")
    ap.add_argument("--ai", default="lookahead")
    ap.add_argument("--examples", type=int, default=2)
    A = ap.parse_args()
    with mp.Pool() as p:
        res = p.map(one, range(A.games), chunksize=1)
    tot = Counter(); by_deck = defaultdict(Counter); ex = defaultdict(list)
    turns = sum(r["turns"] for r in res)
    for r in res:
        for s in (0, 1):
            for k, v in r["flags"][s].items():
                tot[k] += v; by_deck[r["decks"][s]][k] += v
        for k, v in r["ex"].items():
            ex[k] += v
    print(f"{A.games} games, {turns} turns")
    for k, v in tot.most_common():
        print(f"  {k:32s} {v:5d}  ({100*v/turns:.1f}% of turns)  " +
              ", ".join(f"{d[:9]}:{by_deck[d][k]}" for d in NAMES))
        for e in ex[k][:6]:
            print("      ", e)
