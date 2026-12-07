"""Optimus vs Megatron, swapping decks and play order every game.
Games come in blocks of 4 on one shuffle seed (duplicate format): each AI pilots each deck once on the play
and once on the draw. Deck swaps every game; play order goes play, draw, draw, play for Optimus.
python tools/swap_sim.py --games 2000 --out results/swap/run.jsonl
python tools/swap_sim.py --report results/swap/run.jsonl"""
import argparse, json, math, multiprocessing as mp, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

A = None
DECK_X, DECK_Y = "detectives-worlds", "amber-steel-worlds"
# k -> (Optimus deck is DECK_Y?, Optimus goes first?)
CYCLE = [(0, 1), (1, 0), (0, 0), (1, 1)]


def one(i):
    from lorcana.ai import LookaheadPolicy
    from lorcana.mcts import MCTSPolicy
    from lorcana.decks import DECKS
    from lorcana.engine import Game
    block, k = divmod(i, 4)
    seed = A.seed + block
    swap, opt_first = CYCLE[k]
    opt_deck, meg_deck = (DECK_Y, DECK_X) if swap else (DECK_X, DECK_Y)
    # seat 0 = Optimus, seat 1 = Megatron; AI rollout seeds follow the seat
    pols = [LookaheadPolicy(seed * 13 + 1), MCTSPolicy(seed * 13 + 2)]
    g = Game([DECKS[opt_deck], DECKS[meg_deck]], pols, seed=seed, first=0 if opt_first else 1)
    w = g.play_game()
    return {"i": i, "seed": seed, "optimus_deck": opt_deck, "megatron_deck": meg_deck,
            "first": "optimus" if opt_first else "megatron",
            "winner": {0: "optimus", 1: "megatron", None: None}[w], "turns": g.turn,
            "lore": [g.players[p].lore for p in (0, 1)]}


def ci(w, n):
    if n == 0:
        return "n/a"
    p = w / n
    h = 1.96 * math.sqrt(p * (1 - p) / n)
    return f"{100*p:.1f}% ± {100*h:.1f} ({w}/{n})"


def report(path):
    rs = [json.loads(l) for l in open(path)]
    n = len(rs)
    out = [f"# {n} games, Optimus vs Megatron, {DECK_X} vs {DECK_Y}", ""]
    def wins(f, who):
        sub = [r for r in rs if f(r)]
        return sum(r["winner"] == who(r) for r in sub), len(sub)
    out.append("## By AI")
    for ai in ("optimus", "megatron"):
        out.append(f"- {ai}: {ci(*wins(lambda r: True, lambda r: ai))}")
        out.append(f"  - on the play: {ci(*wins(lambda r: r['first'] == ai, lambda r: ai))}")
        out.append(f"  - on the draw: {ci(*wins(lambda r: r['first'] != ai, lambda r: ai))}")
    out.append("## By deck")
    def deck_winner(r, d):
        return "optimus" if r["optimus_deck"] == d else "megatron"
    def first_deck(r):
        return r["optimus_deck"] if r["first"] == "optimus" else r["megatron_deck"]
    for d in (DECK_X, DECK_Y):
        out.append(f"- {d}: {ci(*wins(lambda r: True, lambda r: deck_winner(r, d)))}")
        out.append(f"  - on the play: {ci(*wins(lambda r: first_deck(r) == d, lambda r: deck_winner(r, d)))}")
        out.append(f"  - on the draw: {ci(*wins(lambda r: first_deck(r) != d, lambda r: deck_winner(r, d)))}")
    out.append("## Player going first")
    out.append(f"- first player wins: {ci(sum(r['winner'] == r['first'] for r in rs), n)}")
    out.append("## Every combination (Optimus win rate)")
    for od in (DECK_X, DECK_Y):
        for fi in ("optimus", "megatron"):
            s = [r for r in rs if r["optimus_deck"] == od and r["first"] == fi]
            out.append(f"- Optimus on {od}, {'Optimus' if fi == 'optimus' else 'Megatron'} first: "
                       f"{ci(sum(r['winner'] == 'optimus' for r in s), len(s))}")
    draws = sum(r["winner"] is None for r in rs)
    out.append(f"\nDraws / turn cap: {draws}. Median game length: {sorted(r['turns'] for r in rs)[n // 2]} turns.")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261208)
    ap.add_argument("--out")
    ap.add_argument("--report")
    A = ap.parse_args()
    if A.report:
        print(report(A.report)); sys.exit()
    os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
    done = set()
    if os.path.exists(A.out):
        done = {json.loads(l)["i"] for l in open(A.out)}
    todo = [i for i in range(A.games) if i not in done]
    with mp.Pool() as p, open(A.out, "a") as f:
        for r in p.imap_unordered(one, todo):
            f.write(json.dumps(r) + "\n"); f.flush()
