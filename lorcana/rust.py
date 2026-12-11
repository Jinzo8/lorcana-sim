"""Bridge to the Rust engine (rust/, the default engine for bot games and replay checks).

The Rust port plays the rules, every card and the bots CODY, MATT and MOOO move for move like the Python engine
(rust/README.md has the parity checks), about 16x faster for bot games. The tools below hand their games to it:

    tools/bot_league.py, tools/deck_league.py, tools/random_league.py (with --no-reveal), tools/bot_tournament.py
    tools/human_games.py (the replay half)

A game goes to Rust only when both bots have a Rust port (CODY, MATT, MOOO) and the runner uses nothing the port
lacks (Game.reveal_colors / lorcana/matchup.py). Anything else, such as ZACH, Optimus or Megatron, plays in Python
as before. The Python engine is frozen as the reference: a rule or card change lands in both, with the parity
checks passing.

    LORCANA_ENGINE=python python tools/bot_league.py ...     # force the Python engine
    cd rust && cargo build --release                        # build (or rebuild after a change) the binaries

If the binary is missing, or older than the Rust sources or card data, the tools warn and use Python.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUST = os.path.join(ROOT, "rust")
# bots with a Rust port (lorcana/bots.py). Since 2026-12-10 the Rust bots play on the v5 human move model
# (results/policy-v5), so their games differ from LORCANA_ENGINE=python's; "cody-v4" etc. are the Python ones.
BOTS = ("cody", "matt", "mooo")
_warned = set()


def engine():
    """'rust' (default) or 'python', from LORCANA_ENGINE."""
    e = os.environ.get("LORCANA_ENGINE", "rust").strip().lower()
    return e if e in ("rust", "python") else "rust"


def _warn(msg):
    if msg not in _warned:
        _warned.add(msg)
        print(f"[rust] {msg}", file=sys.stderr, flush=True)


def _newest(path):
    t = 0.0
    for d, _, files in os.walk(path):
        for f in files:
            t = max(t, os.path.getmtime(os.path.join(d, f)))
    return t


def binary(name):
    """Path of rust/target/release/<name>, or None (with a warning) if it is missing or stale."""
    p = os.path.join(RUST, "target", "release", name + (".exe" if os.name == "nt" else ""))
    if not os.path.exists(p):
        _warn(f"{os.path.relpath(p, ROOT)} not built (cd rust && cargo build --release); using the Python engine")
        return None
    src = max(_newest(os.path.join(RUST, "src")), _newest(os.path.join(RUST, "data")))
    if src > os.path.getmtime(p):
        _warn(f"{os.path.relpath(p, ROOT)} is older than rust/src or rust/data (cd rust && cargo build --release); "
              "using the Python engine")
        return None
    return p


def usable(bots, reveal=False, name="games"):
    """True if games between these bots can run in Rust: engine is rust, the bots are ported, the binary is fresh."""
    if engine() != "rust":
        return False
    if reveal:
        _warn("Game.reveal_colors is not in the Rust port; using the Python engine")
        return False
    missing = sorted({b.lower() for b in bots} - set(BOTS))
    if missing:
        _warn(f"no Rust port for {', '.join(missing)}; using the Python engine")
        return False
    return binary(name) is not None


def job(bots, pol_seeds, decks, seed, first):
    """One game for the games binary. bots, pol_seeds and decks by seat; a deck is a name or a list of card ids;
    first is 0, 1 or None (seeded coin flip). Policies are built like h2h_all.make(config(bot), pol_seed)."""
    return {"bots": [b.lower() for b in bots], "pol_seeds": list(pol_seeds), "decks": [list(d) if not isinstance(d, str)
            else d for d in decks], "seed": seed, "first": first}


def play(jobs, threads=None):
    """Play jobs in Rust; yields (index, result) as games finish. result: winner, turn, lore, turn_stats, mull."""
    exe = binary("games")
    if exe is None:
        raise RuntimeError("rust/target/release/games is missing or stale")
    cmd = [exe] + (["--threads", str(threads)] if threads else [])
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    proc.stdin.write("".join(json.dumps({**j, "id": i}) + "\n" for i, j in enumerate(jobs)))
    proc.stdin.close()
    for line in proc.stdout:
        r = json.loads(line)
        if "error" in r:
            proc.kill()
            raise RuntimeError(f"rust games: job {r['id']}: {r['error']}")
        yield r.pop("id"), r
    if proc.wait() != 0:
        raise RuntimeError(f"rust games exited with {proc.returncode}")


def replays(folder, sim=True):
    """tools/human_games.py's replay half in Rust: every 2-player .replay.gz under folder, read and (with sim) checked
    move by move, history applied. Returns {normalized path: {"rec", "decisions"} or {"error"}}."""
    exe = binary("replays")
    if exe is None:
        raise RuntimeError("rust/target/release/replays is missing or stale")
    proc = subprocess.Popen([exe, folder] + ([] if sim else ["--no-sim"]), stdout=subprocess.PIPE, text=True,
                            encoding="utf-8")
    out = {}
    for line in proc.stdout:
        r = json.loads(line)
        out[_norm(r.pop("path"))] = r
    if proc.wait() != 0:
        raise RuntimeError(f"rust replays exited with {proc.returncode}")
    return out


def _norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def from_replays(results, path):
    """The Rust result for one replay path (see replays), or None if Rust did not read it (say, a .json replay)."""
    return results.get(_norm(path))


def play_one(j):
    """Play one job in Rust and return its result (for runners whose next game depends on the last)."""
    return next(play([j], threads=1))[1]


def imap(py_play, rust_job, rust_row, jobs, procs, use_rust):
    """Run a tool's jobs, yielding rows as they finish. use_rust: a bool, or job -> bool to pick per game (say,
    CODY vs MATT in Rust and ZACH's games in Python). Rust games run first: rust_job(job) -> job(...), and
    rust_row(job, result) -> the row py_play(job) would return. The rest run py_play on a pool of procs workers."""
    pick = use_rust if callable(use_rust) else (lambda j: use_rust)
    rs = [j for j in jobs if pick(j)]
    py = [j for j in jobs if not pick(j)]
    if rs:
        print(f"[rust] {len(rs)} of {len(jobs)} games on the Rust engine", file=sys.stderr, flush=True)
        for i, r in play([rust_job(j) for j in rs], threads=procs):
            yield rust_row(rs[i], r)
    if py:
        import multiprocessing as mp
        with mp.Pool(procs) as pool:
            yield from pool.imap_unordered(py_play, py, chunksize=1)


def turns(r):
    """Whole player turns in a game result, as the tools count them (sum of both players' turn_stats)."""
    return sum(len(t) for t in r["turn_stats"])


class _Advisor:
    """One long-running rust/target/release/advise process: card data and models load once, not per call.
    Restarted when the binary is rebuilt, dies or times out."""

    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.proc = None
        self.exe = None
        self.mtime = None
        self.lines = None

    def _start(self, exe):
        import queue
        import threading
        self.stop()
        self.proc = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                     encoding="utf-8", bufsize=1)
        self.exe, self.mtime = exe, os.path.getmtime(exe)
        self.lines = queue.Queue()
        out, q = self.proc.stdout, self.lines

        def pump():
            for line in out:
                q.put(line)
            q.put(None)
        threading.Thread(target=pump, daemon=True).start()

    def stop(self):
        if self.proc is not None:
            try:
                self.proc.kill()
            except OSError:
                pass
        self.proc = None

    def ask(self, exe, req, timeout):
        import queue
        with self.lock:
            if (self.proc is None or self.proc.poll() is not None or exe != self.exe
                    or os.path.getmtime(exe) != self.mtime):
                self._start(exe)
            try:
                self.proc.stdin.write(json.dumps(req) + "\n")
                self.proc.stdin.flush()
                line = self.lines.get(timeout=timeout)
            except (OSError, queue.Empty) as e:
                self.stop()
                raise RuntimeError(f"no answer ({type(e).__name__})")
            if line is None:
                self.stop()
                raise RuntimeError("the process exited")
            return json.loads(line)


_ADVISOR = _Advisor()


def advise(req, timeout=60):
    """The overlay's advice from Rust (rust/src/bin/advise.rs, kept running between calls). req is
    {"full": True, "state", "bot", "seed", "plan_steps"} for the whole advice (advisor/advise.py advise()'s dict), or
    {"state", "bot", "seed", "plan_steps", "exclude"} for the move and plan only. Returns its answer dict, or None
    (with a warning) when the engine is python, the binary is missing or stale, or it fails, so advisor/advise.py
    falls back to Python."""
    if engine() != "rust":
        return None
    exe = binary("advise")
    if exe is None:
        return None
    try:
        out = _ADVISOR.ask(exe, req, timeout)
    except Exception as e:   # crash, timeout or no output
        _warn(f"advise failed ({e}); using Python")
        return None
    if "error" in out:
        _warn(f"advise: {out['error']}; using Python")
        return None
    return out
