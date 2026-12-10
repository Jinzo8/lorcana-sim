"""Compare parity/py_replays.py output with the Rust `replays` bin: per replay, the game record and every decision.

    python rust/parity/diff_replays.py py.jsonl rust.jsonl
"""
import json
import sys
from collections import Counter


def load(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            out[d["file"]] = d
    return out


def first_diff(a, b, path=""):
    if type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        return f"{path}: {a!r} != {b!r}"
    if isinstance(a, dict):
        for k in list(a) + [k for k in b if k not in a]:
            if k not in a or k not in b:
                return f"{path}.{k}: only in {'rust' if k not in a else 'python'}"
            d = first_diff(a[k], b[k], f"{path}.{k}")
            if d:
                return d
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: length {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return None
    return None if a == b else f"{path}: {a!r} != {b!r}"


def main():
    py, rs = load(sys.argv[1]), load(sys.argv[2])
    same_games = same_moves = moves = 0
    status = Counter()
    bad = []
    for f in sorted(set(py) | set(rs)):
        a, b = py.get(f), rs.get(f)
        if a is None or b is None:
            bad.append(f"{f}: only in {'rust' if a is None else 'python'}")
            continue
        if "error" in a or "error" in b:
            if a.get("error") != b.get("error"):
                bad.append(f"{f}: error {a.get('error')!r} vs {b.get('error')!r}")
            continue
        ok = True
        d = first_diff(a["rec"], b["rec"], "rec")
        if d:
            bad.append(f"{f}: {d}")
            ok = False
        for i, (x, y) in enumerate(zip(a["decisions"], b["decisions"])):
            moves += 1
            status[x.get("sim_check")] += 1
            d = first_diff(x, y, f"decision[{i}]")
            if d:
                bad.append(f"{f}: {d}")
                ok = False
            else:
                same_moves += 1
        if len(a["decisions"]) != len(b["decisions"]):
            bad.append(f"{f}: {len(a['decisions'])} vs {len(b['decisions'])} decisions")
            ok = False
        same_games += ok
    print(f"{same_games}/{len(py)} replays identical, {same_moves}/{moves} moves identical; "
          f"python sim checks: {dict(status)}")
    for line in bad[:40]:
        print("  " + line[:400])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
