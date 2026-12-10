"""Honest card coverage (roadmap step 3): what the sim really understands about each Core card.

`generic.card_status` says "full" as soon as no ability line is left unparsed once the hand-written CUSTOM
replacements are spliced in. That measures "parsed without error", not "does what the card says". This module
reports four levels per card, each stricter than the last is not:

    parser      the text parser alone (lorcana/textparse.py) reads every ability line, with no dropped sentence
                ("If ... / Otherwise ..." riders it skips mark the ability partial)
    override    the parser plus the hand-written CUSTOM replacements cover every line, with no partial ability and
                no handler that does nothing (a `("py", fn)` whose fn is a no-op, as Sulley's FEARSOME GLARE was)
    structured  covered at the override level by structured effects only: no opaque Python handler (`("py", fn)`,
                a `("fn", ...)` condition) and not hand-written in abilities.py. Only these can be inspected by a bot
    verified    a test in tests/ names the card's id (an upper bound on "has a scenario test": a test that merely
                uses the card as filler counts too)

Vanilla cards (keywords only) are counted apart: keywords always work.
"""
import functools
import os
import re

from .cards import CARDS, LEGACY

LEVELS = ("parser", "override", "structured", "verified")
_TESTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests")


def core_defs():
    """Every Core card definition once (other printings share one CardDef)."""
    return sorted((d for d in {id(d): d for d in CARDS.values()}.values() if d.id not in LEGACY),
                  key=lambda d: tuple(int(x) if x.isdigit() else 0 for x in d.id.split("-")))


def _is_noop(fn):
    code = getattr(fn, "__code__", None)
    if code is None:
        return False
    # a body that only returns None: no names used, no calls, no constants other than None
    return not code.co_names and set(code.co_consts) <= {None} and len(code.co_code) <= 8


def _walk_effects(effects):
    for e in effects or ():
        if not isinstance(e, tuple) or not e:
            continue
        yield e
        for x in e[1:]:
            if isinstance(x, list) and x and all(isinstance(y, tuple) for y in x):
                yield from _walk_effects(x)
            elif isinstance(x, list) and x and all(isinstance(y, list) for y in x):   # choose: list of modes
                for m in x:
                    yield from _walk_effects(m)


def _walk_cond(c):
    if isinstance(c, tuple) and c:
        yield c
        for x in c[1:]:
            if isinstance(x, tuple):
                yield from _walk_cond(x)


def ability_flags(a):
    """(opaque, noop, partial) for one Ability."""
    opaque = noop = False
    for e in _walk_effects(a.effects):
        if e[0] == "py":
            opaque = True
            noop = noop or _is_noop(e[1])
        elif e[0] in ("aura", "static") and any(callable(x) for x in e[1:]):
            opaque = True
    for c in _walk_cond(a.cond):
        if c[0] == "fn":
            opaque = True
    return opaque, noop, bool(a.partial)


@functools.lru_cache(maxsize=1)
def generated_ids():
    """Cards covered by a passing generated scenario test (tests/test_scenarios_generated.py)."""
    from .scenario import template_cases, run_template
    return {d for d, ev, ts in template_cases() if run_template(d, ev, ts)}


def tested_ids():
    """Card ids named in a string literal anywhere in tests/."""
    ids = set()
    pat = re.compile(r"""["'](\d{1,2}-\d{1,3})["']""")
    for root, _, files in os.walk(_TESTS):
        for f in files:
            if f.endswith(".py"):
                with open(os.path.join(root, f), encoding="utf-8") as fh:
                    ids.update(pat.findall(fh.read()))
    from .cards import canon
    ids.update(generated_ids())
    out = set()
    for x in ids:
        try:
            out.add(canon(x))
        except Exception:
            pass
    return out


def card_levels(def_id):
    """{level: bool} for one card, plus "vanilla", "handwritten", "problems" (why it misses a level)."""
    from .textparse import parse_card
    from .generic import abil
    d = CARDS[def_id]
    out = {"vanilla": not d.abilities, "handwritten": bool(d.handwritten), "problems": []}
    if not d.abilities:
        for lv in LEVELS:
            out[lv] = True
        return out
    probs = out["problems"]
    if d.handwritten:
        out["parser"] = False
        out["override"] = True
        out["structured"] = False
        probs.append("hand-written in abilities.py")
    else:
        ab, bad = parse_card(d)
        part = [a.text for a in ab if a.partial]
        out["parser"] = bool(ab) and not bad and not part
        if bad:
            probs += [f"unparsed: {x}" for x in bad]
        if part:
            probs += [f"rider dropped: {x}" for x in part]
        a = abil(def_id)
        if a is None:
            out["override"] = out["structured"] = False
            probs.append("no ability implemented")
        else:
            every = [x for t in a.by_trigger.values() for x in t] + list(a.activated)
            # statics are kept as effect tuples; the Ability objects they came from are not, so check the tuples
            static_opaque = any(any(callable(y) for y in e[1:]) or e[0] == "py" for e in a.statics)
            flags = [ability_flags(x) for x in every]
            unparsed = list(a.unparsed)
            partial = [x.text for x in every if x.partial]
            noop = [x.text for x, f in zip(every, flags) if f[1]]
            out["override"] = not unparsed and not partial and not noop
            out["structured"] = out["override"] and not any(f[0] for f in flags) and not static_opaque
            if noop:
                probs += [f"handler does nothing: {x[:60]}" for x in noop]
            if out["override"] and not out["structured"]:
                probs.append("opaque Python handler")
    out["verified"] = out["override"] and canon_in_tests(def_id)
    return out


def canon_in_tests(def_id):
    return def_id in tested_ids()


def summary(defs=None):
    """Counts over Core cards with ability text: {level: n}, the total, and vanilla cards."""
    defs = defs if defs is not None else core_defs()
    n = vanilla = 0
    counts = {lv: 0 for lv in LEVELS}
    for d in defs:
        lv = card_levels(d.id)
        if lv["vanilla"]:
            vanilla += 1
            continue
        n += 1
        for k in LEVELS:
            counts[k] += bool(lv[k])
    return counts, n, vanilla


def snapshot(defs=None):
    """{def_id: highest level reached} for the regression check (tests/test_coverage.py)."""
    defs = defs if defs is not None else core_defs()
    out = {}
    for d in defs:
        lv = card_levels(d.id)
        if lv["vanilla"]:
            continue
        out[d.id] = [k for k in LEVELS if lv[k]]
    return out
