"""Export every Core card's typed effect IR (lorcana/ir.py) as JSON, with its feature tags.

    python tools/export_ir.py [--out rust/data/card_ir.json]

One entry per card: {"name", "abilities": [...], "unsupported": [...], "keywords": {...}, "tags": {...}}. Nodes are
plain JSON objects with a "node" field (Effect, Opaque, Unsupported, Condition, ...). Opaque nodes name the Python
handler that runs instead of a structured effect: the list of what still has to be ported or parsed.
"""
import argparse
import dataclasses
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from lorcana import coverage, ir  # noqa: E402


def enc(x):
    if dataclasses.is_dataclass(x):
        d = {"node": type(x).__name__}
        for f in dataclasses.fields(x):
            v = getattr(x, f.name)
            if v in (None, (), [], {}, "", False) and f.name != "polarity":
                continue
            d[f.name] = enc(v)
        return d
    if isinstance(x, dict):
        return {str(k): enc(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [enc(v) for v in x]
    if callable(x):
        return {"node": "Opaque", "name": getattr(x, "__qualname__", repr(x))}
    return x


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join("rust", "data", "card_ir.json"))
    a = ap.parse_args()
    out = {}
    for d in coverage.core_defs():
        c = ir.card_ir(d.id)
        e = enc(c)
        e.pop("node", None)
        e.pop("def_id", None)
        e["tags"] = ir.tags(c)
        out[d.id] = e
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=0, sort_keys=True)
        f.write("\n")
    print(f"{len(out)} cards -> {a.out}")


if __name__ == "__main__":
    main()
