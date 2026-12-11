"""Replay test for the overlay: feed saved duels.ink positions through the advisor and flag odd suggestions.

    python -m advisor.replay_check                       # regression cases + your saved games (see SOURCES)
    python -m advisor.replay_check data/live-games/abc.jsonl game.replay.gz --engine both --max 200
    python -m advisor.replay_check --cases-only --json out.json

Positions come from (all read-only, your own games only):
- advisor/replay_cases/*.json   hand-made regression cases from past overlay bugs (PR 170, 173, 184)
- data/live-games/*.jsonl       the server's game logs: every "advice" record is the exact position the overlay
                                was asked about (spectated games are skipped)
- data/flagged/flags.jsonl      moments you marked "This looks wrong"
- *.replay.gz / *.json          duels.ink replays (each of our main-phase decision points)

Each suggested plan is played out again on the sim game the advice was built on and checked for:
- error  illegal        a step that isn't a legal move at that point of the plan
- error  hidden-info    a step's text names a card the plan only guessed (top of a deck, a drawn card, the
                        opponent's hand), or a later step plays or uses such a card as if it were known
- error  order-after    a "when you play this, if you played another character this turn" card (Day Camp Judy,
                        Clawhauser, ...) played first while the plan plays another character after it
- warn   after-alone    such a card played as the first character while another character fits in the ink before it
- warn   info-first     a move that draws or looks at cards comes after other moves it could have gone before
                        (not when an earlier step made it cheaper, e.g. Grandmother Willow before a free Bobby)
- warn   inked-discount the plan inks a character that a later step's discount makes affordable this turn
                        (inking Bobby Zimuruski, then playing Grandmother Willow, who would have made him free)
- warn   missed-ink     the plan never inks although we haven't inked this turn and hold an inkable card
- warn   same-name      a step uses a card with the same name as one an earlier step exerted, without saying
                        "the other" (reads like the exerted card acting twice)
- warn   engine-split   the Rust plan had a next move the Python game doesn't allow (the shown plan stops early)
- note   fallback       Rust was asked but the Python AI answered
Nothing here shows hidden cards: reports name only cards from your hand, the board and the plan text itself.
"""
import argparse
import copy
import glob
import gzip
import hashlib
import json
import os
import re
import sys

from .advise import advise, describe

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "replay_cases")
SOURCES = [CASES, os.path.join(ROOT, "data", "live-games"), os.path.join(ROOT, "data", "flagged", "flags.jsonl"),
           os.path.join(ROOT, "data", "replays")]
SEVERITY = {"after-alone": "warn", "illegal": "error", "hidden-info": "error", "order-after": "error", "info-first": "warn",
            "missed-ink": "warn", "inked-discount": "warn", "same-name": "warn", "engine-split": "warn", "fallback": "note"}

_INFO = re.compile(r"\bDRAWS?\b|LOOK AT THE TOP|REVEALS? THE TOP")
_QUESTS = ("THIS CHARACTER QUESTS", "SHE QUESTS", "HE QUESTS", "THEY QUEST")


def info_text(text, kind):
    """Card text with an unconditional draw / look / reveal for kind "quest" (a quest trigger), "char" (on play)
    or "action". Same idea as PR 173's lorcana.sanity.info_text, kept here so the check doesn't need it."""
    for seg in (text or "").upper().split(" / "):
        if " IF " in seg or not _INFO.search(seg):
            continue
        if kind == "action" or (kind == "quest" and any(w in seg for w in _QUESTS)) or \
                (kind == "char" and "WHEN YOU PLAY THIS CHARACTER" in seg):
            return True
    return False


def info_move(g, a):
    try:
        if a[0] == "quest":
            return info_text(g.c(a[1]).d.text, "quest")
        if a[0] in ("play", "shift", "sing"):
            d = g.c(a[1]).d
            return info_text(d.text, "char" if d.type == "character" else "action")
    except Exception:
        pass
    return False


def _uids(a):
    out = [x for x in a[1:] if isinstance(x, int)]
    if a[0] == "sing":
        out += list(a[2])
    return out


def _hidden(g, me):
    """Cards nobody has seen: both decks (live games don't send deck order) and the opponent's hand."""
    h = set()
    for q, pl in enumerate(g.players):
        h.update(pl.deck)
        if q != me:
            h.update(pl.hand)
    return h


