"""The arrow and the quiver in what the browser reads: the bundle of a trio and the profile it reassembles to.

A bundle made under rules that hold the two rules (the live ones) carries the damage of the assumed arrow and the part of a bow's delay that the quiver cuts in its common profile, as plain numbers (the quiver's cut as the decimal it is,
0.15), and the name and key of both with their numbers as exact ``"p/q"`` texts in ``weapon_rules``, which is what the page words its note from. A bundle made under rules that hold neither (the frozen level-50 world) has none of it, so
that every committed bundle is what it was. Every item here is invented but for the numbers.
"""

from __future__ import annotations

import json
from fractions import Fraction as F
from pathlib import Path

import pytest

import frozen
from test_precompute import CATALOG, make_item, weapon
from trioforge.export import browser
from trioforge.model import tables as tables_module
from trioforge.model.profile import make_profile

REPO = Path(__file__).resolve().parents[2]
TRIO = ("PAL", "RNG", "BER")
BOW = make_item("w9101", "Test Bow Alpha", ["RANGE"], classes=["PAL", "RNG"], stats={"DEX": 5}, weapon=weapon("Archery", 12, 40), weight=3.0)


def made(tables, level, spells):
    return browser.bundle(TRIO, level, tables, tables.rules, spells, data_release="data-2026-12-14", catalog=[*CATALOG, BOW])


@pytest.fixture(scope="module")
def live():
    tables = tables_module.load()
    spells = json.loads((REPO / "derived" / "client" / "spells-l55.json").read_text(encoding="utf-8"))
    return made(tables, tables.rules.get("level.current"), spells), tables


@pytest.fixture(scope="module")
def old():
    tables = frozen.tables()
    return made(tables, frozen.LEVEL, json.loads(frozen.spells().read_text(encoding="utf-8")))


def test_a_bundle_made_under_the_live_rules_carries_the_arrow_and_the_quiver_in_its_common_profile(live):
    bundle, _ = live
    assert bundle["profile_common"]["arrow_dmg"] == 12 and bundle["profile_common"]["quiver_cut"] == 0.15
    assert bundle["profile_common"]["arrow_tiers"] == [12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 24, 25]  # (the arrow has the tier of the bow: its damage at +0 to +11)
    names = list(bundle["profile_common"])
    assert names[-3:] == ["arrow_dmg", "arrow_tiers", "quiver_cut"] and names.index("ranged_factor") < names.index("arrow_dmg")


def test_it_names_them_in_the_exact_block_of_the_weapon_rules_from_the_rules(live):
    bundle, tables = live
    rules = bundle["weapon_rules"]
    assert rules["arrow"] == {"item": "w34712", "name": "Shardwing Arrow", "dmg": "12/1", "tier": "bow"}
    assert rules["quiver"] == {"item": "w53148", "name": "Fleeting Quiver", "weight_reduction_pct": "60/1", "delay_cut_per_pct": "1/400", "delay_cut": "3/20"}
    assert browser.unrat(rules["quiver"]["delay_cut"]) == F(60, 400) == F(tables.rules.get("archery.quiver")["weight_reduction_pct"]) * F(tables.rules.get("archery.quiver")["delay_cut_per_pct"])
    assert browser.unrat(rules["arrow"]["dmg"]) == tables.rules.get("archery.arrow")["dmg"]
    assert "arrow" in rules and "quiver" in rules and set(browser.EXACT_BLOCKS) >= {"weapon_rules"}


def test_a_bundle_made_under_the_frozen_rules_has_none_of_it(old):
    assert "arrow_dmg" not in old["profile_common"] and "quiver_cut" not in old["profile_common"]
    assert "arrow" not in old["weapon_rules"] and "quiver" not in old["weapon_rules"]
    assert "quiver" not in json.dumps(old) and "arrow" not in json.dumps(old["profile_common"])


def test_the_parts_of_a_bundle_reassemble_to_the_profile_with_the_arrow_and_the_quiver(live):
    bundle, tables = live
    race = bundle["races"][0]["code"]
    for role in bundle["roles"]:
        for evidence in bundle["evidence_levels"]:
            if not bundle["roles"][role]["setups_by_evidence"][evidence]:
                continue
            assembled = browser.assemble(bundle, race, role, "own", evidence=evidence)
            assert assembled["arrow_dmg"] == 12 and assembled["quiver_cut"] == 0.15 and list(assembled)[-3:] == ["arrow_dmg", "arrow_tiers", "quiver_cut"]
    ranged = browser.assemble(bundle, bundle["races"][0]["code"], "tank", "own")
    profile = make_profile(race, TRIO, tables.rules.get("level.current"), "tank", None, None, tables)
    buffed = {"buff_totals": ranged["buff_totals"], "spell_haste": ranged["spell_haste"]}  # (the part the own buffs give: the profile made above has none, and at 30 places the buffs that cost nothing are always on)
    assert ranged == {**profile.to_dict(), **buffed} or ranged["setups"] != list(profile.setups)  # (the same profile, but for the setups a pool decides)
    assert {key: value for key, value in ranged.items() if key != "setups"} == {key: value for key, value in {**profile.to_dict(), **buffed}.items() if key != "setups"}


def test_the_reassembled_profile_of_a_frozen_bundle_is_what_it_was(old):
    assembled = browser.assemble(old, old["races"][0]["code"], "tank", "own")
    assert "arrow_dmg" not in assembled and "arrow_tiers" not in assembled and "quiver_cut" not in assembled
    assert list(assembled) == ["format", *(name for name in browser._PROFILE_FIELDS if name != "format")]


def test_the_term_cases_of_rules_that_count_them_have_the_shot_with_each_alone_and_those_of_the_frozen_world_are_what_they_were():
    from trioforge.export import evaluate_terms

    live_doc = evaluate_terms.build(REPO)
    old_doc = evaluate_terms.build(frozen.ROOT)
    assert evaluate_terms.render(old_doc) == (REPO / "fixtures" / "evaluate-terms.json").read_text(encoding="utf-8")  # (the committed file: nothing of it moved)
    assert not any("arrow_dmg" in profile or "arrow_tiers" in profile or "quiver_cut" in profile for profile in old_doc["profiles"])
    kinds = {(profile.get("arrow_dmg", 0), profile.get("quiver_cut", 0)) for profile in live_doc["profiles"]}
    assert {(0, 0), (12, 0), (0, 0.15), (12, 0.15)} <= kinds
