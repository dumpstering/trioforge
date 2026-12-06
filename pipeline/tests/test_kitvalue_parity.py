"""Python's value of a kit is the browser's, case for case.

Every case of ``fixtures/site/kit-reference.json`` (made by the browser's own code, ``tests-js/kit-reference.mjs``) is answered by ``trioforge.kitvalue`` and ``trioforge.motes`` over the same invented catalog, and
the two answers are compared as documents: the exact value as a reduced ``p/q``, the buffs, the setup, the haste, the places left out and why, the calls the search made, the rates and every step of an order of motes.
The kits of ``fixtures/site/kit-values.json`` (Python's own reference, each kit the best arrangement of its items) are valued as that fixture says as well.
"""

from __future__ import annotations

import json

import pytest
from kit_reference_fixture import FIXTURE
from kit_world import KitWorld, answer_of

from trioforge.kitvalue import value_kit
from trioforge.model.items import SLOT_INSTANCES

CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return KitWorld(tmp_path_factory.mktemp("kit-world"))


@pytest.mark.parametrize("case", CASES, ids=[f"{number:03d} {case['ask']} {case['name'][:60]}" for number, case in enumerate(CASES)])
def test_python_answers_what_the_browser_answers(world, case):
    assert answer_of(world, case) == case["browser"]


def test_the_kits_of_the_fixture_of_kit_values_are_worth_what_it_says(world):
    from engine_fixture import KIT_VALUES

    shared = json.loads(KIT_VALUES.read_text(encoding="utf-8"))
    assert len(shared["values"]) >= 60
    for row in shared["values"]:
        kit = shared["kits"][row["kit"]]
        ctx = world.context(shared["trio"])
        profile = ctx.view_profile(kit["race"], row["role"], row["buffs"], kit["evidence"], None, deity=kit["deity"])
        places = [(at, world.item(ident)) for at, ident in enumerate(kit["kit"]) if ident is not None]
        found = value_kit(profile, ctx.buffsets[row["buffs"]], places)
        assert f"{found.F.numerator}/{found.F.denominator}" == row["F"], (kit["name"], row["role"], row["buffs"])
        assert (found.setup, found.haste_assumed, found.exact, found.left) == (kit["setup"], row["hasteAssumed"], True, ()), (kit["name"], row["role"], row["buffs"])
        assert found.counted == sum(ident is not None for ident in kit["kit"]) and len(kit["kit"]) == len(SLOT_INSTANCES)
