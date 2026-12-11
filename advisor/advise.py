"""Ask the sim's AI what to do in a live position.

advise(state) -> {"best", "ranking", "plan", "race", "mulligan", "tips", ...}
The best move is exactly what LookaheadPolicy (lorcana/ai.py) would play, so every AI upgrade
merged there shows up in the overlay. The ranking of alternatives is a cheaper re-scoring of the
same candidates, for explanation only.
"""
import os
import re
import time
from collections import Counter

from lorcana.ai import GreedyPolicy, LookaheadPolicy, turns_to_win
from lorcana.decks import DECKS
from lorcana.engine import GameOver

from .state import STANDINS, build_game
from .matchup import matchup_tips
from .thinking import mulligan_thinking, thinking

# more samples than in batch sims: we only need one decision, so accuracy beats speed
DEFAULT_AI = {"top_k": 6, "samples": 6, "all_challenges": True}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAYBOOK = os.path.join(ROOT, "docs", "playbook.md")
PLAYBOOK_HEADINGS = {"porfiry": "## Porfiry (", "porfiry-v1": "## Porfiry v1", "amber-steel-worlds": "## Amber/Steel",
                     "circle-of-life-worlds": "## Circle of Life"}


# the overlay's search bot (LORCANA_ADVISE_BOT overrides it): MOOO + search with the turn planner under it and 100
# rollouts a decision (Hayden, 2026-12-11: the planner orders the turn's plays, e.g. Grandmother Willow before the
# character she discounts; overlay bench vs mooo+search 46/96 against 50/96 for plain mooo+search, paired -4 +- 9), with SEGHER's set-up lines (Hayden, 2026-12-11; results/overlay-lines: +4.2 +- 2.5 over 288 paired
# control-deck games, about the same thinking time)
ADVISE_BOT = "mooo+turnplan+search:sims=100,lines=true"

def _paid(g, u):
    """What playing card u costs now ("N ink", or "free" when a discount such as Grandmother Willow's covers it)."""
    c = g.c(u)
    d = c.d
    n = g.char_cost(c.owner, u, d.cost) if d.type == "character" else g.other_cost(c.owner, u)
    return "free" if n == 0 and d.cost > 0 else f"{n} ink"


def describe(g, a):
    n = g.name
    k = a[0]
    if k == "ink":
        return f"Ink {n(a[1])}"
    if k == "play":
        return f"Play {n(a[1])} ({_paid(g, a[1])})"
    if k == "shift":
        return f"Shift {n(a[1])} onto {n(a[2])}"
    if k == "sing":
        return f"Sing {n(a[1])} with {', '.join(n(s) for s in a[2])}"
    if k == "quest":
        return f"Quest with {_which(g, a[1])} (+{g.lore_value(a[1])} lore)"
    if k == "challenge":
        return f"Challenge {n(a[2])} with {_which(g, a[1])}"
    if k == "boost":
        return f"Boost {n(a[1])}"
    if k == "ability":
        on = f" on {n(a[3])}" if len(a) > 3 else ""
        return f"Use {n(a[1])}: {a[2].replace('_', ' ').upper()}{on}"
    if k == "gen_ability":
        return f"Use {n(a[1])}'s ability"
    if k == "move":
        return f"Move {n(a[1])} to {n(a[2])}"
    if k == "end":
        return "End turn"
    return str(a)


def _which(g, u):
    """The card's name, as "the other <name>" when another copy of it in play is already exerted (two Day Camp
    Judys: one quested, the other challenges)."""
    c = g.c(u)
    other = any(v != u and g.name(v) == g.name(u) and g.c(v).exerted for v in g.players[c.owner].play) \
        if not c.exerted else False
    return ("the other " if other else "") + g.name(u)


def _act_json(g, a, refs):
    out = {"kind": a[0], "text": describe(g, a)}
    cards = [x for x in a[1:] if isinstance(x, int)] if a[0] != "gen_ability" else [a[1]]   # not its ability number
    if a[0] == "sing":
        cards = [a[1]] + list(a[2])
    out["cards"] = [{"id": g.c(u).def_id, "name": g.name(u), "ref": refs.get(u)} for u in cards]
    return out


