"""Play best-of-3 matches between many deck pairings and save per-game details as JSON lines.

Match rules: game 1 first player by coin flip; in games 2 and 3 the loser of the previous game chooses to go
first or second (tournament rules; P9): the loser picks by the going-first edge of its deck against the deck it
believes it faces (lorcana/data/play_draw.json from tools/meta.py; going first when there is no data).
--loser-first restores the old rule (the loser always goes first).

Tournament mode (P10), --swiss or --single-elim: the round has a clock, counted in turns (--round-turns, all
games of the match together). When it runs out, the current turn finishes (turn 0) and 5 more turns are played.
Swiss: a game still unfinished is a draw, and the match goes to whoever leads in games (1-0-1), else a draw;
match points 3 / 1 / 0. Single elimination: a player ahead in games wins at time; if level, after the 5 turns
the higher lore wins (ties play on). Both AIs know the match score and the turns left (LookaheadPolicy.match_ctx):
behind or out of time -> play for variance, ahead with the round ending -> play safe.
Both sides use the strongest look-ahead AI settings found so far.

Usage:
    python match.py --plan default --out results/bo3/bo3-100.jsonl
    python match.py --pairs porfiry:circle-of-life-worlds --matches 20 --out results/bo3/x.jsonl
    python match.py --random-pairs 200 --out results/bo3/random.jsonl

--random-pairs N: N matches, each between two different decks drawn at random from DECKS (seeded by --seed),
so the matchup changes every match. Games inside one Bo3 keep the same two decks, as in a real match.
"""
import argparse
import json
import multiprocessing as mp
import os
import random
import time

from lorcana.ai import LookaheadPolicy
from lorcana.decks import DECKS, validate
from lorcana.engine import Game
from lorcana.opponent import update_prior

LOSER_FIRST = False   # True: the old rule, the loser of a game always goes first in the next one
MODE = "bo3"          # "bo3" (no clock) | "swiss" | "single-elim"
ROUND_TURNS = 60      # clock for tournament modes, in turns across the whole match
EXTRA_TURNS = 5       # turns played after time is called (after the current turn, "turn 0")
MEMORY = True   # players remember the opponent's deck from earlier games of the match (--no-memory turns off)

BASE_KW = {"all_challenges": True, "top_k": 6, "samples": 4, "feat": "all"}
DECK_KW = {"circle-of-life-worlds": {"w": {"race": 5.5}}}   # tuned in the Circle of Life thread


def kw_for(deck):
    kw = dict(BASE_KW)
    for k, v in DECK_KW.get(deck, {}).items():
        kw[k] = dict(kw.get(k) or {}, **v) if k == "w" else v
    return kw


def default_plan():
    """100 matches: Porfiry vs every other deck x10 (50), every other pairing x5 (50)."""
    others = [d for d in DECKS if d != "porfiry"]
    plan = [("porfiry", o) for o in others for _ in range(10)]
    for i, a in enumerate(others):
        for b in others[i + 1:]:
            plan += [(a, b)] * 5
    return plan


def play_game(deck_a, deck_b, first, seed, priors=None, match=None):
    """One game. match: {"wins": [a, b], "turns_used": n} for the clock and the match-aware AI (P10)."""
    from lorcana.engine import GameOver
    pols = [LookaheadPolicy(seed * 31 + 1, **kw_for(deck_a)), LookaheadPolicy(seed * 31 + 2, **kw_for(deck_b))]
    if priors is not None:
        for p in (0, 1):
            pols[p].deck_prior = priors[p]
    g = Game([DECKS[deck_a], DECKS[deck_b]], pols, seed=seed, first=first)
    g.track = {}
    clock = MODE != "bo3" and match is not None
    timed_out = False
    used = match["turns_used"] if match else 0
    for p in (0, 1):
        pols[p].match_ctx = None if match is None else {
            "my_wins": match["wins"][p], "opp_wins": match["wins"][1 - p], "need": 2,
            "time_left": (ROUND_TURNS - used) if clock else None, "swiss": MODE == "swiss"}
    w = None
    try:
        g.setup()
        extra = None
        while not g.ended:
            if clock:
                left = ROUND_TURNS - used - g.turn
                if extra is None and left <= 0:
                    extra = EXTRA_TURNS + 1   # the turn in progress when time is called is turn 0
                    timed_out = True
                if extra is not None:
                    if extra == 0:
                        break
                    extra -= 1
                    left = 0
                for p in (0, 1):
                    pols[p].match_ctx["time_left"] = max(0, left) if extra is None else 0
            g.take_turn()
    except GameOver:
        pass
    w = g.winner
    if clock and not g.ended:
        if MODE == "single-elim" and match["wins"][0] == match["wins"][1]:
            # level in games: higher lore wins after the extra turns; ties play on to a winner
            try:
                while g.players[0].lore == g.players[1].lore and not g.ended:
                    g.take_turn()
            except GameOver:
                pass
            w = g.winner if g.ended else (0 if g.players[0].lore > g.players[1].lore else 1)
        else:
            w = None   # unfinished game: a draw
    if priors is not None:
        for p in (0, 1):
            priors[p] = update_prior(g, p, DECKS, priors[p])
    t = g.track
    return {
        "first": first, "winner": w, "turns": g.turn, "seed": seed, "timed_out": timed_out,
        "lore": [g.players[0].lore, g.players[1].lore],
        "turns_taken": [g.players[0].turns_taken, g.players[1].turns_taken],
        "missed_ink": [g.players[0].missed_ink, g.players[1].missed_ink],
        "ink": [len(g.players[0].inkwell), len(g.players[1].inkwell)],
        "deck_out": [len(g.players[0].deck) == 0, len(g.players[1].deck) == 0],
        "mulligan": t.get("mulligan", [0, 0]),
        "opening": t.get("opening", [[], []]),
        "plays": t.get("plays", [[], []]),
        "quest_lore": t.get("quest_lore", [{}, {}]),
    }


