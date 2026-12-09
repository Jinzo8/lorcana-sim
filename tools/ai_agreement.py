"""How often does our AI pick the move a human actually made?

Reads the decisions tools/human_games.py wrote (data/human/decisions.jsonl + games.jsonl), rebuilds each position in
the sim, asks the AI for its move and compares it with the human's. Only positions where the mover's own hand is
known are used (the logging player's own moves: replays and own games); a spectated player's hand is hidden, so
the AI would be choosing blind there.

Moves are compared by kind and card (by card id, not instance), so playing either copy of the same card counts as
the same move:
- an ink decision: the AI picks which card to ink (inking is its own rule in the AI, so it is scored apart)
- any other decision: the AI picks among the non-ink moves (play / quest / challenge / ability / move / end turn)

python tools/ai_agreement.py                        # S14 games, 300 positions, look-ahead AI
python tools/ai_agreement.py --limit 1000 --policy greedy
python tools/ai_agreement.py --queue ""             # any format

Writes <out>/ai_agreement.md and <out>/ai_agreement.jsonl (one line per position: human move, AI move, match).
"""
import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from human_games import canon, queue_ok  # noqa: E402

GROUP = {"play": "play", "shift": "play", "sing": "play", "ability": "ability", "gen_ability": "ability"}
SKIP_KINDS = {"mulligan", "boost", "choose_starting_player"}   # pregame choices aren't judged


def group(kind):
    return GROUP.get(kind, kind)


def human_key(action):
    """(kind group, first card, second card) of a logged human move, or None if its cards aren't known."""
    kind = group(action["kind"])
    cards = [canon(c) if c else None for c in action.get("cards") or []]
    if kind == "end":
        return ("end", None, None)
    if not cards or not cards[0]:
        return None
    second = cards[1] if kind in ("challenge", "move") and len(cards) > 1 else None
    if kind in ("challenge", "move") and not second:
        return None
    return (kind, cards[0], second)


def sim_key(g, a):
    kind = group(a[0])
    if kind == "end":
        return ("end", None, None)
    first = canon(g.c(a[1]).def_id) if len(a) > 1 and isinstance(a[1], int) and a[1] in g.cards else None
    second = None
    if kind in ("challenge", "move") and len(a) > 2 and isinstance(a[2], int) and a[2] in g.cards:
        second = canon(g.c(a[2]).def_id)
    return (kind, first, second)


def hand_known(state, seat):
    hand = (state.get("players") or [{}, {}])[seat].get("hand")
    return isinstance(hand, list) and all((x if isinstance(x, str) else (x or {}).get("id")) for x in hand)


def usable(d):
    a, s = d["action"], d.get("state") or {}
    if a["kind"] in SKIP_KINDS or d.get("seat") not in (0, 1):
        return False
    if s.get("phase") not in (None, "main") or s.get("prompt"):
        return False
    if s.get("active") not in (None, d["seat"]) or s.get("me") != d["seat"]:
        return False
    return hand_known(s, d["seat"]) and human_key(a) is not None


def make_policy(name, seed, w=None, ai=None):
    from lorcana.ai import GreedyPolicy, LookaheadPolicy
    if name == "greedy":
        return GreedyPolicy(seed, w=w)
    if name == "human":
        from lorcana.ai import HumanPolicy
        return HumanPolicy(seed, w=w, **(ai or {}))
    if name == "megatron":
        from lorcana.mcts import MCTSPolicy
        return MCTSPolicy(seed, **(ai or {}))
    from advisor.advise import DEFAULT_AI
    pol = LookaheadPolicy(seed, **dict(DEFAULT_AI, w=w, **(ai or {})))
    pol.feat.add("peek_deck")   # the opponent's deck isn't known: keep build_game's stand-ins
    return pol


