"""Python side of the bot parity probe (rust/src/bin/botprobe.rs): random games that log the bots' position
functions at every decision. Usage (repo root): python rust/parity/py_botprobe.py <deck-a> <deck-b> <seed> <n>"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from py_trace import ParityRandom, resolve_deck  # noqa: E402
from lorcana import ai  # noqa: E402
from lorcana.combo_value import potential  # noqa: E402
from lorcana.engine import Game  # noqa: E402
from lorcana.learned import win_logit  # noqa: E402


def b(x):
    return format(struct.unpack("<Q", struct.pack("<d", float(x)))[0], "x")


def lines(g, p, actions):
    return [f"T{g.turn} P{p} eval {b(ai.evaluate(g, 0))} {b(ai.evaluate(g, 1))} learned {b(win_logit(g, 0))} "
            f"{b(win_logit(g, 1))} combo {b(potential(g, 0, ai.char_value))} {b(potential(g, 1, ai.char_value))}"]


class Probe(ParityRandom):
    def __init__(self, seed, out):
        super().__init__(seed)
        self.out = out

    def choose_action(self, g, p, actions):
        self.out.extend(lines(g, p, actions))
        return super().choose_action(g, p, actions)


def main():
    a, bb, s0, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    out = []
    for s in range(s0, s0 + n):
        tr = []
        g = Game([resolve_deck(a), resolve_deck(bb)], [Probe(s * 1000 + 1, tr), Probe(s * 1000 + 2, tr)],
                 seed=s, first=s % 2)
        g.play_game()
        out.append(f"GAME {s}")
        out += tr
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