def nearest_deck(ids, min_overlap=40):
    """The known decklist sharing the most cards with ids (a list of card ids), if close enough."""
    c = Counter(ids)
    best, best_n = None, 0
    for name, d in DECKS.items():
        n = sum((c & Counter(d)).values())
        if n > best_n:
            best, best_n = name, n
    return best if best_n >= min_overlap else None


def guess_opp_deck(seen):
    """A known deck that contains every card we've seen from the opponent (needs 3+ distinct cards)."""
    distinct = set(seen)
    if len(distinct) < 3:
        return None
    for name, d in DECKS.items():
        if distinct <= set(d):
            return name
    return None


def playbook_tips(deck, limit=6):
    head = PLAYBOOK_HEADINGS.get(deck)
    if not head or not os.path.exists(PLAYBOOK):
        return []
    text = open(PLAYBOOK, encoding="utf-8").read()
    i = text.find(head)
    if i < 0:
        return []
    sec = text[i:].split("\n## ", 2)[0]
    tips, cur = [], None
    for line in sec.splitlines()[1:]:
        if line.startswith("- "):
            cur = line[2:].strip()
            tips.append(cur)
        elif cur is not None and line.startswith("  ") and line.strip():
            tips[-1] += " " + line.strip()
        else:
            cur = None
    clean = lambda t: re.sub(r"\*\*|`", "", t)
    return [clean(t) for t in tips[:limit]]


def rank_actions(pol, g, p, actions):
    """Score each candidate with the look-ahead rollout (incl. 'do this, then end the turn')."""
    cands = [a for a in actions if a[0] not in ("end", "ink")]
    scored = sorted(((pol.score_action(g, p, a), i, a) for i, a in enumerate(cands)), reverse=True)
    top = [a for _, _, a in scored[:pol.top_k]]
    if pol.all_challenges:
        top += [a for _, _, a in scored[pol.top_k:] if a[0] == "challenge"]
    if ("end",) in actions:
        top.append(("end",))
    seeds = [pol.rng.random() for _ in range(pol.samples)]
    res = []
    for a in top:
        v = sum(pol.rollout(g, p, a, s) for s in seeds) / len(seeds)
        if getattr(pol, "stop_cont", False) and a[0] != "end":
            v = max(v, sum(pol.rollout(g, p, a, s, cont=False) for s in seeds) / len(seeds))
        res.append((v, a))
    res.sort(key=lambda t: -t[0])
    return res


def _race(g, me):
    o = 1 - me
    t_me, t_op = turns_to_win(g, me), turns_to_win(g, o)
    fmt = lambda t: "now" if t == 0 else f"~{t:.1f} turns"
    lead = "you're ahead in the race" if t_me < t_op - 0.5 else "they're ahead in the race" if t_op < t_me - 0.5 else "the race is close"
    return {"me": round(t_me, 1), "opp": round(t_op, 1),
            "text": f"Lore {g.players[me].lore}-{g.players[o].lore}. At this pace you reach 20 in {fmt(t_me)}, "
                    f"they do in {fmt(t_op)}: {lead}."}