def _where(g, uids):
    """Where each card is: (player, zone, index from the top, index from the bottom)."""
    pos = {}
    for q, pl in enumerate(g.players):
        for z in ("deck", "hand", "discard", "inkwell", "play"):
            cards = getattr(pl, z, None) or []
            for i, u in enumerate(cards):
                if u in uids:
                    pos[u] = (q, z, i, len(cards) - 1 - i)
    return pos


def _moved(a, b):
    """A card the step touched: it changed zone, or moved within its deck from both ends (a draw above it or a
    card put under it shifts it from one end only, and doesn't show it)."""
    if a is None or b is None or a[:2] != b[:2]:
        return a != b
    return a[2] != b[2] and a[3] != b[3]


def _cost(g, u):
    """What playing card u costs in g right now (discounts included)."""
    c = g.c(u)
    return g.char_cost(c.owner, u, c.d.cost) if c.d.type == "character" else g.other_cost(c.owner, u)


def _issue(kind, step, text):
    return {"kind": kind, "severity": SEVERITY[kind], "step": step, "text": text}


def check_plan(g, pols, me, raw, shown=None, first_legal=None):
    """Play the plan's moves `raw` on a copy of g and return the issues found (see the module doc).
    shown: the plan text the overlay showed for each move (default: what describe() and the game log say)."""
    from lorcana.ai import AFTER_CHAR
    from lorcana.engine import GameOver
    issues = []
    h = g.clone()
    h.policies = pols
    h.logging = True
    hidden = _hidden(g, me)
    start_legal = set(first_legal if first_legal is not None else g.legal_actions())
    is_char = lambda x, a: a[0] in ("play", "shift") and x.c(a[1]).d.type == "character"
    exerted_by = {}           # name -> uid exerted earlier in the plan
    seen_non_info = None      # first step that isn't ink or an information move
    inked_chars = []          # (step, uid) of characters the plan inked
    flagged_ink = set()
    for i, a in enumerate(raw):
        if a[0] == "end":
            break
        legal = h.legal_actions()
        if a not in legal:
            issues.append(_issue("illegal", i, f"'{describe(h, a)}' isn't a legal move here"))
            break
        text = describe(h, a)
        used = [u for u in _uids(a) if u in hidden]
        if used:
            issues.append(_issue("hidden-info", i, f"'{text}' uses a card the plan only guessed (it came from a "
                                                   "hidden deck or hand); the real card is unknown until you see it"))
        if is_char(h, a) and h.name(a[1]) in AFTER_CHAR and not h.players[me].chars_played and \
                any(is_char(h, b) and h.name(b[1]) not in AFTER_CHAR for b in raw[i + 1:] if b[0] != "end"):
            issues.append(_issue("order-after", i, f"'{text}' comes before the other character the plan plays, so "
                                                   "its 'if you played another character this turn' is wasted"))
        elif is_char(h, a) and h.name(a[1]) in AFTER_CHAR and not h.players[me].chars_played:
            room = h.ink_available(me) - _cost(h, a[1])
            setup = [b for b in legal if is_char(h, b) and b[0] == "play" and h.name(b[1]) not in AFTER_CHAR
                     and _cost(h, b[1]) <= room]
            if setup:
                issues.append(_issue("after-alone", i, f"'{text}' is the first character this turn, but "
                                                       f"{h.name(setup[0][1])} fits in the ink before it and would "
                                                       "turn on its 'if you played another character' ability"))
        if info_move(h, a):
            cheaper = a[0] == "play" and _cost(h, a[1]) < _cost(g, a[1])    # an earlier step set it up
            if seen_non_info is not None and a in start_legal and not cheaper:
                issues.append(_issue("info-first", i, f"'{text}' draws or looks at cards but comes after "
                                                      f"'{seen_non_info}'; information first"))
        elif a[0] != "ink" and seen_non_info is None:
            seen_non_info = text
        if a[0] in ("quest", "challenge", "sing"):
            actors = [a[1]] if a[0] != "sing" else list(a[2])
            for u in actors:
                n = h.name(u)
                v = exerted_by.get(n)
                shown_t = shown[i] if shown and i < len(shown) else text
                if v is not None and v != u and "the other" not in shown_t:
                    issues.append(_issue("same-name", i, f"'{shown_t.split('  [')[0]}' uses a second {n} right after "
                                                         "another step exerted the first one; say 'the other'"))
                exerted_by.setdefault(n, u)
        if a[0] == "ink" and h.c(a[1]).d.type == "character":
            inked_chars.append((i, a[1]))
        before = _where(h, hidden)
        in_hand = {h.name(u) for u in h.players[me].hand if u not in hidden}
        n0 = len(h.log_lines)
        try:
            h.do(a)
        except GameOver:
            break
        extra = [l.split(": ", 1)[-1] for l in h.log_lines[n0 + 1:]]
        out_text = shown[i] if shown and i < len(shown) else text + ("  [" + "; ".join(extra) + "]" if extra else "")
        after = _where(h, hidden)
        touched = {u for u in hidden if _moved(before.get(u), after.get(u))}
        own = {h.name(u) for u in _uids(a)}
        # a name we can see in our own hand isn't a leak (Bobby discarding the second Grandmother Willow)
        leaked = sorted({h.name(u) for u in touched if h.name(u) not in own and h.name(u) not in in_hand and
                         h.name(u) in out_text})
        if leaked:
            issues.append(_issue("hidden-info", i, f"step {i + 1} names {len(leaked)} card(s) that a hidden deck or "
                                                   "hand would only show when it happens"))
        if a[0] in ("play", "shift") and h.active == me:
            for k, y in inked_chars:
                c = h.c(y)
                if y not in flagged_ink and h.char_cost(me, y, c.d.cost) < c.d.cost and \
                        h.char_cost(me, y, c.d.cost) <= h.ink_available(me):
                    flagged_ink.add(y)
                    issues.append(_issue("inked-discount", k, f"'Ink {h.name(y)}' puts a character in the inkwell that "
                                                              f"'{text}' makes affordable this turn; ink another card"))
    if not g.players[me].inked and not any(a[0] == "ink" for a in raw) and \
            any(g.c(u).d.inkable for u in g.players[me].hand) and any(a[0] == "ink" for a in start_legal):
        issues.append(_issue("missed-ink", None, "the plan never inks, with an inkable card in hand and no ink yet "
                                                 "this turn"))
    return issues


