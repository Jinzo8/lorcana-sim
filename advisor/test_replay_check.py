"""Checks for the overlay replay test (advisor/replay_check.py): python -m pytest advisor/test_replay_check.py"""
import json
import os

from .replay_check import CASES, check_plan, check_position, positions
from .state import build_game


def _case(name):
    return json.load(open(os.path.join(CASES, name), encoding="utf-8"))


def _game(state):
    from lorcana.ai import GreedyPolicy
    pols = [GreedyPolicy(1), GreedyPolicy(2)]
    g, _, _ = build_game(json.loads(json.dumps(state)), pols, seed=1)
    return g, pols


def _find(g, kind, name, p=0, zone="hand"):
    for a in g.legal_actions():
        if a[0] == kind and g.name(a[1]) == name and g.c(a[1]).owner == p and g.c(a[1]).zone == zone:
            return a
    raise AssertionError((kind, name, g.legal_actions()))


def _kinds(issues):
    return [i["kind"] for i in issues]


def test_day_camp_judy_order():
    g, pols = _game(_case("pr170-day-camp-judy.json")["state"])
    ink = next(a for a in g.legal_actions() if a[0] == "ink" and g.name(a[1]).startswith("Gaston"))
    h = g.clone()
    h.policies = pols
    h.do(ink)
    judy = _find(h, "play", "Judy Hopps - Day Camp Instructor")
    higgins = _find(h, "play", "Higgins - Undercover Officer")
    assert "order-after" in _kinds(check_plan(g, pols, 0, [ink, judy, higgins, ("end",)]))
    assert "order-after" not in _kinds(check_plan(g, pols, 0, [ink, higgins, judy, ("end",)]))
    # Judy alone, with Higgins still affordable before her: her ability is wasted
    assert "after-alone" in _kinds(check_plan(g, pols, 0, [ink, judy, ("end",)]))
    assert "after-alone" not in _kinds(check_plan(g, pols, 0, [ink, higgins, judy, ("end",)]))


def test_missed_ink_and_illegal():
    g, pols = _game(_case("pr170-day-camp-judy.json")["state"])
    assert _kinds(check_plan(g, pols, 0, [("end",)])) == ["missed-ink"]
    judy = _find(g, "play", "Judy Hopps - Day Camp Instructor")
    bad = check_plan(g, pols, 0, [judy, judy])      # the same card twice
    assert bad[0]["kind"] == "illegal" and bad[0]["step"] == 1


def test_info_first_and_same_name():
    g, pols = _game(_case("pr173-info-first-ink.json")["state"])
    hamm = _find(g, "quest", "Hamm - Piggy Bank", zone="play")
    clues = _find(g, "quest", "Judy Hopps - Uncovering Clues", zone="play")
    assert "info-first" in _kinds(check_plan(g, pols, 0, [hamm, clues]))
    assert "info-first" not in _kinds(check_plan(g, pols, 0, [clues, hamm]))
    judys = [a for a in g.legal_actions() if a[0] == "quest" and g.name(a[1]) == "Judy Hopps - Day Camp Instructor"]
    assert len(judys) == 2
    q2 = ("quest", judys[1][1])
    shown = ["Quest with Judy Hopps - Day Camp Instructor (+1 lore)"] * 2
    assert "same-name" in _kinds(check_plan(g, pols, 0, [judys[0], q2], shown=shown))
    shown[1] = "Quest with the other Judy Hopps - Day Camp Instructor (+1 lore)"
    assert "same-name" not in _kinds(check_plan(g, pols, 0, [judys[0], q2], shown=shown))


def test_draw_shifting_the_deck_is_not_a_reveal():
    """A draw moves every card left in the deck one place up; that shows none of them (real games, 2026-12-11:
    Bobby Zimuruski's draw was flagged because the discarded card shared a name with a deck card)."""
    from .replay_check import _moved
    assert not _moved(("0", "deck", 5, 30), ("0", "deck", 4, 30))      # a card above it was drawn
    assert not _moved(("0", "deck", 5, 30), ("0", "deck", 5, 31))      # a card went under it
    assert _moved(("0", "deck", 0, 35), ("0", "deck", 35, 0))          # looked at and put on the bottom
    assert _moved(("0", "deck", 0, 35), ("0", "hand", 7, 0))


def test_hidden_cards_named_or_played():
    """Mike Wazowski - Heroic Climber reveals the top card of each deck: the plan mustn't name it or play it."""
    g, pols = _game(_case("pr184-mike-reveal.json")["state"])
    me = 0 if g.active == 0 else 1
    for q in (0, 1):
        d = g.players[q].deck
        top = next(u for u in d if g.c(u).d.type == "character" and g.c(u).d.cost <= 2)
        d.remove(top)
        d.insert(0, top)
    taken = g.players[me].deck[0]
    mike = _find(g, "play", "Mike Wazowski - Heroic Climber", p=me)
    issues = check_plan(g, pols, me, [mike])
    assert "hidden-info" in _kinds(issues), issues
    assert "hidden-info" not in _kinds(check_plan(g, pols, me, [mike], shown=["Play Mike Wazowski - Heroic Climber "
                                                                           "(2 ink)  [what it reveals is unknown]"]))
    h = g.clone()
    h.policies = pols
    h.do(mike)
    if h.c(taken).zone == "hand":
        play = next((a for a in h.legal_actions() if a[0] == "play" and a[1] == taken), None)
        if play:
            out = check_plan(g, pols, me, [mike, play], shown=["Play Mike", "Play it"])
            assert [i["step"] for i in out if i["kind"] == "hidden-info"] == [1], out


def test_regression_cases():
    """Cases whose fix is merged must come out clean for the kinds they list; cases waiting on an open PR are
    only run (they show the bug until that PR merges)."""
    from lorcana import rust
    engines = [False] + ([True] if rust.binary("advise") else [])
    for pos in positions([CASES]):
        case = pos["case"]
        for use_rust in engines:
            out, issues = check_position(pos["state"], use_rust)
            assert out.get("plan"), (pos["source"], out)
            if case.get("open_fix"):
                continue
            bad = [i for i in issues if i["kind"] in case.get("expect_clean", [])]
            assert not bad, (pos["source"], use_rust, out["plan"], bad)


def test_log_loading_skips_spectated_games(tmp_path):
    st = _case("pr170-day-camp-judy.json")["state"]
    mine = tmp_path / "mine.jsonl"
    mine.write_text("\n".join(json.dumps(r) for r in [
        {"type": "start", "source": "duels.ink"}, {"type": "snapshot", "state": st},
        {"type": "advice", "state": st, "advice": {}}, {"type": "advice", "state": dict(st, active=1)}]))
    theirs = tmp_path / "theirs.jsonl"
    theirs.write_text("\n".join(json.dumps(r) for r in [
        {"type": "start", "spectate": True}, {"type": "advice", "state": st}]))
    flags = tmp_path / "flags.jsonl"
    flags.write_text(json.dumps({"note": "looks wrong", "state": st}))
    got = list(positions([str(tmp_path)]))
    assert sorted(p["source"].split(":")[0] for p in got) == ["flags.jsonl", "mine.jsonl"], got