def advise(state, ai=None, plan_steps=12, seed=1, use_rust=True, rust_full=True, keep_game=False):
    """use_rust: the move and plan come from the Rust search. rust_full: the whole answer comes from Rust
    (rust/src/overlay: move text, plan, options, race, thinking, tips, mulligan); this Python code answers only
    when that isn't available (binary missing or stale, LORCANA_ENGINE=python, a mulligan without a learned model)
    or with keep_game. keep_game: also return the sim game the advice was built on and the plan's raw moves under
    "_game", "_pols" and "_plan_raw" (not JSON; for advisor/replay_check.py), so it builds the answer in Python
    around the same Rust moves (rust/parity/advise_full.py checks the two agree)."""
    if use_rust and rust_full and not keep_game:
        from lorcana import rust
        ans = rust.advise({"full": True, "state": state, "bot": os.environ.get("LORCANA_ADVISE_BOT", ADVISE_BOT),
                           "seed": seed, "plan_steps": plan_steps, "root": ROOT,
                           "old_mull": os.environ.get("LORCANA_OLD_MULL") == "1"})
        if ans and ans.get("best"):
            return ans
    t0 = time.time()
    state = dict(state)
    me = state.get("me", 0)
    meps = state["players"][me]
    opp = state["players"][1 - me]
    out = {}

    # which decks: our own from what we can see (duels.ink gives our whole library), theirs by guess
    my_ids = ([c if isinstance(c, str) else c.get("id") for c in meps.get("hand") or []] + list(meps.get("deck") or [])
              + [c.get("id") for c in meps.get("play") or []] + list(meps.get("discard") or []))
    real = state.get("my_deck") if isinstance(state.get("my_deck"), list) else None
    if real:
        # your actual list (duels.ink sends it at game start): it fills your deck; a known list close
        # to it (or the one picked in settings) only names it, for the mulligan model and tips
        my_deck = state.pop("my_deck_name", None) or nearest_deck(real)
        out["my_deck_list"] = len(real)
    else:
        my_deck = state.get("my_deck") if isinstance(state.get("my_deck"), str) else nearest_deck(my_ids)
    if not state.get("my_deck") and my_deck and not meps.get("deck"):
        state["my_deck"] = my_deck
    opp_seen = [c.get("id") for c in opp.get("play") or []] + list(opp.get("discard") or [])
    if not state.get("opp_deck"):
        g_opp = guess_opp_deck(opp_seen)
        if g_opp:
            state["opp_deck"] = g_opp
            out["opp_deck_guess"] = g_opp
    out["my_deck"] = my_deck
    out["opp_deck"] = state.get("opp_deck") if isinstance(state.get("opp_deck"), str) else None
    out["tips"] = playbook_tips(my_deck)

    phase = state.get("phase", "main")
    if phase == "finished":
        out["best"] = {"kind": "done", "text": "Game over"}
        return out
    if phase == "wait":
        out["best"] = {"kind": "wait", "text": "Waiting for the opponent's mulligan"}
        return out
    if state.get("prompt") and phase != "mulligan":
        pr = state["prompt"]
        out["best"] = {"kind": "prompt", "text": "Finish the choice on screen"
                       + (f" ({pr.get('source')})" if pr.get("source") else "")}
        out["prompt"] = pr
        return out

    cfg = dict(DEFAULT_AI, **(ai or {}))
    if phase == "mulligan":
        cfg.setdefault("mull", "model" if state.get("opp_deck") else "model-blind")
    pol = LookaheadPolicy(seed, **cfg)
    od = state.get("opp_deck")
    if isinstance(od, str) and od in DECKS:
        pol.deck_prior = {od: 1.0}   # opponent's deck from settings (or guessed): rollouts refill their hidden cards from it
    else:
        pol.feat.add("peek_deck")    # unknown deck: keep the stand-ins build_game made rather than guess a meta list
    other = GreedyPolicy(seed + 1)
    pols = [pol, other] if me == 0 else [other, pol]
    g, refs, unknown = build_game(state, pols, seed=seed)
    visible = {x if isinstance(x, str) else x.get("id") for ps in state["players"]
               for z in ("hand", "play", "discard") for x in ps.get(z) or []}
    out["unknown_cards"] = sorted(unknown & visible)   # unknown cards still in a library don't matter yet
    out["vanilla_cards"] = sorted(state.get("cards") or {})

    if phase == "mulligan":
        hand = list(g.players[me].hand)
        back, info = _mulligan(pol, g, me, hand, my_deck, state.get("opp_deck"))
        out["mulligan"] = [{"id": g.c(u).def_id, "name": g.name(u), "ref": refs.get(u)} for u in back]
        out["best"] = {"kind": "mulligan",
                       "text": ("Keep all 7" if not back else
                                f"Put back {len(back)}: " + ", ".join(g.name(u) for u in back))}
        out["mulligan_detail"] = _mulligan_detail(g, me, hand, back, info, refs)
        out["thinking"] = mulligan_thinking(g, me, [g.c(u).def_id for u in hand], my_deck, state.get("opp_deck"), info)
        out["matchup_tips"] = matchup_tips(my_deck, state.get("opp_deck"), "mulligan", (info or {}).get("weights"), g, me)
        out["ms"] = int((time.time() - t0) * 1000)
        return out

    weights = _deck_weights(my_deck, state.get("opp_deck"))
    out["matchup_tips"] = matchup_tips(my_deck, state.get("opp_deck"), "main", weights, g, me)
    if g.active != me:
        out["best"] = {"kind": "wait", "text": "Opponent's turn"}
        out["race"] = _race(g, me)
        out["thinking"] = thinking(g, me, my_deck, state.get("opp_deck"), weights, my_turn=False)
        return out

    out["race"] = _race(g, me)
    # A card with no known stats or text is a blind guess: never build the suggestion on playing it.
    # Cards with real stats but unknown abilities ("vanilla") may be played, with a warning.
    blind = lambda h, a: a[0] in ("ink", "play", "shift", "sing") and STANDINS.get(h.c(a[1]).def_id) == "unknown"
    known_only = lambda h, acts: [a for a in acts if not blind(h, a)] or acts
    all_actions = g.legal_actions()
    actions = known_only(g, all_actions)
    rs = _rust_line(state, g, pols, me, plan_steps, seed, all_actions, actions, refs) if use_rust else None
    if rs is not None:
        out.update(rs["out"])
        best, h = rs["best"], rs["after"]
        out["engine"] = "rust"
        out["thinking"] = thinking(g, me, my_deck, state.get("opp_deck"), weights, after=h, ranking=rs["why"], win=True)
    else:
        best, h = _python_line(out, pol, pols, g, me, actions, refs, plan_steps, known_only)
        out["engine"] = "python"
        out["thinking"] = thinking(g, me, my_deck, state.get("opp_deck"), weights, after=h, ranking=out.pop("_why"))
    plan_acts = out["plan_actions"]
    out["warnings"] = _standin_warnings(g, me, plan_acts, all_actions, blind)
    out["confidence"] = "low" if out["warnings"] else "normal"
    out["ms"] = int((time.time() - t0) * 1000)
    if keep_game:
        out["_game"], out["_pols"] = g, pols
    else:
        out.pop("_plan_raw", None)
    return out