def check_position(state, use_rust, seed=1):
    """advise() on one position, then check_plan on its suggestion. Returns (advice JSON, issues)."""
    from lorcana import rust
    out = advise(copy.deepcopy(state), seed=seed, use_rust=use_rust, keep_game=True)
    g, pols, raw = out.pop("_game", None), out.pop("_pols", None), out.pop("_plan_raw", None)
    if g is None or raw is None:
        return out, []
    me = state.get("me", 0)
    raw = raw[:len(out.get("plan_actions") or [])]     # only the steps the overlay showed (it may stop early)
    issues = check_plan(g, pols, me, raw, shown=out.get("plan"))
    if (out.get("plan") or [""])[-1].startswith("(then ask again"):
        # the plan stops at a card it can't know yet and plans the rest once you see it: no verdict on inking
        issues = [i for i in issues if i["kind"] != "missed-ink"]
    if out.get("plan_cut"):
        issues.append(_issue("engine-split", len(raw), f"Rust's next move '{out['plan_cut']}' isn't legal in the "
                                                       "Python game, so the shown plan stops early"))
    if use_rust and out.get("engine") == "python" and rust.binary("advise"):
        issues.append(_issue("fallback", 0, "Rust was asked but the Python AI answered (Rust's move didn't map)"))
    return out, issues


# ---------------------------------------------------------------- loading positions

def _decision(state):
    return isinstance(state, dict) and state.get("phase", "main") == "main" and not state.get("prompt") and \
        state.get("active", state.get("me", 0)) == state.get("me", 0) and state.get("players")


def _load_jsonl(path):
    recs = []
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    recs.append(json.loads(line))
                except ValueError:
                    pass
    return recs


def _from_replay(path):
    from .duels import load_replay, replay_steps, to_state
    rep = load_replay(path)
    for k, (_, before, _, _) in enumerate(replay_steps(rep)):
        try:
            st = to_state(before)
        except Exception:
            continue
        yield {"source": f"{os.path.basename(path)}#{k}", "state": st}


