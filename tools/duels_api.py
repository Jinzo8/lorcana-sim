"""Pull your own games from the duels.ink API and add them to the overlay's game logs.

duels.ink gives each account personal API tokens (96 hex characters, Settings on duels.ink). With one,
this downloads, for every game in your match history:
  - the match-history row        -> data/duels-api/history.jsonl (one row per game, newest wins)
  - your replay (.replay.gz)     -> data/replays/<game_id>_p<seat>.replay.gz (skipped if already there)
  - your game log (.logs.gz)     -> data/duels-api/gamelogs/<game_id>.logs.gz
and, for each game that also has an overlay live log (data/live-games/<game_id>.jsonl), appends
  {"type": "moves", "source": "duels.ink api", "entries": [...]}   the whole move log from turn 1
  {"type": "duels_api", "history": {...}, "replay": path, "gamelog": path}
once per game (run it again and nothing is added twice).

The API only serves games you played: spectated games get 404, so they can't be filled in this way.

Keys: never put a key in the repo. Default key file is ../duels_api_key.txt (next to the lorcana-sim
folder), one key per line; or set DUELS_API_KEY (several keys separated by commas or spaces).

  python tools/duels_api.py                 # everything (history, replays, logs, merge)
  python tools/duels_api.py --since 2026-12-01 --no-replays
  python tools/duels_api.py --merge-only    # only merge already-downloaded logs into live-games

Rate limits (duels.ink api-docs.md): 20 history pages / min, 30 file reads / min, 3 at once. This script
asks one at a time, waits 2.1 s between file reads and honours Retry-After on 429.
"""
import argparse
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://duels.ink"
UA = "lorcana-sim-duels-api/1"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # handle redirects ourselves so the token is never sent on to the CDN
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def load_keys(path):
    keys = []
    env = os.environ.get("DUELS_API_KEY", "")
    keys += env.replace(",", " ").split()
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            keys += [l.strip() for l in f if l.strip() and not l.startswith("#")]
    out = []
    for k in keys:
        if k not in out:
            out.append(k)
    return out


