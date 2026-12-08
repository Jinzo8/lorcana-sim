"""When do real players keep a character home instead of questing, and does our AI do the same?

In Lorcana only exerted characters can be challenged, so questing exposes a character to the opponent's next
turn. For every logged S14 turn end and quest (tools/human_games.py output, both players), this rebuilds the
position in the sim and, for each character that could quest, notes:
- what the player did with it: quested, or still ready at the end of the turn (held back)
- whether it would be threatened once exerted (an opposing character could banish it next turn: lorcana.ai.threatened)
- whether our greedy AI's evaluation prefers questing with it over keeping it home

python tools/hold_back.py --data data/human --queue S14 --limit 3000
python tools/hold_back.py --w '{"threat_ahead": 0.4, "threat_behind": 0.3}'   # the AI with other weights

Writes <data>/hold_back.md.
"""
import argparse
import json
import os
import random
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from human_games import canon, queue_ok  # noqa: E402


def questers(g, p):
    return sorted({a[1] for a in g.legal_actions() if a[0] == "quest"})


def would_be_threatened(g, u):
    from lorcana.ai import threatened
    h = g.clone()
    h.c(u).exerted = True   # c(): copy-on-write, so the position we were given stays as it is
    return threatened(h, u)


def ai_quests(pol, g, p, u):
    """Given only "quest with u" or "end the turn", does the AI quest?"""
    h = g.clone()
    h.policies = g.policies
    return pol.choose_action(h, p, [("quest", u), ("end",)])[0] == "quest"


def make_policy(name, seed, w=None):
    from lorcana.ai import GreedyPolicy, LookaheadPolicy
    if name == "greedy":
        return GreedyPolicy(seed, w=w)
    from advisor.advise import DEFAULT_AI
    pol = LookaheadPolicy(seed, **dict(DEFAULT_AI, w=w))
    pol.feat.add("peek_deck")
    return pol


def examine(d, w=None, seed=1, policy="greedy"):
    """[(card, lore, threatened, human_quested, ai_quests, ahead)] for one end/quest decision."""
    from advisor.state import build_game
    from lorcana.ai import GreedyPolicy
    from lorcana.engine import GameOver
    seat = d["seat"]
    state = dict(d["state"], me=seat)
    pol = make_policy(policy, seed, w)
    pols = [pol, GreedyPolicy(seed + 1)] if seat == 0 else [GreedyPolicy(seed + 1), pol]
    try:
        g, _, _ = build_game(state, pols, seed=seed)
        g.state_check()
        if g.active != seat:
            return []
        us = questers(g, seat)
    except GameOver:
        return []
    except Exception:
        return []
    a = d["action"]
    if a["kind"] == "quest":
        want = canon(a["cards"][0]) if a.get("cards") and a["cards"][0] else None
        us = [u for u in us if canon(g.c(u).def_id) == want][:1]
        quested = True
    else:
        quested = False
    me, op = g.players[seat].lore, g.players[1 - seat].lore
    out = []
    for u in us:
        try:
            out.append((canon(g.c(u).def_id), g.lore_value(u), would_be_threatened(g, u), quested,
                        ai_quests(pol, g, seat, u), me > op))
        except GameOver:
            continue
        except Exception:
            continue
    return out


def _name(cid):
    from lorcana.cards import CARDS
    return CARDS[cid].full_name if cid in CARDS else cid


def report(rows, n_dec, args):
    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "-"
    L = ["# Holding characters back: humans vs our AI", "",
         f"{len(rows)} questable characters in {n_dec} S14 turn ends and quests; {args.policy} AI"
         + (f", weights {args.w}" if args.w else "") + ".",
         "", "| Would be threatened if exerted | Characters | Humans quest | AI quests | Humans hold, AI quests | Humans quest, AI holds |",
         "| --- | --- | --- | --- | --- | --- |"]
    for t in (True, False):
        rs = [r for r in rows if r[2] == t]
        L.append(f"| {'yes' if t else 'no'} | {len(rs)} | {pct(sum(r[3] for r in rs), len(rs))} | "
                 f"{pct(sum(r[4] for r in rs), len(rs))} | {sum(1 for r in rs if not r[3] and r[4])} | "
                 f"{sum(1 for r in rs if r[3] and not r[4])} |")
    agree = sum(r[3] == r[4] for r in rows)
    L += ["", f"Human and AI make the same quest/hold call on {agree}/{len(rows)} ({pct(agree, len(rows))}).", ""]
    L += ["## By lore lead", "", "| Questing player | Threatened | Humans quest | AI quests | n |", "| --- | --- | --- | --- | --- |"]
    for ahead in (True, False):
        for t in (True, False):
            rs = [r for r in rows if r[5] == ahead and r[2] == t]
            L.append(f"| {'ahead' if ahead else 'level or behind'} | {'yes' if t else 'no'} | "
                     f"{pct(sum(r[3] for r in rs), len(rs))} | {pct(sum(r[4] for r in rs), len(rs))} | {len(rs)} |")
    L += ["", "## Cards humans hold back most when the AI would quest", "",
          "| Card | Lore | Held by humans, AI quests | Questable | Humans quest | Threatened share |",
          "| --- | --- | --- | --- | --- | --- |"]
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    worst = sorted(by.items(), key=lambda x: -sum(1 for r in x[1] if not r[3] and r[4]))[:15]
    for c, rs in worst:
        L.append(f"| {_name(c)} | {rs[0][1]} | {sum(1 for r in rs if not r[3] and r[4])} | {len(rs)} | "
                 f"{pct(sum(r[3] for r in rs), len(rs))} | {pct(sum(r[2] for r in rs), len(rs))} |")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/human")
    ap.add_argument("--out", default=None)
    ap.add_argument("--queue", default="S14")
    ap.add_argument("--limit", type=int, default=3000, help="turn-end / quest decisions to examine (random sample)")
    ap.add_argument("--w", default=None, help="AI weight overrides as JSON")
    ap.add_argument("--policy", choices=("greedy", "lookahead"), default="greedy")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    keep = set()
    with open(os.path.join(args.data, "games.jsonl"), encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            if queue_ok(g.get("queue"), args.queue):
                keep.add(g["game_id"])
    pool = []
    with open(os.path.join(args.data, "decisions.jsonl"), encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d["game_id"] not in keep or d.get("seat") not in (0, 1) or d["action"]["kind"] not in ("end", "quest"):
                continue
            s = d.get("state") or {}
            if s.get("phase") not in (None, "main") or s.get("prompt") or s.get("active") not in (None, d["seat"]):
                continue
            pool.append(d)
    rng = random.Random(args.seed)
    sample = rng.sample(pool, min(args.limit, len(pool)))
    print(f"{len(pool)} turn ends / quests; examining {len(sample)}", file=sys.stderr)
    w = json.loads(args.w) if args.w else None
    rows = []
    for i, d in enumerate(sample):
        rows += examine(d, w, seed=args.seed + i, policy=args.policy)
        if (i + 1) % 250 == 0:
            print(f"  {i + 1}/{len(sample)}", file=sys.stderr)
    md = report(rows, len(sample), args)
    out = args.out or args.data
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "hold_back.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
