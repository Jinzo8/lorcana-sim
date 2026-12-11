"""Parity check: the overlay's whole answer from Rust (rust/src/overlay, advise(rust_full=True)) against the Python
answer built around the same Rust moves (advise(rust_full=False)).

    python rust/parity/advise_full.py [--n 40]

Positions: greedy games of every pair of DECKS at turns 1-12 (lorcana/advisor demo.sample_state), both seats, plus
mulligans of every deck with a learned model, with and without the opponent's deck. Compares every field except
timings. The plan's bracketed effect notes are compared separately: Python replays Rust's moves with its own
policies answering effect choices, so a note can differ when the two pick different targets; Rust's note is what
its search actually played. Likewise Python's plan can stop early where a random effect made its copy of the game
differ from Rust's: counted apart, as Rust's longer plan is the one its search played.
"""
import argparse
import copy
import itertools
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from advisor.advise import advise                    # noqa: E402
from advisor.state import export_state               # noqa: E402
from lorcana.ai import GreedyPolicy                  # noqa: E402
from lorcana.decks import DECKS                      # noqa: E402
from lorcana.engine import Game, GameOver            # noqa: E402
from lorcana import rust                             # noqa: E402

TIMING = {"ms", "rust_ms", "engine"}


def positions(n, seed):
    rng = random.Random(seed)
    names = list(DECKS)
    out = []
    for i in range(n):
        d0, d1 = rng.choice(names), rng.choice(names)
        turn, s = rng.randint(1, 12), rng.randint(1, 10 ** 6)
        g = Game([DECKS[d0], DECKS[d1]], [GreedyPolicy(s), GreedyPolicy(s + 1)], seed=s, first=rng.randint(0, 1))
        try:
            g.setup()
            while g.turn < turn - 1 and not g.ended:
                g.take_turn()
            if g.ended:
                continue
            g.begin_turn()
        except GameOver:
            continue
        me = g.active if rng.random() < 0.8 else 1 - g.active
        named = rng.random() < 0.7
        st = export_state(g, me, my_deck=[d0, d1][me] if named else None, opp_deck=[d1, d0][me] if named else None)
        out.append((f"{d0} v {d1} t{turn} s{s} me{me}{'' if named else ' unnamed'}", st))
    return out


def mulligans():
    # the overlay answers mulligans with the search bot's own mulligan; the old Python per-deck model, which this
    # compares, only with LORCANA_OLD_MULL=1 (the Rust binary inherits it)
    os.environ["LORCANA_OLD_MULL"] = "1"
    from advisor.demo import sample_mulligan_snapshot
    from advisor.duels import to_state
    from lorcana import mulligan as M
    out = []
    for deck in M.load_models():
        if deck not in DECKS:
            continue
        for seed in (1, 2, 3):
            st = to_state(sample_mulligan_snapshot(seed=seed, deck=deck))
            st["my_deck"] = deck
            for opp in (None, "amber-steel-worlds", "porfiry"):
                s2 = dict(st, opp_deck=opp)
                out.append((f"mulligan {deck} s{seed} vs {opp}", s2))
    return out


def split_notes(adv):
    notes = []
    for i, t in enumerate(adv.get("plan") or []):
        base, _, rest = t.partition("  [")
        notes.append(rest.rstrip("]"))
        adv["plan"][i] = base
    return notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--show", type=int, default=5, help="field differences to print")
    ap.add_argument("--notes", action="store_true", help="print the effect notes that differ")
    a = ap.parse_args()
    if not rust.binary("advise"):
        sys.exit("build rust first: cd rust && cargo build --release")
    cases = positions(a.n, a.seed) + mulligans()
    same = diff = note_diff = cut = 0
    shown = 0
    for name, st in cases:
        r = advise(copy.deepcopy(st), rust_full=True)
        p = advise(copy.deepcopy(st), rust_full=False)
        if r.get("engine") != "rust" and "mulligan" not in r:
            print(f"{name}: Rust answered nothing (fell back)")
        if "mulligan" in r and r.get("mulligan_detail", {}).get("source") != "learned model":
            continue
        rn, pn = split_notes(r), split_notes(p)
        if rn != pn:
            note_diff += 1
            if a.notes:
                print(f"notes {name}:\n  rust:   {rn}\n  python: {pn}")
        bad = sorted(k for k in set(r) | set(p) if k not in TIMING and r.get(k) != p.get(k))
        rp, pp = r.get("plan") or [], p.get("plan") or []
        if set(bad) <= {"plan", "plan_actions", "lore_after_plan", "thinking"} and len(pp) < len(rp) and rp[:len(pp)] == pp:
            # Python replays Rust's plan on its own copy of the game and stops where a random effect made the copies
            # differ; Rust's plan is the one its search played
            cut += 1
            continue
        if bad:
            diff += 1
            if shown < a.show:
                shown += 1
                print(f"--- {name}: {bad}")
                for k in bad[:3]:
                    print(f"  rust:   {json.dumps(r.get(k))[:600]}")
                    print(f"  python: {json.dumps(p.get(k))[:600]}")
        else:
            same += 1
    print(f"{same} of {same + diff + cut} positions identical in every field; Python's copy of the plan stopped early "
          f"(the copies drifted apart) in {cut}; effect notes differ in {note_diff}")
    sys.exit(1 if diff else 0)


if __name__ == "__main__":
    main()