def judge(d, policy="lookahead", seed=1, w=None, ai=None):
    """{human, ai, match, ...} for one decision, or {"skip": reason}."""
    from advisor.state import build_game
    from lorcana.ai import GreedyPolicy
    from lorcana.engine import GameOver
    state, seat = dict(d["state"]), d["seat"]
    hk = human_key(d["action"])
    pol = make_policy(policy, seed, w, ai)
    other = GreedyPolicy(seed + 1)
    pols = [pol, other] if seat == 0 else [other, pol]
    try:
        g, _, _ = build_game(state, pols, seed=seed)
        g.state_check()
    except GameOver:
        return {"skip": "game already over in the sim"}
    except Exception as e:
        return {"skip": f"build_game failed: {type(e).__name__}"}
    try:
        legal = g.legal_actions()
    except Exception as e:
        return {"skip": f"legal_actions failed: {type(e).__name__}"}
    if hk[0] == "ink":
        options = [a for a in legal if a[0] == "ink"]
    else:
        options = [a for a in legal if a[0] != "ink"]
    keys = {sim_key(g, a) for a in options}
    if hk not in keys:
        return {"skip": "human move not legal in the sim", "human": list(hk)}
    if len(keys) < 2:
        return {"skip": "only one choice"}
    t = time.time()
    try:
        choice = pol.choose_action(g, seat, options)
    except GameOver:
        return {"skip": "game ended inside the AI's search"}
    except Exception as e:
        return {"skip": f"AI crashed: {type(e).__name__}: {e}"}
    ak = sim_key(g, choice)
    return {"human": list(hk), "ai": list(ak), "match": ak == hk, "kind_match": ak[0] == hk[0],
            "choices": len(keys), "ms": int((time.time() - t) * 1000)}


def _name(cid):
    from lorcana.cards import CARDS
    d = CARDS.get(cid) if cid else None
    return d.full_name if d else (cid or "")


def _fmt(k):
    kind, a, b = k
    if kind == "end":
        return "end turn"
    return f"{kind} {_name(a)}" + (f" -> {_name(b)}" if b else "")


def report(rows, args, n_pool, skips):
    L = ["# AI vs human moves", ""]
    judged = [r for r in rows if "match" in r]
    L.append(f"{len(judged)} positions judged ({args.policy} AI{', w=' + args.w if args.w else ''}{', ' + args.ai if args.ai else ''}) out of {n_pool} usable ones"
             f"{' in ' + args.queue + ' games' if args.queue else ''}; sample of {len(rows)}.")
    if skips:
        L.append("Not judged: " + ", ".join(f"{v} {k}" for k, v in skips.most_common()) + ".")
    if not judged:
        return "\n".join(L)
    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "-"
    m = sum(r["match"] for r in judged)
    L += ["", f"**Same move as the human: {m}/{len(judged)} ({pct(m, len(judged))}).** "
          f"Same kind of move: {pct(sum(r['kind_match'] for r in judged), len(judged))}. "
          f"Average choices per position: {sum(r['choices'] for r in judged) / len(judged):.1f}.", ""]
    L += ["## By the human's move", "", "| Human did | Positions | AI agreed | AI did instead (most often) |",
          "| --- | --- | --- | --- |"]
    by = defaultdict(list)
    for r in judged:
        by[r["human"][0]].append(r)
    for k, rs in sorted(by.items(), key=lambda x: -len(x[1])):
        inst = Counter(r["ai"][0] for r in rs if not r["match"])
        L.append(f"| {k} | {len(rs)} | {pct(sum(r['match'] for r in rs), len(rs))} | "
                 + ", ".join(f"{a} {n}" for a, n in inst.most_common(3)) + " |")
    L += ["", "## By turn", "", "| Turns | Positions | AI agreed |", "| --- | --- | --- |"]
    for lo, hi in ((1, 4), (5, 8), (9, 12), (13, 99)):
        rs = [r for r in judged if lo <= (r.get("turn") or 0) <= hi]
        if rs:
            L.append(f"| {lo}-{hi if hi < 99 else '+'} | {len(rs)} | {pct(sum(r['match'] for r in rs), len(rs))} |")
    L += ["", "## Most common disagreements", "", "| Human | AI | Times |", "| --- | --- | --- |"]
    pairs = Counter((tuple(r["human"]), tuple(r["ai"])) for r in judged if not r["match"])
    for (h, a), n in pairs.most_common(15):
        L.append(f"| {_fmt(h)} | {_fmt(a)} | {n} |")
    won = [r for r in judged if r.get("won") is not None]
    if won:
        w = [r for r in won if r["won"]]
        lo = [r for r in won if not r["won"]]
        L += ["", f"Agreement in positions of the eventual winner: {pct(sum(r['match'] for r in w), len(w))} "
              f"(n={len(w)}); of the loser: {pct(sum(r['match'] for r in lo), len(lo))} (n={len(lo)})."]
    ms = [r["ms"] for r in judged]
    L += ["", f"AI time per position: median {sorted(ms)[len(ms) // 2]} ms."]
    return "\n".join(L)


