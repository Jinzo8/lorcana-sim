"""BRAIN's answer beside the advisor's own (braincana docs/PLAN.md stage 7a: the overlay's plumbing).

Off unless the server is started with --brain <braincana v0 run folder>. Then every duels.ink snapshot the
extension logs is passed on, in order, to braincana's `python -m brain.advise <run>` (a separate process in
braincana's own Python, so torch never loads here), which keeps each game's history from the moves between
snapshots. /advise answers carry BRAIN's view under "brain":

    {"win": 0.62, "moves": [{"move": "quest Cinderella - Unintentional Icon", "p": 0.41}, ...], "turn": 7}
    or {"wait": reason} / {"error": message}

The advisor's own advice is unchanged; BRAIN only adds that field. If BRAIN is slow (over `timeout` seconds) or
its process has died, the field says so and the advice goes out without it.
"""
import hashlib
import json
import os
import pathlib
import queue
import subprocess
import threading

BRAIN_ROOT = pathlib.Path(os.environ.get("BRAIN_ROOT", r"C:/Users/letha/braincana"))


class Bridge:
    def __init__(self, run, device="cpu", root=BRAIN_ROOT, timeout=5.0):
        py = root / ".venv" / "Scripts" / "python.exe"
        if not py.exists():
            py = root / ".venv" / "bin" / "python"
        env = dict(os.environ, PYTHONIOENCODING="utf-8", BRAIN_NO_RUNLOG="1")
        self.proc = subprocess.Popen([str(py), "-m", "brain.advise", str(run), "--device", device], cwd=str(root),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, encoding="utf-8", bufsize=1, env=env)
        self.timeout = timeout
        self.jobs = queue.Queue()
        # game id -> {snapshot key: BRAIN's answer}: a snapshot is sent once, since a repeat (or a late one) would
        # add its move to the game's history again
        self.answers = {}
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        while True:
            duels, done = self.jobs.get()
            gid = str(duels.get("id") or "")
            line = json.dumps(duels, separators=(",", ":"), sort_keys=True)
            key = hashlib.sha1(line.encode("utf-8")).hexdigest()
            seen = self.answers.setdefault(gid, {})
            if key not in seen:
                try:
                    self.proc.stdin.write(line + "\n")
                    self.proc.stdin.flush()
                    out = self.proc.stdout.readline()
                    ans = json.loads(out) if out else {"error": "BRAIN stopped"}
                except (OSError, ValueError) as e:
                    ans = {"error": f"BRAIN: {type(e).__name__}: {e}"}
                seen[key] = ans
            if done is not None:
                done.append(seen[key])
                done[0].set()

    def seen(self, duels):
        """A logged snapshot: passed on in order, the answer kept, nobody waits."""
        if isinstance(duels, dict):
            self.jobs.put((duels, None))

    def ask(self, duels):
        """BRAIN's answer for this snapshot, or a note why there is none."""
        if self.proc.poll() is not None:
            return {"error": "BRAIN's process has stopped"}
        ev = threading.Event()
        box = [ev]
        self.jobs.put((duels, box))
        if not ev.wait(self.timeout):
            return {"wait": f"BRAIN took over {self.timeout:g} s"}
        return box[1] if len(box) > 1 else {"error": "no answer"}
