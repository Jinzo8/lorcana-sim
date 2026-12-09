"""What happens to each card the AI draws: inked, played (cast / sung / shifted), or still in hand when the game ends.

Self-play over deck pairings with one AI config, then a table per card type (character / action / song / item /
location) and per card: share of copies that went to the inkwell vs got played. Used to check how the AI treats
action cards, songs and combo pieces (Hayden 2026-12-09: "the AI doesn't value actions and songs appropriately",
"the AI inks combo pieces too often").

python tools/card_fate.py optimus --games 48 --decks circle-of-life-worlds,emerald-ruby-worlds,emerald-amethyst-red
python tools/card_fate.py NEW --games 48 --seed 9000 --out results/x.json     # same seeds = same shuffles for a before/after
"""
import argparse
import itertools
import json
import multiprocessing as mp
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from h2h_all import config, make  # noqa: E402
from lorcana.cards import CARDS  # noqa: E402
from lorcana.decks import DECKS  # noqa: E402
from lorcana.engine import Game  # noqa: E402

A = None


def kind(cid):
    d = CARDS[cid]
    return "song" if d.song else d.type


class Tracked(Game):
    """Counts every card played from hand (play / sing / shift) per player."""

    def do(self, act):
        self._playing = None
        if act[0] in ("play", "sing", "shift") and self.cards[act[1]].zone == "hand":
            self.played[self.active][self.cards[act[1]].def_id] += 1
            self._playing = act[1]
            if act[0] == "sing":
                self.sung[self.active] += 1
        try:
            return super().do(act)
        finally:
            self._playing = None

    def move(self, u, zone, *a, **k):
        """Cards discarded from hand by an effect (Tod, Strike a Good Match, ...), not the card being played."""
        c = self.cards[u]
        if zone == "discard" and c.zone == "hand" and u != getattr(self, "_playing", None) and hasattr(self, "disc"):
            self.disc[c.owner][c.def_id] += 1
        return super().move(u, zone, *a, **k)

    def end_turn(self):
        """Cards held at the end of the turn although they could have been cast (play or sing) right now."""
        p = self.active
        if not self.ended:
            castable = {self.cards[a[1]].def_id for a in self.legal_actions() if a[0] in ("play", "sing", "shift")}
            for u in self.players[p].hand:
                cid = self.cards[u].def_id
                if cid in castable:
                    self.held[p][cid] += 1
        return super().end_turn()


def one(i):
    names = A.decks.split(",") if A.decks else list(DECKS)
    pairs = list(itertools.combinations(names, 2)) + [(n, n) for n in names]
    da, db = pairs[(i // 2) % len(pairs)]
    cfg = config(A.ai)
    pols = [make(cfg, A.seed * 7 + i * 2), make(cfg, A.seed * 7 + i * 2 + 1)]
    g = Tracked([DECKS[da], DECKS[db]], pols, seed=A.seed + i, first=i % 2)
    g.played = [Counter(), Counter()]
    g.sung = [0, 0]
    g.held = [Counter(), Counter()]
    g.disc = [Counter(), Counter()]
    g.play_game()
    out = []
    for p, deck in ((0, da), (1, db)):
        pl = g.players[p]
        inked = Counter(cid for _, cid, _ in pl.ink_log)
        hand = Counter(g.cards[u].def_id for u in pl.hand)
        out.append({"deck": deck, "won": g.winner == p, "inked": dict(inked), "played": dict(g.played[p]),
                    "hand": dict(hand), "held": dict(g.held[p]), "discarded": dict(g.disc[p]), "sung": g.sung[p], "turns": g.turn})
    return out


def summarize(rows):
    by_kind = defaultdict(Counter)
    by_card = defaultdict(Counter)
    for r in rows:
        for fate in ("inked", "played", "hand", "held", "discarded"):
            for cid, n in r[fate].items():
                by_kind[(r["deck"], kind(cid))][fate] += n
                by_card[(r["deck"], cid)][fate] += n
    return by_kind, by_card


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("ai")
    ap.add_argument("--games", type=int, default=48)
    ap.add_argument("--decks", default="circle-of-life-worlds,emerald-ruby-worlds,emerald-amethyst-red,amber-steel-worlds")
    ap.add_argument("--seed", type=int, default=9000)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--out")
    A = ap.parse_args()
    with mp.Pool(A.workers, initializer=_init, initargs=(A,)) as pool:
        rows = [x for res in pool.imap_unordered(one, range(A.games)) for x in res]
    by_kind, by_card = summarize(rows)
    print(f"{A.ai}: {A.games} games, decks {A.decks}")
    print(f"{'deck':24} {'kind':10} {'inked':>6} {'played':>7} {'in hand':>8} {'ink %':>6} {'held castable':>14} {'discarded':>10}")
    for (deck, k), c in sorted(by_kind.items()):
        tot = c["inked"] + c["played"] + c["hand"]
        print(f"{deck:24} {k:10} {c['inked']:6} {c['played']:7} {c['hand']:8} {100 * c['inked'] / max(1, tot):5.0f}% {c['held']:14} {c['discarded']:10}")
    print("\nnon-character cards:")
    for (deck, cid), c in sorted(by_card.items()):
        if CARDS[cid].type == "character" and cid not in ("9-73",):
            continue
        tot = c["inked"] + c["played"] + c["hand"]
        print(f"{deck:24} {CARDS[cid].full_name[:34]:34} {c['inked']:4} inked {c['played']:4} played {c['hand']:3} hand {c['held']:4} held {c['discarded']:3} disc"
              f"  ink {100 * c['inked'] / max(1, tot):3.0f}%")
    if A.out:
        with open(A.out, "w") as f:
            json.dump(rows, f)


def _init(a):
    global A
    A = a


if __name__ == "__main__":
    main()