REPLAN = "(then ask again once you see the card: the rest of the turn depends on it)"


def _unseen(g, me):
    """The cards nobody at the table has seen: both decks (their order too) and the opponent's hand, less what
    they've shown. The advisor fills these with sampled guesses, so the plan must not present them as fact.
    Our own deck counts as unseen even when a snapshot lists its order: the plan never shows a card before the
    game reveals it."""
    op = g.players[1 - me]
    return (tuple(g.players[0].deck), tuple(g.players[1].deck),
            frozenset(u for u in op.hand if u not in op.known_hand))


def _play_step(h, a, me, text):
    """Play plan step `a` on the plan's game copy and return (step text, stop). The text gets the step's log
    lines (who takes what, what gets banished, ..). When the step draws, reveals or moves a card from a hidden
    zone (Mike Wazowski's FIND A FRIEND, draws, look at the top ..), the card it finds isn't known yet: its name
    is left out and the text says so. `stop` is set when such a card lands on our side (or our own deck
    changes), because the steps after it were chosen around the guess: the caller ends the plan
    there and the overlay plans again once the real card shows up."""
    before = _unseen(h, me)
    hidden = set(before[0]) | set(before[1]) | set(before[2])
    zone = {u: h.c(u).zone for u in hidden}
    n0 = len(h.log_lines)
    h.do(a)
    after = _unseen(h, me)
    moved = {u for u in hidden if h.c(u).zone != zone[u]}   # e.g. their sampled top card revealed into their hand
    # a known card put under a deck isn't news; a hidden card leaving, or the hidden cards' order changing, is
    reordered = [tuple(u for u in after[i] if u in hidden) != before[i] for i in (0, 1)]
    touched = bool(moved) or any(reordered)
    stop = reordered[me] or any(h.c(u).owner == me for u in moved)
    names = {h.name(u) for u in moved}
    extra = []
    for l in h.log_lines[n0 + 1:]:
        line = l.split(": ", 1)[-1].strip()
        if not any(nm in line for nm in names):
            extra.append(line)
    if touched:
        extra.append("what it reveals or draws from a hidden deck is unknown until you see it")
    if extra:
        text += "  [" + "; ".join(extra) + "]"
    return text, stop


