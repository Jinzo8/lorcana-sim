"""Export every card's generic abilities (lorcana/generic.py abil(): parsed card text + custom.py replacements)
for the Rust engine:

    python rust/tools/gen_abilities.py [--sources /tmp/fns.md]

Writes rust/data/abilities.json: {card id: {"by_trigger": {trigger: [ability]}, "statics": [...],
"activated": [ability], "flags": {...}, "unparsed": [...]}}. Python data maps to JSON as-is (tuples become
lists); a Python callable becomes {"$fn": key}, where key is "<module>.<function>" for a named function and
"<card id>:<path>" for a lambda. rust/src/custom/*.rs implement those keys; the Rust loader lists any key
it does not know. A closure made by custom_kit.T(text) becomes {"$run": effects}.
--sources writes every callable's Python source (a porting checklist).
"""
import argparse
import inspect
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from lorcana.cards import CARDS  # noqa: E402
from lorcana.generic import abil  # noqa: E402

FNS = {}       # id(fn) -> key
SOURCES = {}   # key -> (fn, role)


def fn_key(f, card, path):
    if id(f) in FNS:
        return FNS[id(f)]
    mod = f.__module__.split(".")[-1]
    if f.__name__ == "<lambda>":
        key = f"{card}:{path}"
    else:
        key = f"{mod}.{f.__qualname__}"
    FNS[id(f)] = key
    return key


def enc(x, card, path):
    if callable(x) and not isinstance(x, type):
        if x.__qualname__ == "T.<locals>.fn":
            effs = [c.cell_contents for c in x.__closure__ if isinstance(c.cell_contents, list)][0]
            return {"$run": enc(effs, card, path + ".run")}
        key = fn_key(x, card, path)
        SOURCES.setdefault(key, (x, path))
        return {"$fn": key}
    if isinstance(x, dict):
        return {str(k): enc(v, card, f"{path}.{k}") for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [enc(v, card, f"{path}.{i}") for i, v in enumerate(x)]
    if isinstance(x, (set, frozenset)):
        return [enc(v, card, f"{path}.{i}") for i, v in enumerate(sorted(x))]
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    raise TypeError(f"{card} {path}: {type(x)} {x!r}")


def ability(ab, card, path):
    return {"name": ab.name, "trigger": enc(ab.trigger, card, path + ".trigger"),
            "effects": enc(ab.effects, card, path + ".effects"), "cond": enc(ab.cond, card, path + ".cond"),
            "once": ab.once, "may": ab.may, "cost": enc(ab.cost, card, path + ".cost"), "text": ab.text,
            "partial": ab.partial}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources")
    args = ap.parse_args()
    out = {}
    for cid in sorted({d.id for d in CARDS.values()}):
        a = abil(cid)
        if a is None:
            continue
        out[cid] = {
            "by_trigger": {t: [ability(ab, cid, f"{t}{i}") for i, ab in enumerate(l)] for t, l in a.by_trigger.items()},
            "statics": enc(a.statics, cid, "s"),
            "activated": [ability(ab, cid, f"act{i}") for i, ab in enumerate(a.activated)],
            "flags": enc(a.flags, cid, "f"),
            "unparsed": list(a.unparsed),
        }
    path = os.path.join(ROOT, "rust", "data", "abilities.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(out)} cards with generic abilities, {len(SOURCES)} Python callables")
    if args.sources:
        with open(args.sources, "w", encoding="utf-8") as f:
            for key, (fn, p) in sorted(SOURCES.items()):
                try:
                    src = inspect.getsource(fn)
                except OSError:
                    src = "<no source>"
                f.write(f"### {key}  ({inspect.getsourcefile(fn).split('/')[-1]}:{fn.__code__.co_firstlineno})\n{src}\n")


if __name__ == "__main__":
    main()
