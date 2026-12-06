"""A per-level rule of a strict document has no alternative readings.

``Rules.alternatives(id)`` takes no level. The one alternative of ``monk.weight_curve`` (the full bonus up to 34 stones) was a reading made at level 50; at level 55 the robustness runs (``solver/robust.py``) and
the bundle (``export/browser.py``) laid it over the curve of level 55 with no error. A strict document therefore refuses an alternative on a per-level rule (it would have to say its level, and none is supported),
the live document holds none, and a document that is not strict (the frozen level-50 one) keeps its alternative and everything made of it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import frozen
import trioforge.rules as rules_module
from trioforge.export import browser
from trioforge.model import tables as tables_module
from trioforge.model.buffs import buffsets
from trioforge.model.profile import make_profile
from trioforge.rules import Rules, RulesError
from trioforge.solver import robust
from trioforge.sources.client_spells import known_spells

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "pipeline" / "trioforge"
MONK_TRIO = ("PAL", "MNK", "BER")
LIVE_TABLES = tables_module.load(REPO)
LIVE = LIVE_TABLES.rules


def live_data():
    return json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))


def rule_of(data, rule_id):
    return next(rule for rule in data["rules"] if rule["id"] == rule_id)


def monk_profile(tables, root_client, level, role="tank"):
    """A Monk trio's profile (a tank weighs armor class) at ``level``, with the own buffs of the spells the rules let it know."""
    spells = known_spells(root_client, tables.rules, level)
    buffset = buffsets(MONK_TRIO, level, spells, tables.rules, ("own",))["own"]
    return make_profile("OGR", MONK_TRIO, level, role, buffset, None, tables, evidence="wiki", items=[])


# ---- the loader -----------------------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("rule_id", ["monk.weight_curve", "weapons.dual_wield_factor"])
def test_a_strict_document_refuses_an_alternative_on_a_per_level_rule_and_says_why(rule_id):
    data = live_data()
    rule_of(data, rule_id)["alternatives"] = [{"value": rule_of(data, rule_id)["value"], "seal": "model", "source": rule_of(data, rule_id)["source"]}]
    with pytest.raises(RulesError) as error:
        Rules(data)
    message = str(error.value)
    assert rule_id in message and "per-level" in message and "would have to say its level" in message and "none is supported" in message


def test_a_strict_document_still_takes_an_alternative_on_a_rule_that_does_not_depend_on_the_level():
    data = live_data()
    held = [rule["id"] for rule in data["rules"] if rule.get("alternatives")]
    assert held == ["tier.weapon_damage_pct", "monk.bonus_placement"] and not {rules_module.load_classes()[rule_id] for rule_id in held} & {"per-level"}
    assert Rules(data).alternatives("monk.bonus_placement")  # (a free rule's alternative is a reading of any level)


def test_a_document_that_is_not_strict_keeps_an_alternative_on_a_per_level_rule():
    frozen_rules = frozen.rules()
    assert not frozen_rules.strict
    assert [alternative["value"] for alternative in frozen_rules.alternatives("monk.weight_curve")] == [{"full_until_stones": 34}]


def test_the_live_document_holds_no_alternative_of_the_monk_curve_and_its_note_says_there_was_one_at_level_50():
    assert LIVE.alternatives("monk.weight_curve") == []
    rule = rule_of(live_data(), "monk.weight_curve")
    assert "alternatives" not in rule and "34 stones" in rule["notes"] and "level 50" in rule["notes"] and "would have to say its level" in rule["notes"]


# ---- what the robustness runs and the bundle make of it --------------------------------------------------------------------------------------------------


def test_on_the_live_files_a_monk_trio_that_weighs_armor_class_gets_no_monk_curve_variant():
    profile = monk_profile(LIVE_TABLES, REPO / "derived" / "client", 55)
    assert profile.monk is not None and profile.weights["AC"] > 0 and profile.level == 55
    labels = [p.label for p in robust.describe_perturbations(profile, LIVE, setup="2h")]
    assert not [label for label in labels if label.startswith("Monk curve")], labels
    assert "Monk placement top" in labels  # (the placement alternative is a free rule's and stays)


def test_on_the_frozen_root_the_monk_trio_still_gets_the_monk_curve_variant():
    tables = frozen.tables()
    profile = monk_profile(tables, frozen.CLIENT, 50)
    perturbations = robust.describe_perturbations(profile, tables.rules, setup="2h")
    curve = [p for p in perturbations if p.label.startswith("Monk curve")]
    assert [(p.label, p.rule) for p in curve] == [("Monk curve full until 34", "monk.weight_curve")]
    assert curve[0].profile.monk["full_until_stones"] == 34


def test_the_bins_of_the_live_bundle_list_no_alternative_of_the_monk_curve_and_the_frozen_ones_list_one():
    live = browser.monk_bins(55, LIVE)
    assert live["alternatives"] == [] and len(live["bonus"]) == 141  # (a bin for each whole stone from 0 to 40, and 100 more)
    old = browser.monk_bins(50, frozen.rules())
    assert len(old["alternatives"]) == 1 and old["alternatives"][0]["curve"]["full_until_stones"] == "34/1"


def test_a_bundle_made_for_the_live_level_has_a_monk_block_with_an_empty_list_of_alternatives():
    spells = known_spells(REPO / "derived" / "client", LIVE, 55)
    made = browser.bundle(MONK_TRIO, 55, LIVE_TABLES, LIVE, spells, data_release="data-test", catalog=[])
    assert made["monk_bins"]["alternatives"] == [] and made["monk_bins"]["curve"]["full_bonus_ac"] == "80/1"
    old = browser.bundle(MONK_TRIO, 50, frozen.tables(), frozen.rules(), known_spells(frozen.CLIENT, frozen.rules(), 50), data_release="data-test", catalog=[])
    assert len(old["monk_bins"]["alternatives"]) == 1
