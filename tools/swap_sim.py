"""Optimus vs Megatron on Detectives vs Amber/Steel, swapping decks and play order every game.
Games come in blocks of 4 on one seed (duplicate format): the decks stay in their seats, so both decks get the
same shuffles in all 4 games, and the AIs move between seats. Each AI pilots each deck once on the play and
once on the draw. Optimus's deck swaps every game; its play order goes play, draw, draw, play.
Rollout seeds follow the seat, so two identical AIs play identical games.

python tools/swap_sim.py --games 500 --out results/swap/run.jsonl                  # resumable
python tools/swap_sim.py --games 500 --first-block 90 --out ...                   # fresh seeds after an earlier run
python tools/swap_sim.py --opt '{"kw": {"extra_turns": 1}}' --games 120 --out ...  # an Optimus variant
python tools/swap_sim.py --report results/swap/run.jsonl"""
import argparse, json, math, multiprocessing as mp, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

A = None
DECK_X, DECK_Y = "detectives-worlds", "amber-steel-worlds"   # seat 0, seat 1, always


def _init(args):
    global A
    A = args   # workers on Windows/macOS start fresh, so the options are handed over here


def make(cfg, seed):
    from h2h_all import AIS, weights
    return AIS[cfg.get("ai", "lookahead")](seed, w=weights(cfg.get("w")), **cfg.get("kw", {}))


def one(i):
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    block, k = divmod(i, 4)
    seed = A.seed + block
    opt_seat, first = k % 2, k // 2
    # (opt deck, who is first) per k: (Det, Optimus), (A/S, Megatron), (Det, Megatron), (A/S, Optimus)
    cfgs = [json.loads(A.opt), json.loads(A.meg)]
    if opt_seat == 1:
        cfgs = cfgs[::-1]
    pols = [make(cfgs[s], seed * 13 + 1 + s) for s in (0, 1)]
    g = Game([DECKS[DECK_X], DECKS[DECK_Y]], pols, seed=seed, first=first)
    w = g.play_game()
    name = {opt_seat: "optimus", 1 - opt_seat: "megatron"}
    decks = (DECK_X, DECK_Y)
    return {"i": i, "block": block, "seed": seed, "optimus_deck": decks[opt_seat], "megatron_deck": decks[1 - opt_seat],
            "first": name[first], "winner": None if w is None else name[w], "turns": g.turn,
            "lore": [g.players[opt_seat].lore, g.players[1 - opt_seat].lore],   # [optimus, megatron]
            "opt": A.opt, "meg": A.meg, "base_seed": A.seed}


def ci(w, n):
    if n == 0:
        return "n/a"
    p = w / n
    h = 1.96 * math.sqrt(p * (1 - p) / n)
    return f"{100*p:.1f}% ± {100*h:.1f} ({w}/{n})"


def paired(blocks, f):
    """Mean of per-block scores and its 95% half-width: shared card luck within a block cancels."""
    xs = [sum(f(r) for r in b) / len(b) for b in blocks]
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else float("nan")
    return f"{100*m:.1f}% ± {100*1.96*sd/math.sqrt(n):.1f} (paired, {n} blocks)"


def load(path):
    rs = []
    for l in open(path):
        try:
            rs.append(json.loads(l))
        except ValueError:
            pass   # a line cut off when a run was stopped
    return rs