def choose_first(loser, decks, priors):
    """P9: the loser of the last game picks play or draw. Returns who goes first."""
    if LOSER_FIRST:
        return loser
    from lorcana.strategy import play_or_draw
    me, opp = decks[loser], decks[1 - loser]
    belief = priors[loser] if priors is not None and priors[loser] else {opp: 1.0}
    return loser if play_or_draw(me, belief) == "play" else 1 - loser


def play_match(args):
    mid, deck_a, deck_b, seed = args
    rng = random.Random(seed)
    first = rng.randrange(2)
    wins = [0, 0]
    games = []
    priors = [None, None] if MEMORY else None
    used, draws, timed = 0, 0, False
    while max(wins) < 2:
        if MODE != "bo3" and (timed or used >= ROUND_TURNS):
            break
        r = play_game(deck_a, deck_b, first, seed * 10 + len(games), priors,
                      {"wins": list(wins), "turns_used": used})
        games.append(r)
        used += r["turns"]
        timed = timed or r.get("timed_out", False)
        w = r["winner"]
        if w is None:
            if MODE == "bo3":
                continue          # draw (rare, turn cap): replay with the same first player
            draws += 1
            continue
        wins[w] += 1
        first = choose_first(1 - w, (deck_a, deck_b), priors)
    if wins[0] == wins[1]:
        winner = None
    else:
        winner = 0 if wins[0] > wins[1] else 1
    points = [1, 1] if winner is None else [3 if winner == 0 else 0, 3 if winner == 1 else 0]
    return {"match": mid, "deck_a": deck_a, "deck_b": deck_b, "seed": seed, "mode": MODE,
            "winner": winner, "score": wins, "draws": draws, "match_points": points, "games": games}


def _init(memory, loser_first, mode, round_turns):
    """Pool workers on Windows/macOS start fresh, so the options are handed over here."""
    global MEMORY, LOSER_FIRST, MODE, ROUND_TURNS
    MEMORY, LOSER_FIRST, MODE, ROUND_TURNS = memory, loser_first, mode, round_turns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="default")
    ap.add_argument("--pairs", default=None, help="comma list deckA:deckB (overrides --plan)")
    ap.add_argument("--random-pairs", type=int, default=0, help="N matches, each a random pairing of 2 decks")
    ap.add_argument("--matches", type=int, default=10, help="matches per pair with --pairs")
    ap.add_argument("--repeat", type=int, default=1, help="repeat the plan N times (bigger follow-up runs)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-memory", action="store_true", help="players forget the opponent's deck between games")
    ap.add_argument("--learned", action="store_true", help="use the learned win-probability eval")
    ap.add_argument("--loser-first", action="store_true", help="old rule: the loser always goes first (no choice)")
    ap.add_argument("--swiss", action="store_true", help="tournament Swiss round: clock, unfinished game = draw, 3/1/0 points")
    ap.add_argument("--single-elim", action="store_true", help="tournament top cut: clock, then lore decides")
    ap.add_argument("--round-turns", type=int, default=60, help="round clock in turns across the match")
    a = ap.parse_args()
    global MEMORY, LOSER_FIRST, MODE, ROUND_TURNS
    MEMORY = not a.no_memory
    LOSER_FIRST = a.loser_first
    MODE = "swiss" if a.swiss else "single-elim" if a.single_elim else "bo3"
    ROUND_TURNS = a.round_turns
    if a.learned:
        BASE_KW["w"] = {"learned": 1}
    if a.random_pairs:
        rng = random.Random(a.seed * 7919 + 17)
        plan = [tuple(rng.sample(list(DECKS), 2)) for _ in range(a.random_pairs)]
    elif a.pairs:
        plan = [tuple(p.split(":")) for p in a.pairs.split(",") for _ in range(a.matches)]
    else:
        plan = default_plan()
    plan = plan * a.repeat
    for d in {d for pair in plan for d in pair}:
        validate(DECKS[d])
    jobs = [(i, x, y, a.seed * 100000 + i) for i, (x, y) in enumerate(plan)]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0 = time.time()
    with open(a.out, "w") as f, mp.Pool(a.procs, _init, (MEMORY, LOSER_FIRST, MODE, ROUND_TURNS)) as pool:
        for k, m in enumerate(pool.imap_unordered(play_match, jobs)):
            f.write(json.dumps(m) + "\n"); f.flush()   # saved as each match finishes
            if (k + 1) % 10 == 0:
                print(f"  {k+1}/{len(jobs)} matches, {time.time()-t0:.0f}s", flush=True)
    print(f"done: {len(jobs)} matches in {time.time()-t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
