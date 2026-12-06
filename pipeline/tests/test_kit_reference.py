"""The reference answers of the kit math are what the browser's own code answers (``tests-js/kit-reference.mjs``), and they cover what the kit service is held to.

``fixtures/site/kit-reference.json`` is made by ``kit_reference_fixture.py``: the cases are drawn from fixed seeds over an invented catalog, the answers are the browser's. These tests make it again, fail when the
committed file differs (so that it cannot fall behind the engine or the exporter), and check that the cases are the ones the kit service has to be right about: seven trios, every reason a place is left out, every
kind of buff set, changed weights, reincarnations, the marker of the Bow setup, a search that runs out of calls and the orders of motes at each of their ends and with a run of more than one mote.
"""

from __future__ import annotations

import json
import os
import shutil
from collections import Counter
from pathlib import Path

import pytest
from kit_reference_fixture import BUFF_KEYS, FIXTURE, TRIOS, text

REPO = Path(__file__).resolve().parents[2]


def need_node() -> None:
    if shutil.which("node") is None:
        message = "Node is needed to make the answers of the browser"
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail(message)
        pytest.skip(message)


@pytest.fixture(scope="module")
def committed():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_the_committed_reference_is_what_the_browsers_code_answers_for_the_cases():
    need_node()
    assert FIXTURE.is_file(), "fixtures/site/kit-reference.json is missing; run pipeline/tests/kit_reference_fixture.py"
    assert FIXTURE.read_text(encoding="utf-8") == text(), "fixtures/site/kit-reference.json is stale; run pipeline/tests/kit_reference_fixture.py"


def test_the_cases_are_many_and_over_seven_trios(committed):
    cases = committed["cases"]
    assert len(cases) >= 100
    assert {case["trio"] for case in cases} == set(TRIOS)
    assert {case["ask"] for case in cases} == {"value", "best_buffs", "rates", "motes"}
    assert {case["world"] for case in cases} == {"plain", "procs"}
    assert len({case["name"] for case in cases}) == len(cases), "a case has a name of its own"


def test_every_reason_that_a_place_is_left_out_is_in_the_cases(committed):
    reasons = Counter(left["reason"] for case in committed["cases"] if case["ask"] == "value" for left in case["browser"]["left"])
    assert set(reasons) == {"unknown", "slot", "class", "race", "deity", "hands", "lore"}


def test_every_kind_of_buff_set_is_valued_with_and_without_the_haste_of_the_spells(committed):
    seen = {case["view"]["buffs"] for case in committed["cases"] if case["ask"] == "value"}
    assert seen == set(BUFF_KEYS)


def test_the_cases_have_weights_reincarnations_the_bow_marker_and_searches_that_run_out(committed):
    cases = committed["cases"]
    assert any(case["weights"] is not None and case["ask"] == "rates" for case in cases)
    assert any(case["weights"] is not None and case["ask"] == "best_buffs" for case in cases)
    assert {case["view"]["reincarnations"] for case in cases} >= {0, 10, 49}
    marked = [case for case in cases if case["madeFor"] == "ranged"]
    assert {bool(case["browser"].get("named")) for case in marked} == {True, False}, "the marker is accepted in some cases and ignored in others"
    assert {case["browser"]["exact"] for case in cases if case["ask"] in ("value", "best_buffs", "rates")} == {True, False}
    assert any(case["ask"] == "rates" and case["browser"]["rates"] is None for case in cases), "a kit that has no item to carry the point"


def test_the_orders_of_motes_end_in_every_way_and_include_a_run_of_more_than_one(committed):
    orders = [case["browser"] for case in committed["cases"] if case["ask"] == "motes"]
    assert {order["ending"] for order in orders} == {"top", "motes", "no-gain"}
    assert any(step["motes"] > 1 for order in orders for step in order["steps"]), "a run of more than one mote"


def test_a_search_that_runs_out_of_its_calls_by_itself_is_in_the_cases_for_every_answer_that_has_one(committed):
    """On an ordinary view (a Human shield build of the trio of a Cleric under the raid buffs) the search runs out of its 6,000 calls with no limit given: the browser's answer says so, and so must Python's."""
    natural = [case for case in committed["cases"] if case["name"].startswith("the search runs out of its calls by itself")]
    assert all(case["searchLimit"] is None and case["browser"]["exact"] is False for case in natural), "no limit is given, and the answer says it is not the best there is"
    assert {case["ask"] for case in natural} == {"value", "best_buffs", "rates", "motes"}
    assert sum(case["ask"] == "value" for case in natural) >= 3 and {case["trio"] for case in natural} == {"clr-shd-shm"}
    assert all(case["browser"]["evaluations"] == 6000 for case in natural if case["ask"] == "value")
    assert {len(case["kit"]) - case["kit"].count(None) for case in natural if case["ask"] == "value"} == {0, 2, 19}, "a whole kit, two items and an empty kit"


def test_every_reason_has_several_cases_and_one_kit_has_all_seven_at_once(committed):
    values = [case for case in committed["cases"] if case["ask"] == "value"]
    reasons = Counter(left["reason"] for case in values for left in case["browser"]["left"])
    assert all(reasons[name] >= 7 for name in ("unknown", "slot", "class", "race", "deity", "hands", "lore")), reasons
    assert any({left["reason"] for left in case["browser"]["left"]} >= {"unknown", "slot", "class", "race", "deity", "hands", "lore"} for case in values)
    assert any(left["reason"] == "slot" for case in values for left in case["browser"]["left"] if case["name"].endswith("slot and unknown")) and any(
        {left["reason"] for left in case["browser"]["left"]} == {"slot", "unknown"} for case in values
    ), "a place that does not fit beside an item the table has not"


def test_the_cases_have_tiers_between_the_ones_the_kits_use_the_views_of_a_monk_and_a_haste_tie(committed):
    cases = committed["cases"]
    tiers = {int(ident.rsplit("@", 1)[1]) for case in cases for ident in case["kit"] if ident is not None}
    assert tiers == set(range(11))
    assert {case["trio"] for case in cases if "Monk" in case["name"]} >= {"pal-mnk-ber", "war-mnk-rog", "pal-rng-mnk"}
    assert any("two hoops of haste that tie" in case["name"] for case in cases) and any(case["searchLimit"] == 33 for case in cases)
    assert any(case["ask"] == "motes" and case["view"]["buffs"] == "raid" and case["trio"] == "pal-mnk-ber" for case in cases)
