"""Draft parser-dialect rewrites for card lines the text parser can't handle, with Claude's help (roadmap step 6).

For each gap line (a Core card line that is unparsed or loses a rider), the tool builds a prompt with:
  - the card and the line,
  - the nearest already-parsed lines (by word overlap) and the effect tuples the parser makes from them,
and asks Claude to rewrite the line as sentences the parser already understands. Each proposal is checked here:
it is parsed with lorcana.textparse.parse_ability, and its typed IR (lorcana.ir) and tags are written next to it.

Nothing is applied automatically. Proposals go to a review file (JSON lines). A person reads each one, and an
accepted line becomes an override plus a scenario test (lorcana/scenario.py), so that the test, not the model,
is what vouches for the card.

  python tools/draft_ir.py --dry-run --limit 3        # print the prompts, no API call, no SDK needed
  python tools/draft_ir.py --limit 20 --out /tmp/ir_drafts.jsonl

Needs `pip install anthropic` and credentials (`ant auth login`, or set ANTHROPIC_API_KEY).
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lorcana import coverage, ir  # noqa: E402
from lorcana.textparse import parse_ability, parse_card, Unparsed  # noqa: E402

MODEL = "claude-opus-5-5"
_WORD = re.compile(r"[a-z']+")

SYSTEM = """You help maintain a rules engine for the Disney Lorcana trading card game.
Its card text parser understands a fixed dialect of English. You are given a card line the parser cannot handle,
and examples of lines it does handle, each with the effect tuples it produces.
Rewrite the line using only phrasings from the examples, keeping the exact game meaning (same trigger, costs,
targets, amounts, durations and optional "may" choices). If the meaning cannot be kept in that dialect, say so.
Answer with JSON only: {"rewrite": "<the rewritten line, or empty>", "lost": "<any meaning the rewrite cannot keep, or empty>"}"""


def _words(s):
    return set(_WORD.findall(s.lower()))


def gap_lines():
    """[(CardDef, line, problem)] for Core cards whose text the parser doesn't fully handle."""
    out = []
    for d in coverage.core_defs():
        if d.handwritten or not d.abilities:
            continue
        ab, bad = parse_card(d)
        out += [(d, ln, "unparsed") for ln in bad]
        out += [(d, a.text, "rider dropped") for a in ab if a.partial]
    return out


def parsed_examples():
    """[(line, words, effects repr)] for every line the parser handles fully."""
    out = []
    for d in coverage.core_defs():
        if d.handwritten or not d.abilities:
            continue
        ab, _ = parse_card(d)
        for a in ab:
            if not a.partial:
                eff = getattr(a, "effects", None) or getattr(a, "effect", None)
                out.append((a.text, _words(a.text), repr(eff)))
    return out


def neighbours(line, examples, k=8):
    w = _words(line)
    scored = sorted(examples, key=lambda e: -len(w & e[1]) / (len(w | e[1]) or 1))
    seen, out = set(), []
    for text, _, eff in scored:
        if text not in seen:
            seen.add(text)
            out.append((text, eff))
        if len(out) == k:
            break
    return out


def prompt(d, line, problem, examples):
    ex = "\n".join(f"- {t}\n  -> {e[:400]}" for t, e in neighbours(line, examples))
    return (f"Card: {d.full_name} ({d.type}, id {d.id})\nLine ({problem}): {line}\n\n"
            f"Lines the parser handles, with their effect tuples:\n{ex}\n")


def check(d, rewrite):
    """Parse a proposed rewrite. Returns (ok, detail) where detail has the IR tags or the error."""
    if not rewrite:
        return False, {"error": "no rewrite"}
    try:
        a = parse_ability(rewrite, d)
    except (Unparsed, KeyError, ValueError, IndexError) as e:
        return False, {"error": f"parser: {e}"}
    if a.partial:
        return False, {"error": "parser dropped part of the rewrite"}
    kind = "activated" if a.cost else "triggered" if a.trigger else "action"
    node = ir.ability(a, kind)
    return True, {"ir": repr(node)[:2000]}


def ask(client, text):
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=4096, system=SYSTEM,
        messages=[{"role": "user", "content": text}],
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    )
    if resp.stop_reason == "refusal":
        return {"rewrite": "", "lost": "model declined"}
    body = "".join(b.text for b in resp.content if b.type == "text").strip()
    m = re.search(r"\{.*\}", body, re.S)
    try:
        return json.loads(m.group(0)) if m else {"rewrite": "", "lost": body[:300]}
    except json.JSONDecodeError:
        return {"rewrite": "", "lost": body[:300]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--card", action="append", help="only these card ids")
    ap.add_argument("--out", default="ir_drafts.jsonl")
    ap.add_argument("--dry-run", action="store_true", help="print prompts only")
    a = ap.parse_args()

    gaps = gap_lines()
    if a.card:
        gaps = [g for g in gaps if g[0].id in a.card]
    gaps = gaps[:a.limit]
    examples = parsed_examples()
    print(f"{len(gaps)} gap lines, {len(examples)} parsed example lines", file=sys.stderr)

    if a.dry_run:
        for d, line, problem in gaps:
            print("=" * 80)
            print(prompt(d, line, problem, examples))
        return

    import anthropic  # only needed for real runs
    client = anthropic.Anthropic()
    ok_n = 0
    with open(a.out, "a", encoding="utf-8") as fh:
        for d, line, problem in gaps:
            ans = ask(client, prompt(d, line, problem, examples))
            ok, detail = check(d, ans.get("rewrite", ""))
            ok_n += ok
            rec = {"id": d.id, "card": d.full_name, "line": line, "problem": problem,
                   "rewrite": ans.get("rewrite", ""), "lost": ans.get("lost", ""), "parses": ok, **detail,
                   "status": "needs review"}
            fh.write(json.dumps(rec) + "\n")
            print(f"{d.id:>7} {'parses' if ok else 'fails '} {line[:70]}", file=sys.stderr)
    print(f"{ok_n}/{len(gaps)} rewrites parse; review {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