def _judge_job(job):
    i, d, policy, seed, w, ai = job
    return judge(d, policy, seed=seed + i, w=json.loads(w) if w else None, ai=json.loads(ai) if ai else None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/human", help="folder with games.jsonl and decisions.jsonl")
    ap.add_argument("--out", default=None, help="where to write the report (default: --data)")
    ap.add_argument("--queue", default="S14", help="only games whose format starts with this; empty = any")
    ap.add_argument("--limit", type=int, default=300, help="positions to judge (random sample)")
    ap.add_argument("--policy", choices=("lookahead", "greedy", "human", "megatron"), default="lookahead")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--holdout", type=int, default=0,
                    help="only the ~1 in N games that tools/human_ink.py --holdout N left out of its fit")
    ap.add_argument("--policy-holdout", action="store_true",
                    help="only the 10%% of games the human move models (tools/human_policy*.py) hold out of training")
    ap.add_argument("--jobs", type=int, default=1, help="judge positions in parallel")
    ap.add_argument("--kinds", default="", help="only these human move kinds, comma-separated (e.g. ink)")
    ap.add_argument("--ai", default=None, help='look-ahead AI options as JSON, e.g. \'{"human_prior": 1.0}\'')
    ap.add_argument("--w", default=None, help='AI weight overrides as JSON, e.g. \'{"human_ink": 1.0}\'')
    args = ap.parse_args()
    out = args.out or args.data
    games = {}
    with open(os.path.join(args.data, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            games[g["game_id"]] = g
    from human_ink import held_out
    keep = {gid for gid, g in games.items() if queue_ok(g.get("queue"), args.queue)
            and (not args.holdout or held_out(gid, args.holdout))}
    if args.policy_holdout:
        from human_policy import held_out as policy_held_out
        keep = {gid for gid in keep if policy_held_out(gid)}
    kinds = set(filter(None, args.kinds.split(",")))
    pool = []
    with open(os.path.join(args.data, "decisions.jsonl"), encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d["game_id"] in keep and usable(d) and (not kinds or d["action"]["kind"] in kinds):
                pool.append(d)
    rng = random.Random(args.seed)
    sample = rng.sample(pool, min(args.limit, len(pool)))
    print(f"{len(pool)} usable positions in {len(keep)} games; judging {len(sample)}", file=sys.stderr)
    rows, skips = [], Counter()
    t0 = time.time()
    jobs = [(i, d, args.policy, args.seed, args.w, args.ai) for i, d in enumerate(sample)]
    if args.jobs > 1:
        import multiprocessing as mp
        it = mp.Pool(args.jobs).imap(_judge_job, jobs)
    else:
        it = map(_judge_job, jobs)
    for i, (d, r) in enumerate(zip(sample, it)):
        r.update(game_id=d["game_id"], i=d["i"], turn=d.get("turn"), seat=d["seat"], won=d.get("won"))
        if "skip" in r:
            skips[r["skip"]] += 1
        rows.append(r)
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{len(sample)} ({time.time() - t0:.0f} s)", file=sys.stderr)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "ai_agreement.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    md = report(rows, args, len(pool), skips)
    with open(os.path.join(out, "ai_agreement.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