def _python_line(out, pol, pols, g, me, actions, refs, plan_steps, known_only):
    """The Python AI's move (LookaheadPolicy, "Optimus"), its rest-of-turn plan and its scored options; fills out
    and returns (best move, game after the plan)."""
    best = pol.choose_action(g, me, actions)        # the real AI decision, with all its upgrades
    best_j = _act_json(g, best, refs)
    out["best"] = {**best_j, "score": None}

    # suggested rest of turn: keep asking the look-ahead AI on a copy of the game, information first
    line = _line(pol, pols, g, me, [best], plan_steps, known_only)
    line = _info_first(g, me, line, lambda pre, must: _line(pol, pols, g, me, pre, plan_steps, known_only, must))
    raw = line[0]
    if raw[0] != best:
        best = raw[0]
        best_j = _act_json(g, best, refs)
        out["best"] = {**best_j, "score": None}
    plan, plan_acts = [], []
    h = g.clone()
    h.policies = pols
    h.logging = True
    try:
        for a in raw:
            plan.append(describe(h, a))
            plan_acts.append(_act_json(h, a, refs))
            if a[0] == "end":
                break
            plan[-1], stop = _play_step(h, a, me, plan[-1])
            if stop:
                plan.append(REPLAN)
                break
    except GameOver:
        plan.append("(wins the game)")
    out["plan"] = plan
    out["plan_actions"] = plan_acts
    out["_plan_raw"] = raw
    out["lore_after_plan"] = [h.players[me].lore, h.players[1 - me].lore]
    # Other options and "why this move": rollout scores of the candidates. The AI always inks first and
    # picks the ink card by a separate rule, so after an ink suggestion score the decision that follows it.
    rg, rbest = g, best
    if best[0] == "ink" and len(raw) > 1:
        rg = g.clone()
        rg.policies = pols
        rg.do(best)
        rbest = raw[1]
    ranked = rank_actions(pol, rg, me, known_only(rg, rg.legal_actions()))
    rbest_t = describe(rg, rbest)
    ranking = [{"score": round(sc, 1), **_act_json(rg, a, refs)} for sc, a in ranked]
    out["ranking"] = [out["best"]] + [r for r in ranking if r["text"] != best_j["text"]]
    by_text = {describe(rg, a): sc for sc, a in ranked}
    why = [(by_text[rbest_t], rbest_t)] if rbest_t in by_text else []
    why += [(sc, describe(rg, a)) for sc, a in ranked if describe(rg, a) != rbest_t][:2 - len(why)]
    if best[0] == "ink":
        why = [("ink", describe(g, best))] + why
    out["_why"] = why
    return best, h


def _line(pol, pols, g, me, prefix, plan_steps, known_only, must=1):
    """Play `prefix`, then keep asking the AI until our turn ends, on a copy: (moves, won, game after). None if one of
    the first `must` prefix moves isn't legal; the prefix moves after those are followed while they stay legal."""
    h = g.clone()
    h.policies = pols
    raw = []
    follow = len(prefix)
    try:
        for k in range(plan_steps):
            if k < follow and prefix[k] not in h.legal_actions():
                if k < must:
                    return None
                follow = k
            if k < follow:
                a = prefix[k]
            else:
                a = pol.choose_action(h, me, known_only(h, h.legal_actions()))
            raw.append(a)
            if a[0] == "end":
                break
            h.do(a)
            if h.active != me:
                break
    except GameOver:
        return raw, True, h
    return raw, False, h


def _outcome(h, me):
    """What a plan leaves for us (lore, ink, our characters, minus theirs), to compare two orders of a turn."""
    return h.players[me].lore, len(h.players[me].inkwell), len(h.chars(me)), -len(h.chars(1 - me))


def _info_first(g, me, line, replan):
    """Information first (Hayden 2026-12-10): a move that draws or looks at cards (lorcana.sanity.info_move: Judy
    Hopps - Uncovering Clues' quest, a draw song, ...) goes to the front of the turn when the plan makes it anyway,
    then the turn's ink (so the ink choice sees what was found), then the rest in the plan's order (the overlay plans
    again after every real move, so from what the card finds). Each change is kept only if the turn ends no worse
    (_outcome); up to two information moves. rust/src/bin/advise.rs info_first does the same for the Rust search."""
    from lorcana.sanity import info_move
    fixed, infos = 0, 0
    while not line[1]:
        raw = line[0]
        want = (lambda a: info_move(g, me, a)) if infos < 2 else (lambda a: a[0] == "ink")
        i = next((i for i in range(fixed, len(raw)) if want(raw[i])), None)
        if i is None:
            if infos < 2:
                infos = 2   # no (more) information moves: on to the ink
                continue
            break
        if i > fixed:
            alt = replan(raw[:fixed] + [raw[i]] + [a for j, a in enumerate(raw) if j >= fixed and j != i], fixed + 1)
            if alt is None or not (alt[1] or _outcome(alt[2], me) >= _outcome(line[2], me)):
                if infos >= 2:
                    break
                infos = 2
                continue
            line = alt
        fixed += 1
        if infos >= 2:
            break   # the ink is placed
        infos += 1
    return line