def report(path):
    allr = load(path)
    by = defaultdict(list)
    for r in allr:
        by[(r.get("base_seed"), r["seed"], r.get("opt"))].append(r)
    blocks = [b for b in by.values() if len(b) == 4]
    rs = [r for b in blocks for r in b]
    n = len(rs)
    out = [f"# {n} games in {len(blocks)} complete blocks of 4, Optimus vs Megatron, {DECK_X} vs {DECK_Y}"]
    if len(allr) != n:
        out.append(f"({len(allr) - n} games from incomplete blocks left out)")
    out.append("")
    def wins(f, who):
        sub = [r for r in rs if f(r)]
        return sum(r["winner"] == who(r) for r in sub), len(sub)
    out.append("## By AI")
    for ai in ("optimus", "megatron"):
        out.append(f"- {ai}: {ci(*wins(lambda r: True, lambda r: ai))}; {paired(blocks, lambda r: r['winner'] == ai)}")
        out.append(f"  - on the play: {ci(*wins(lambda r: r['first'] == ai, lambda r: ai))}")
        out.append(f"  - on the draw: {ci(*wins(lambda r: r['first'] != ai, lambda r: ai))}")
    out.append("## By deck")
    def deck_winner(r, d):
        return "optimus" if r["optimus_deck"] == d else "megatron"
    def first_deck(r):
        return r["optimus_deck"] if r["first"] == "optimus" else r["megatron_deck"]
    for d in (DECK_X, DECK_Y):
        out.append(f"- {d}: {ci(*wins(lambda r: True, lambda r: deck_winner(r, d)))}; "
                   f"{paired(blocks, lambda r: r['winner'] == deck_winner(r, d))}")
        out.append(f"  - on the play: {ci(*wins(lambda r: first_deck(r) == d, lambda r: deck_winner(r, d)))}")
        out.append(f"  - on the draw: {ci(*wins(lambda r: first_deck(r) != d, lambda r: deck_winner(r, d)))}")
    out.append("## Player going first")
    out.append(f"- first player wins: {ci(sum(r['winner'] == r['first'] for r in rs), n)}; "
               f"{paired(blocks, lambda r: r['winner'] == r['first'])}")
    out.append("## Every combination (Optimus win rate)")
    for od in (DECK_X, DECK_Y):
        for fi in ("optimus", "megatron"):
            s = [r for r in rs if r["optimus_deck"] == od and r["first"] == fi]
            out.append(f"- Optimus on {od}, {'Optimus' if fi == 'optimus' else 'Megatron'} first: "
                       f"{ci(sum(r['winner'] == 'optimus' for r in s), len(s))}")
    draws = sum(r["winner"] is None for r in rs)
    t = sorted(r["turns"] for r in rs)
    out.append(f"\nDraws / turn cap: {draws}. Median game length: {(t[(n - 1) // 2] + t[n // 2]) / 2:g} turns "
               f"(both players' turns counted).")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=2000, help="games to play (a multiple of 4)")
    ap.add_argument("--first-block", type=int, default=0, help="start at this block (seed = --seed + block)")
    ap.add_argument("--seed", type=int, default=20261208)
    ap.add_argument("--opt", default='{"ai": "optimus"}', help="Optimus config (h2h_all.py format)")
    ap.add_argument("--meg", default='{"ai": "megatron"}', help="Megatron config")
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--out")
    ap.add_argument("--report")
    A = ap.parse_args()
    if A.report:
        print(report(A.report)); sys.exit()
    A.opt, A.meg = json.dumps(json.loads(A.opt), sort_keys=True), json.dumps(json.loads(A.meg), sort_keys=True)
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    done = set()
    if os.path.exists(A.out):
        old = load(A.out)
        other = [r for r in old if (r.get("base_seed"), r.get("opt"), r.get("meg")) != (A.seed, A.opt, A.meg)]
        if other:
            sys.exit(f"{A.out} holds {len(other)} games from a different --seed/--opt/--meg; use another --out")
        done = {r["i"] for r in old}
        with open(A.out, "rb+") as f:   # drop a half-written last line before appending
            data = f.read()
            if data and not data.endswith(b"\n"):
                f.truncate(data.rfind(b"\n") + 1)
    start = 4 * A.first_block
    todo = [i for i in range(start, start + A.games) if i not in done]
    print(f"{len(todo)} games to play ({len(done)} already in {A.out})", flush=True)
    with mp.Pool(A.procs, initializer=_init, initargs=(A,)) as p, open(A.out, "a") as f:
        for n, r in enumerate(p.imap_unordered(one, todo), 1):
            f.write(json.dumps(r) + "\n"); f.flush()
            if n % 20 == 0:
                print(f"  {n}/{len(todo)}", flush=True)