def positions(paths):
    """Yield {"source", "state", optional "case"} for every decision point in paths (files or folders)."""
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += sorted(glob.glob(os.path.join(p, "*")))
        elif os.path.exists(p):
            files.append(p)
    for f in files:
        name = os.path.basename(f)
        if f.startswith(CASES) and name.endswith(".json"):
            case = json.load(open(f, encoding="utf-8"))
            st = case.get("state")
            if st is None and case.get("duels"):
                from .duels import to_state
                st = to_state(case["duels"])
            yield {"source": name, "state": st, "case": case}
        elif name.endswith(".jsonl"):
            recs = _load_jsonl(f)
            if any(r.get("spectate") or (r.get("settings") or {}).get("spectate") for r in recs if r.get("type") == "start"):
                continue      # someone else's game: not ours to check
            for k, r in enumerate(recs):
                if r.get("type") in ("advice", None) and _decision(r.get("state")):
                    tag = "flag: " + r["note"][:60] if r.get("note") else r.get("type") or "flag"
                    yield {"source": f"{name}:{k + 1} ({tag})", "state": r["state"]}
        elif name.endswith((".replay.gz", ".replay.json", ".replay")):
            yield from _from_replay(f)


def _key(state):
    return hashlib.sha1(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()


def run(paths, engines=("python", "rust"), limit=None, seed=1, log=None):
    """Check every position; returns a list of {"source", "engine", "best", "plan", "issues", "case"?}."""
    from lorcana import rust
    if "rust" in engines and not rust.binary("advise"):
        engines = tuple(e for e in engines if e != "rust") or ("python",)
    seen, results = set(), []
    for pos in positions(paths):
        st = pos["state"]
        if not _decision(st):
            continue
        key = _key(st)
        if key in seen:
            continue
        seen.add(key)
        if limit and len(seen) > limit:
            break
        for eng in engines:
            try:
                out, issues = check_position(st, eng == "rust", seed=seed)
            except Exception as e:      # a position the sim can't load: report, keep going
                out, issues = {}, [{"kind": "crash", "severity": "error", "step": None, "text": f"{type(e).__name__}: {e}"}]
            r = {"source": pos["source"], "engine": out.get("engine", eng), "asked": eng,
                 "best": (out.get("best") or {}).get("text"), "plan": out.get("plan"), "issues": issues}
            if pos.get("case"):
                r["case"] = {k: pos["case"].get(k) for k in ("name", "pr", "expect_clean", "open_fix")}
            results.append(r)
            if log:
                bad = [i for i in issues if i["severity"] != "note"]
                log(f"{pos['source']} [{eng}] {'ok' if not bad else ', '.join(i['kind'] for i in bad)}")
    return results


def report(results):
    lines = []
    n = len({r["source"] for r in results})
    cnt = {}
    for r in results:
        for i in r["issues"]:
            cnt[(i["severity"], i["kind"])] = cnt.get((i["severity"], i["kind"]), 0) + 1
    lines.append(f"# Overlay replay check: {n} position(s), {len(results)} suggestion(s)")
    lines.append("")
    if cnt:
        for (sev, kind), c in sorted(cnt.items()):
            lines.append(f"- {sev} {kind}: {c}")
    else:
        lines.append("- no issues")
    for r in results:
        if not r["issues"]:
            continue
        lines.append("")
        case = r.get("case") or {}
        head = f"## {r['source']} ({r['engine']}" + (f", asked {r['asked']}" if r["asked"] != r["engine"] else "") + ")"
        if case.get("open_fix"):
            head += f"  - known, fixed by {case['open_fix']}"
        lines.append(head)
        for k, step in enumerate(r["plan"] or []):
            lines.append(f"    {k + 1}. {step}")
        for i in r["issues"]:
            at = f"step {i['step'] + 1}: " if isinstance(i.get("step"), int) else ""
            lines.append(f"- **{i['severity']} {i['kind']}** {at}{i['text']}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="*", help="log files, replays or folders (default: cases + data/ folders)")
    ap.add_argument("--engine", choices=("python", "rust", "both"), default="both")
    ap.add_argument("--max", type=int, default=None, help="at most this many positions")
    ap.add_argument("--cases-only", action="store_true", help="only the regression cases in advisor/replay_cases")
    ap.add_argument("--json", help="also write the results here")
    ap.add_argument("--out", help="write the report here instead of printing it")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)
    paths = [CASES] if args.cases_only else (args.paths or SOURCES)
    engines = ("python", "rust") if args.engine == "both" else (args.engine,)
    res = run(paths, engines, limit=args.max, seed=args.seed, log=lambda s: print(s, file=sys.stderr, flush=True))
    text = report(res)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text + "\n")
    else:
        print(text)
    if args.json:
        json.dump(res, open(args.json, "w", encoding="utf-8"), indent=1)
    # fail on errors, except in regression cases whose fix is still waiting in an open PR
    fails = [r for r in res if any(i["severity"] == "error" for i in r["issues"]) and not (r.get("case") or {}).get("open_fix")]
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