def _fmt(a):
    """A move as text, the same as Rust's Action::fmt (rust/parity/py_trace.py fmt_action)."""
    if a[0] == "sing":
        return f"sing {a[1]} {','.join(str(x) for x in a[2])}"
    return " ".join(str(x) for x in a)


def _rust_line(state, g, pols, me, plan_steps, seed, all_actions, actions, refs):
    """The move, plan and scored options from the Rust search (rust/src/bin/advise.rs, MOOO + search by default:
    LORCANA_ADVISE_BOT), mapped onto this game's own moves. None when Rust isn't usable or its answer doesn't
    match this position, so the caller falls back to the Python AI."""
    from lorcana import rust
    exclude = [_fmt(a) for a in all_actions if a not in actions]   # cards the sim doesn't know at all
    ans = rust.advise({"state": state, "bot": os.environ.get("LORCANA_ADVISE_BOT", ADVISE_BOT), "seed": seed,
                       "plan_steps": plan_steps, "exclude": exclude})
    if not ans or not ans.get("plan"):
        return None
    by = {_fmt(a): a for a in actions}
    if ans["plan"][0] not in by:
        rust._warn(f"advise: Rust's move {ans['plan'][0]} isn't legal in the Python game; using the Python AI")
        return None
    best = by[ans["plan"][0]]
    plan, plan_acts, games, raw = [], [], [], []
    cut = None
    h = g.clone()
    h.policies = pols
    h.logging = True
    try:
        for t in ans["plan"]:
            legal = {_fmt(a): a for a in h.legal_actions()}
            if t not in legal:
                cut = t
                break   # the copies drifted apart (a random effect): stop the plan here
            a = legal[t]
            raw.append(a)
            games.append(h.clone())
            plan.append(describe(h, a))
            plan_acts.append(_act_json(h, a, refs))
            if a[0] == "end":
                break
            plan[-1], stop = _play_step(h, a, me, plan[-1])
            if stop:
                plan.append(REPLAN)
                break
        else:
            if ans.get("plan_end") == "won":
                plan.append("(wins the game)")
    except GameOver:
        plan.append("(wins the game)")
    out = {"plan": plan, "plan_actions": plan_acts, "_plan_raw": raw, "lore_after_plan": [h.players[me].lore, h.players[1 - me].lore]}
    best_j = _act_json(g, best, refs)
    out["best"] = {**best_j, "score": None}
    # other options: the search's mean rollout win chance for each candidate it played out
    k = ans.get("scored_step", 0)
    rg = games[k] if k < len(games) else None
    ranking = []
    if rg is not None:
        legal = {_fmt(a): a for a in rg.legal_actions()}
        for t, mean, n in sorted(ans.get("scores") or [], key=lambda x: -x[1]):
            if t in legal:
                ranking.append({"score": round(mean * 100, 1), "rollouts": n, **_act_json(rg, legal[t], refs)})
    out["ranking"] = [out["best"]] + [r for r in ranking if r["text"] != best_j["text"]]
    # the move shown first, then the best-scored other one (the pick need not be the top score: the AI's own move
    # stands unless another beats it by the search's margin), as rust/src/overlay/mod.rs
    shown = [r for r in ranking if r["text"] == best_j["text"]][:1]
    shown += [r for r in ranking if r["text"] != best_j["text"]][:2 - len(shown)]
    why = [(r["score"], r["text"]) for r in shown]
    if best[0] == "ink":
        why = [("ink", describe(g, best))] + why
    elif not why:
        from lorcana.sanity import info_move
        if info_move(g, me, best):
            # information first, and the plan stops at what it finds: the search's scores are for a later step
            why = [("info", describe(g, best))]
    out["score_kind"] = "win chance %"
    out["rust_ms"] = ans.get("ms")
    if cut is not None:
        out["plan_cut"] = cut    # Rust's next move that the Python game doesn't allow (the shown plan stops before it)
    return {"out": out, "best": best, "after": h, "why": why}


