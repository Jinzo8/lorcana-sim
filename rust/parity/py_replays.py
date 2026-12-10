"""Python side of the replay-reader parity check: tools/human_games.py's build_replay_game (+ apply_history) on
every replay under a folder, one JSON line per replay. The Rust twin is `cargo run --release --bin replays`.

    python rust/parity/py_replays.py data/replays > py.jsonl
"""
import glob
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.human_games import apply_history, build_replay_game, history_for, load_history  # noqa: E402


def main():
    folder = sys.argv[1]
    sim = "--no-sim" not in sys.argv
    history = load_history(folder)
    paths = sorted(set(glob.glob(os.path.join(folder, "**", "*.replay.gz"), recursive=True)))
    t0 = time.time()
    for path in paths:
        name = os.path.basename(path)
        if re.search(r"_p[3-9]\.replay\.gz$", name):
            continue
        h = history_for(history, path)
        try:
            rec, ds = build_replay_game(path, sim=sim)
            if h:
                apply_history(rec, h)
        except Exception as e:
            print(json.dumps({"file": name, "error": f"{type(e).__name__}: {e}"}))
            continue
        print(json.dumps({"file": name, "rec": rec, "decisions": ds}))
    print(f"{len(paths)} replays in {time.time() - t0:.1f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
