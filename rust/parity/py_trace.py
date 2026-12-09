"""Python side of the Rust parity harness: plays random games on the Python engine and writes the same
trace as the Rust binary `trace` (rust/src/bin/trace.rs). Usage (from the repo root):

    python rust/parity/py_trace.py porfiry amber-steel-worlds <first-seed> <n-games>
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lorcana import abilities as A  # noqa: E402
from lorcana.decks import DECKS  # noqa: E402
from lorcana.engine import Game  # noqa: E402


def fmt_action(a):
    if a[0] == "sing":
        return f"sing {a[1]} {','.join(str(x) for x in a[2])}"
    return " ".join(str(x) for x in a)


def join(v):
    return ",".join(str(u) for u in v)


def dump(g):
    s = f"T{g.turn} A{g.active}"
    for p in (0, 1):
        pl = g.players[p]
        ink = ",".join(f"{u}:{int(g.cards[u].exerted)}" for u in pl.inkwell)
        play = ",".join(f"{u}:{int(g.cards[u].exerted)}:{g.cards[u].damage}:"
                        f"{A.strength(g, u)}/{A.willpower(g, u)}/{A.lore_value(g, u)}:{join(g.cards[u].under)}:"
                        f"{g.cards[u].at}" for u in pl.play)
        s += (f" | P{p} L{pl.lore} D{pl.ink_drops} cp{pl.chars_played} dc{sum(pl.discounts)} h[{join(pl.hand)}]"
              f" d[{join(pl.deck)}] i[{ink}] x[{join(pl.discard)}] p[{play}]")
    return s


def _py(o):
    return str(o)


class ParityRandom:
    """Twin of rust/src/policy.rs:RandomPolicy: uniform choices from its own random.Random(seed)."""

    def __init__(self, seed, trace=None):
        self.rng = random.Random(seed)
        self.trace = trace

    def mulligan(self, g, p, hand):
        back = [u for u in hand if self.rng.randrange(2) == 1]
        if self.trace is not None:
            self.trace.append(f"mulligan P{p} {join(back)}")
        return back

    def choose_action(self, g, p, actions):
        i = self.rng.randrange(len(actions))
        if self.trace is not None:
            self.trace.append(dump(g))
            self.trace.append(f"  acts [{'; '.join(fmt_action(a) for a in actions)}] -> {fmt_action(actions[i])}")
        return actions[i]

    def choose(self, g, p, kind, options, info):
        opts = list(options)
        n = len(opts) + (1 if (info.get("may") or info.get("allow_none")) else 0)
        if n == 0:
            return None
        i = self.rng.randrange(n)
        x = opts[i] if i < len(opts) else None
        if self.trace is not None:
            self.trace.append(f"  ask P{p} {kind} [{','.join(_py(o) for o in opts)}] -> {x}")
        return x


def resolve_deck(name):
    """A deck name (lorcana/decks.py DECKS / EXTRA_DECKS / REVIEW_DECKS) or "ids:<id>*<n>,<id>*<n>,..."."""
    if name.startswith("ids:"):
        out = []
        for part in name[4:].split(","):
            cid, _, n = part.partition("*")
            out += [cid] * int(n or 1)
        return out
    from lorcana.decks import EXTRA_DECKS, REVIEW_DECKS
    return {**DECKS, **EXTRA_DECKS, **REVIEW_DECKS}[name]


def play(deck_a, deck_b, seed, trace=None):
    g = Game([resolve_deck(deck_a), resolve_deck(deck_b)],
             [ParityRandom(seed * 1000 + 1, trace), ParityRandom(seed * 1000 + 2, trace)],
             seed=seed, first=seed % 2)
    w = g.play_game()
    return g, w


def main():
    a, b, s0, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    out = []
    for s in range(s0, s0 + n):
        tr = []
        g, w = play(a, b, s, tr)
        out.append(f"GAME {s}")
        out += tr
        out.append(dump(g))
        out.append(f"RESULT {w} T{g.turn}")
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