def _standin_warnings(g, me, plan_acts, all_actions, blind):
    """Plain-language warnings when the suggestion rests on cards the sim only guesses at."""
    warn = []
    held = sorted({g.name(a[1]) for a in all_actions if blind(g, a)})
    if held:
        warn.append(f"You hold {', '.join(held)}, which the sim doesn't know at all. The suggestion doesn't play or ink "
                    "it, so check whether using it is better.")
    used = sorted({c["name"] for a in plan_acts for c in a["cards"] if STANDINS.get(c["id"]) == "vanilla"})
    if used:
        warn.append(f"This line uses {', '.join(used)}: the sim knows its stats but not its abilities, so "
                    "double-check it.")
    theirs = sorted({g.name(u) for u in g.players[1 - me].play if STANDINS.get(g.c(u).def_id)})
    if theirs:
        warn.append(f"Opponent's {', '.join(theirs)} is played as a plain stand-in, so their threats may be "
                    "misjudged.")
    return warn


def _mulligan(pol, g, me, hand, my_deck, opp_deck):
    """Learned per-deck mulligan model (lorcana/mulligan.py) using the nearest known decklist.
    Returns (uids to put back, lorcana.mulligan.explain_bottom output or None for the rule-based fallback)."""
    try:
        from lorcana import mulligan as M
        if my_deck and my_deck in M.load_models():
            opp = opp_deck if isinstance(opp_deck, str) else None
            ids = [g.c(u).def_id for u in hand]
            lib = [g.c(u).def_id for u in g.players[me].deck]
            info = M.explain_bottom(ids, lib, int(g.first == me), my_deck, opp, rng=pol.rng)
            return [hand[i] for i in info["back"]], info
    except Exception:   # model files missing or an unknown card: fall back to the AI's own rule
        pass
    return pol.mulligan(g, me, hand) or [], None


def _deck_weights(my_deck, opp_deck):
    """Per-card weights of the learned opening-hand model (higher = better to have early), or {}."""
    try:
        from lorcana import mulligan as M
        if my_deck and my_deck in M.load_models():
            m = M.HandModel(my_deck, opp_deck if isinstance(opp_deck, str) else None)
            return {n[4:]: w for n, w in zip(m.names, m.w) if n.startswith("has:")}
    except Exception:
        pass
    return {}


def _card_reason(d, keep, delta, weight, first):
    """The numbers behind one card's keep/put-back call."""
    bits = [f"{d.cost}-cost {d.type}" + ("" if d.inkable else ", uninkable")]
    if weight is not None:
        bits.append(f"opening-hand weight {weight:+.2f}")
    if delta is not None:
        bits.append(f"bottom only this: {delta * 100:+.1f}%")
    return "; ".join(bits)


def _mulligan_detail(g, me, hand, back, info, refs=None):
    """Per-card keep/put-back with reasons, and the next-best mulligan choices with win chances.
    Each card carries the page's instance id ("ref"), so the overlay can badge that card on screen,
    and "delta": the win-chance change (percentage points) from putting back only that card."""
    first = g.first == me
    weights = (info or {}).get("weights") or {}
    solo = (info or {}).get("solo")
    cards = []
    for i, u in enumerate(hand):
        c = g.c(u)
        keep = u not in back
        delta = solo[i] if solo else None
        cards.append({"id": c.def_id, "name": g.name(u), "keep": keep, "ref": (refs or {}).get(u),
                      "delta": None if delta is None else round(delta * 100, 1),
                      "reason": _card_reason(c.d, keep, delta, weights.get(c.def_id), first)})
    out = {"cards": cards, "going_first": first, "source": "learned model" if info else "simple rule"}
    if info:
        out["keep_all_pct"] = round(info["keep_prob"] * 100, 1)
        opts = []
        for o in info["options"]:
            names = [g.name(hand[i]) for i in o["back"]]
            opts.append({"text": "Keep all 7" if not names else f"Put back {len(names)}: " + ", ".join(names),
                         "pct": round(o["prob"] * 100, 1)})
        out["options"] = opts
    return out
