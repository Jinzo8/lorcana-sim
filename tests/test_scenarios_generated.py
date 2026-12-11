"""Generated scenario tests: one per Core card whose parsed text is only simple templated effects
(draw, lore, damage, banish, exert, bounce). Each plays the card (or quests with it) against a vanilla
opposing character and checks every effect happened. See lorcana/scenario.py: template_cases."""
import pytest

from lorcana.scenario import template_cases, run_template

CASES = template_cases()


def test_there_are_generated_cases():
    assert len(CASES) >= 20


@pytest.mark.parametrize("def_id,event,templates", CASES, ids=[c[0] for c in CASES])
def test_template(def_id, event, templates):
    ok = run_template(def_id, event, templates)
    if ok is None:
        pytest.skip("the card's target filter excludes the vanilla test target")
    assert ok, (def_id, event, templates)