def _request(url, key=None, data=None, tries=6):
    """GET (or POST json) with the token on duels.ink only; follows a redirect without the token."""
    for attempt in range(tries):
        headers = {"User-Agent": UA, "Accept": "application/json, */*"}
        if key and urllib.parse.urlparse(url).netloc.endswith("duels.ink"):
            headers["Authorization"] = "Bearer " + key
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers)
        try:
            with _opener.open(req, timeout=60) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urllib.parse.urljoin(url, e.headers["Location"])
                key = None if not urllib.parse.urlparse(url).netloc.endswith("duels.ink") else key
                continue
            if e.code == 429:
                if e.headers.get("X-Concurrency-Limit"):
                    wait = 3
                else:
                    wait = float(e.headers.get("Retry-After") or 10)
                print(f"  rate limited, waiting {wait:.0f} s", file=sys.stderr)
                time.sleep(wait + 0.5)
                continue
            return e.code, dict(e.headers), e.read()
        except urllib.error.URLError as e:
            if attempt == tries - 1:
                raise
            print(f"  network error ({e.reason}), retrying", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    return 0, {}, b""


def match_history(key, since=None):
    rows, cursor = [], None
    while True:
        q = {"format": "json", "limit": "250"}
        if cursor:
            q["cursor"] = cursor
        if since:
            q["from"] = since
        st, _, body = _request(f"{BASE}/api/me/match-history?{urllib.parse.urlencode(q)}", key)
        if st == 401 or st == 403:
            raise SystemExit(f"duels.ink refused the key (HTTP {st}): check it in duels.ink settings")
        if st != 200:
            raise SystemExit(f"match history failed: HTTP {st}: {body[:200]!r}")
        d = json.loads(body)
        rows += d.get("games") or []
        cursor = d.get("next_cursor")
        print(f"  history: {len(rows)} games", file=sys.stderr)
        if not cursor:
            return rows
        time.sleep(3.1)   # 20 pages / min


def _gunzip(raw):
    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


def read_gamelog(path):
    """Log entries from a .logs.gz: a JSON list, {"logs"|"entries": [...]}, or one entry per line."""
    with open(path, "rb") as f:
        txt = _gunzip(f.read()).decode("utf-8")
    try:
        d = json.loads(txt)
    except json.JSONDecodeError:
        return [json.loads(l) for l in txt.splitlines() if l.strip()]
    if isinstance(d, dict):
        for k in ("logs", "entries", "log", "gameLog"):
            if isinstance(d.get(k), list):
                return d[k]
        return []
    return d if isinstance(d, list) else []


def _existing_replay(rep_dir, gid):
    if not os.path.isdir(rep_dir):
        return None
    for name in os.listdir(rep_dir):
        if name.startswith(gid + "_p") and name.endswith(".replay.gz"):
            return os.path.join(rep_dir, name)
    return None


def download(row, key, data_dir, rep_dir, want_replay=True, want_log=True):
    gid = row.get("game_id")
    got = {}
    if want_log and row.get("gamelog_url"):
        path = os.path.join(data_dir, "gamelogs", f"{gid}.logs.gz")
        if not os.path.exists(path):
            st, _, body = _request(urllib.parse.urljoin(BASE, row["gamelog_url"]), key)
            time.sleep(2.1)
            if st == 200 and body:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(body if body[:2] == b"\x1f\x8b" else gzip.compress(body))
            else:
                print(f"  {gid}: game log HTTP {st}", file=sys.stderr)
        if os.path.exists(path):
            got["gamelog"] = path
    if want_replay and row.get("replay_url"):
        path = _existing_replay(rep_dir, gid)
        if not path:
            st, _, body = _request(urllib.parse.urljoin(BASE, row["replay_url"]), key)
            time.sleep(2.1)
            if st == 200 and body:
                try:
                    seat = json.loads(_gunzip(body)).get("perspective", "x")
                except (ValueError, UnicodeDecodeError):
                    seat = "x"
                path = os.path.join(rep_dir, f"{gid}_p{seat}.replay.gz")
                os.makedirs(rep_dir, exist_ok=True)
                with open(path, "wb") as f:
                    f.write(body if body[:2] == b"\x1f\x8b" else gzip.compress(body))
            else:
                print(f"  {gid}: replay HTTP {st}", file=sys.stderr)
                path = None
        if path:
            got["replay"] = path
    return got


def merge_into_live(live_dir, gid, row, got):
    """Append the API's move log + row to data/live-games/<gid>.jsonl once. Returns True if added."""
    path = os.path.join(live_dir, f"{gid}.jsonl")
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8") as f:
        for line in f:
            if '"duels_api"' in line:
                try:
                    if json.loads(line).get("type") == "duels_api":
                        return False
                except ValueError:
                    pass
    recs = []
    t = time.time()
    if got.get("gamelog"):
        entries = read_gamelog(got["gamelog"])
        if entries:
            recs.append({"t": t, "type": "moves", "source": "duels.ink api", "entries": entries})
    rel = {k: os.path.relpath(v, ROOT).replace(os.sep, "/") for k, v in got.items()}
    recs.append({"t": t, "type": "duels_api", "history": row, **rel})
    with open(path, "a", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--key-file", default=os.path.join(os.path.dirname(ROOT), "duels_api_key.txt"))
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "duels-api"))
    ap.add_argument("--replays", default=os.path.join(ROOT, "data", "replays"))
    ap.add_argument("--live", default=os.path.join(ROOT, "data", "live-games"))
    ap.add_argument("--since", help="only games updated on or after this ISO date")
    ap.add_argument("--no-replays", action="store_true")
    ap.add_argument("--no-logs", action="store_true")
    ap.add_argument("--merge-only", action="store_true", help="no downloads; merge what is in --data")
    ap.add_argument("--limit", type=int, help="at most this many games (newest first), for a quick test")
    a = ap.parse_args(argv)

    hist_path = os.path.join(a.data, "history.jsonl")
    history = {}
    if os.path.exists(hist_path):
        with open(hist_path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                history[r.get("game_id")] = r

    keys = [] if a.merge_only else load_keys(a.key_file)
    if not a.merge_only and not keys:
        raise SystemExit(f"no duels.ink API key: put one per line in {a.key_file} or set DUELS_API_KEY")

    owner = {}   # game_id -> index of the key that listed it
    for i, key in enumerate(keys):
        print(f"key {i + 1}/{len(keys)}", file=sys.stderr)
        for r in match_history(key, a.since):
            history[r.get("game_id")] = r
            owner.setdefault(r.get("game_id"), i)
    if keys:
        os.makedirs(a.data, exist_ok=True)
        with open(hist_path, "w", encoding="utf-8") as f:
            for r in history.values():
                f.write(json.dumps(r) + "\n")

    gids = list(history)
    if a.limit:
        gids = gids[:a.limit]
    n_log = n_rep = n_merged = 0
    for n, gid in enumerate(gids, 1):
        row = history[gid]
        if a.merge_only:
            got = {}
            p = os.path.join(a.data, "gamelogs", f"{gid}.logs.gz")
            if os.path.exists(p):
                got["gamelog"] = p
            p = _existing_replay(a.replays, gid)
            if p:
                got["replay"] = p
        else:
            got = download(row, keys[owner.get(gid, 0)], a.data, a.replays,
                           not a.no_replays, not a.no_logs)
        n_log += "gamelog" in got
        n_rep += "replay" in got
        if merge_into_live(a.live, gid, row, got):
            n_merged += 1
        if n % 25 == 0:
            print(f"  {n}/{len(gids)} games", file=sys.stderr)
    print(f"{len(gids)} games: {n_log} game logs, {n_rep} replays, {n_merged} live-games files enriched")


if __name__ == "__main__":
    main()
